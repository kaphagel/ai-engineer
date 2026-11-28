"""Reference designations and designation policies (v4 §6.2, AD-05; ADR-0008).

A reference designation names an object within one aspect of a structure: function ``=``, product ``-``,
location ``+`` or type ``%``. It has one or more levels, each the aspect's prefix followed by a letter code and a
number (for example ``-HP1-SH1``). Designations are attributes of an object; its identity is its UUID (v4 §10.1).

Which letter codes may be used, and what they mean, is set by a designation policy (a data file). Until the
designation policy is decided (E-06), policies are drafts with IAIEP placeholder codes: they are not an IEC 81346
classification, and a designation that passes them is not claimed to comply with the standard.
"""

import re
import tomllib
from enum import StrEnum
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Aspect(StrEnum):
    FUNCTION = "function"
    PRODUCT = "product"
    LOCATION = "location"
    TYPE = "type"


PREFIX = {Aspect.FUNCTION: "=", Aspect.PRODUCT: "-", Aspect.LOCATION: "+", Aspect.TYPE: "%"}
LEVEL = re.compile(r"(?P<code>[A-Z]{1,3})(?P<number>[0-9]{1,4})")

Designations = dict[Aspect, str]


def levels(aspect: Aspect, designation: str) -> list[tuple[str, int]]:
    """The (code, number) levels of a designation; raises ValueError if it is not well formed."""
    prefix = PREFIX[aspect]
    if not designation.startswith(prefix):
        raise ValueError(f"{aspect} designation {designation!r} must start with {prefix!r}")
    out = []
    for level in designation[1:].split(prefix):
        m = LEVEL.fullmatch(level)
        if m is None:
            raise ValueError(f"{aspect} designation {designation!r}: level {level!r} is not a letter code and number")
        out.append((m["code"], int(m["number"])))
    return out


def syntax_errors(designations: Designations, where: str) -> list[str]:
    errors = []
    for aspect, designation in designations.items():
        try:
            levels(aspect, designation)
        except ValueError as exc:
            errors.append(f"{where}: {exc}")
    return errors


def join(parent: str | None, child: str | None) -> str | None:
    """Full designation of a child: the parent's designation of the same aspect followed by the child's."""
    if child is None:
        return parent
    return (parent or "") + child


class Policy(BaseModel):
    """Letter codes allowed per aspect, with their meaning."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str = Field(pattern=r"^[a-z0-9-]+\.[a-z0-9-]+$")
    status: Literal["draft", "approved"]
    source: str = Field(min_length=1)
    note: str = ""
    codes: dict[Aspect, dict[str, str]]

    def errors(self, aspect: Aspect, designation: str) -> list[str]:
        allowed = self.codes.get(aspect, {})
        return [
            f"{designation}: code {code!r} is not in policy {self.id} for the {aspect} aspect"
            for code, _ in levels(aspect, designation)
            if code not in allowed
        ]

    @classmethod
    def load(cls, path: Path) -> "Policy":
        with path.open("rb") as fh:
            return cls.model_validate(tomllib.load(fh))


def find_policies(directory: Path) -> dict[str, Policy]:
    found: dict[str, Policy] = {}
    for path in sorted(directory.glob("*.toml")):
        policy = Policy.load(path)
        if policy.id in found:
            raise ValueError(f"designation policy {policy.id} defined twice")
        found[policy.id] = policy
    return found
