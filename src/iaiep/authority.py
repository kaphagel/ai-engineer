"""Revision authority (ADR-0032): once a design has an approved revision, the revision store is its only truth.

A record or system file in the repository is a *seed*: it starts a design. After its baseline, a build or system run
must use exactly what the store holds. This module answers one question for every input the build tools read: may
it be built? It may when it is not under revision control (a seed or a new design), or when its content is one of the
forms the store vouches for:

- the current revision of the record or system;
- for a part of a system: the part's record in the system's current revision, or its resolved form (with the values
  the system drives into it, as ``iaiep-system`` writes and builds it);
- the working copy of an open change request, in the same forms, so that a proposal can be built and checked.

Anything else is a copy that has diverged from the approved design, and is refused with what to do instead. The store
is ``--store`` or ``IAIEP_STORE``, by default ``store/`` (git-ignored; back it up like the confidential reference
data until the Phase 2 EKM store replaces it, ADR-0012).
"""

import json
import os
import sys
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from uuid import UUID

from iaiep.cad.system import resolve_system_data
from iaiep.ekm.content import Content
from iaiep.revisions import RevisionStore, is_bundle, sha256

ENV = "IAIEP_STORE"
DEFAULT = Path("store")

type ContentFor = Callable[[str], Content]


@dataclass(frozen=True)
class Verdict:
    allowed: bool
    message: str  # why it was refused, or a notice


def store_root(given: Path | None = None) -> Path:
    return given if given is not None else Path(os.environ.get(ENV, str(DEFAULT)))


def check(data: Mapping[str, Any], root: Path, content: ContentFor) -> Verdict:
    """Whether the record, system record or bundle ``data`` may be built against the store at ``root``."""
    if not root.is_dir():
        return Verdict(True, f"NOTE: no revision store at {root} (--store or {ENV}): revision authority not checked")
    top = data["system"] if is_bundle(data) else data
    try:
        uid = UUID(str(top["uuid"]))
    except (KeyError, ValueError):
        return Verdict(True, "")  # not an identified record (for example an input set)
    store = RevisionStore(root)
    forms = vouched(store, uid, content)
    if forms is None:
        return Verdict(True, "")  # not under revision control: a seed or a new design
    if sha256(data) in forms:
        return Verdict(True, "")
    name = str(top.get("id", uid))
    owners = store.systems_of(uid)
    where = (
        f"part {owners[0][1]} of system {owners[0][0].record_id} ({owners[0][0].record})" if owners else f"record {uid}"
    )
    return Verdict(
        False,
        f"{name} differs from the approved design in the revision store {root} ({where}): the store is "
        "authoritative (ADR-0032). Build a checkout (iaiep-change checkout) or change it with a change request.",
    )


def vouched(store: RevisionStore, uid: UUID, content: ContentFor) -> set[str] | None:
    """The hashes of every form of ``uid`` the store vouches for, or None if it is not under revision control."""
    forms: set[str] = set()
    controlled = False
    latest = store.latest(uid)
    if latest is not None:
        controlled = True
        forms |= _forms(store.record_data(uid, latest.number), None, content)
        forms |= _open_changes(store, uid, None, content)
    for rev, sid in store.systems_of(uid):
        controlled = True
        forms |= _forms(store.record_data(rev.record, rev.number), sid, content)
        forms |= _open_changes(store, rev.record, sid, content)
    return forms if controlled else None


def report(verdict: Verdict) -> bool:
    """Print the verdict's message (refusal or notice) to stderr; whether the build may go on."""
    if verdict.message:
        print(("Refused: " if not verdict.allowed else "") + verdict.message, file=sys.stderr)
    return verdict.allowed


def _open_changes(store: RevisionStore, owner: UUID, sid: str | None, content: ContentFor) -> set[str]:
    changes = store.record_dir(owner) / "changes"
    forms: set[str] = set()
    for d in sorted(changes.iterdir()) if changes.is_dir() else []:
        record = d / "record.json"
        if record.is_file():
            forms |= _forms(json.loads(record.read_bytes()), sid, content)
    return forms


def _forms(data: Mapping[str, Any], sid: str | None, content: ContentFor) -> set[str]:
    """The record itself; for a bundle also the system record, the part ``sid`` (or every part) as stored and as
    resolved by the system."""
    if not is_bundle(data):
        return {sha256(data)}
    forms = {sha256(data), sha256(data["system"])}
    parts = [sid] if sid is not None else list(data["records"])
    forms |= {sha256(data["records"][p]) for p in parts if p in data["records"]}
    try:
        resolved = resolve_system_data(data["system"], data["records"], content)
    except ValueError:
        return forms
    forms |= {sha256(resolved.subsystems[p].data) for p in parts if p in resolved.subsystems}
    return forms
