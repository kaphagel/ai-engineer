"""Revisions and change requests on the synthetic bracket (ADR-0029): the approved revision is never touched by a
change; a stale, failing, unauthorised or tampered change is refused."""

import json
import os
import tomllib
import uuid
from pathlib import Path
from typing import Any

import pytest

from iaiep import revisions as rv
from iaiep.acceptance import load_rule_sets
from iaiep.org import Organisation
from iaiep_esp.content import esp_content

RECORD = Path(__file__).parents[1] / "examples" / "bracket_synthetic.toml"
ORG = Organisation.load(Path(__file__).parents[3] / "config" / "organisation.toml")
SETS = load_rule_sets()
CONTENT = esp_content()
DATA = tomllib.loads(RECORD.read_text(encoding="utf-8"))
UUID = uuid.UUID(DATA["uuid"])


def request(*ops: dict[str, Any], expected: int = 1, preserve: list[str] | None = None) -> rv.ChangeRequest:
    return rv.ChangeRequest(
        schema_version=1,
        id=uuid.uuid4(),
        record=UUID,
        expected_revision=expected,
        description="test change",
        rationale="test",
        proposed_by="intake_agent",
        operations=[rv.Operation.model_validate({"op": "set_parameter", **op}) for op in ops],
        preserve=preserve or [],
    )


@pytest.fixture
def store(tmp_path: Path) -> rv.RevisionStore:
    s = rv.RevisionStore(tmp_path / "store")
    rv.baseline(s, DATA, CONTENT, SETS, "engineering_owner", ORG)
    return s


def test_only_a_person_with_approval_authority_makes_a_baseline_or_approves(tmp_path: Path) -> None:
    s = rv.RevisionStore(tmp_path)
    with pytest.raises(rv.ChangeError, match="intake_agent may not approve"):
        rv.baseline(s, DATA, CONTENT, SETS, "intake_agent", ORG)  # an agent
    with pytest.raises(rv.ChangeError, match="product_owner may not approve"):
        rv.baseline(s, DATA, CONTENT, SETS, "product_owner", ORG)  # a person without approval.grant
    assert s.revisions(UUID) == []


def test_an_approved_change_makes_the_next_revision_and_keeps_the_previous_one(store: rv.RevisionStore) -> None:
    first = store.latest(UUID)
    assert first is not None and first.number == 1
    proposal = rv.propose(
        store,
        request({"target": "plate_thickness_mm", "value": 0.01, "unit": "m"}, preserve=["bracket_width_mm"]),
        CONTENT,
        SETS,
        ORG,
    )
    assert [(c.name, c.before, c.after) for c in proposal.parameters] == [("plate_thickness_mm", 8, 10.0)]
    (part,) = proposal.parts
    assert "thickness_mm" in part.fields and part.mass_kg_after > part.mass_kg_before  # type: ignore[operator]
    assert proposal.approvable and store.latest(UUID) == first  # the proposal changed nothing yet

    second = rv.approve(store, proposal.request.id, "engineering_owner", ORG)
    assert (second.number, second.parent, second.change) == (2, 1, proposal.request.id)
    assert store.record_data(UUID, 1) == json.loads(rv.canonical(DATA))  # revision 1 unchanged
    changed = store.record_data(UUID, 2)["parameters"]["plate_thickness_mm"]
    assert changed["value"] == 10.0 and changed["status"] == "specified" and "change request" in changed["source"]
    assert rv.assess(store.record_data(UUID, 1), CONTENT, SETS).fingerprint == first.plan_sha256  # rebuildable


def test_a_request_against_an_old_revision_is_refused(store: rv.RevisionStore) -> None:
    proposal = rv.propose(
        store, request({"target": "plate_thickness_mm", "value": 10, "unit": "mm"}), CONTENT, SETS, ORG
    )
    rv.approve(store, proposal.request.id, "engineering_owner", ORG)
    stale = request({"target": "plate_thickness_mm", "value": 6, "unit": "mm"}, expected=1)
    with pytest.raises(rv.RevisionConflict, match="revision 2 is current"):
        rv.propose(store, stale, CONTENT, SETS, ORG)
    assert store.events(UUID)[-1]["event"] == "refused"

    # Two proposals on the same revision: the second cannot be approved after the first.
    a = rv.propose(
        store, request({"target": "hole_diameter_mm", "value": 9, "unit": "mm"}, expected=2), CONTENT, SETS, ORG
    )
    b = rv.propose(
        store, request({"target": "hole_diameter_mm", "value": 10, "unit": "mm"}, expected=2), CONTENT, SETS, ORG
    )
    rv.approve(store, a.request.id, "engineering_owner", ORG)
    with pytest.raises(rv.RevisionConflict):
        rv.approve(store, b.request.id, "engineering_owner", ORG)


def test_a_change_that_fails_a_check_cannot_be_approved_and_is_discarded_on_rejection(store: rv.RevisionStore) -> None:
    proposal = rv.propose(store, request({"target": "hole_diameter_mm", "value": 14, "unit": "mm"}), CONTENT, SETS, ORG)
    failed = [c.id for c in proposal.checks if c.failed]
    assert not proposal.approvable and "acceptance.TEST-GEO@2.0/GEO-02" in failed  # 25 mm < 2.1 x 14 mm
    with pytest.raises(rv.ChangeError, match="checks failed"):
        rv.approve(store, proposal.request.id, "engineering_owner", ORG)
    rv.reject(store, proposal.request.id, "engineering_owner", "edge distance too small", ORG)
    assert not store.change_dir(UUID, proposal.request.id).exists()
    assert [r.number for r in store.revisions(UUID)] == [1]


@pytest.mark.parametrize(
    ("op", "message"),
    [
        ({"target": "plate_thickness_mm", "value": 10}, "give the unit"),
        ({"target": "plate_thickness_mm", "value": 10, "unit": "kg/m3"}, "cannot be converted"),
        ({"target": "plate_thickness_mm", "value": "thick", "unit": "mm"}, "needs a number"),
        ({"target": "hole_u_mm", "value": 30, "unit": "mm"}, "needs a list of numbers"),
        ({"target": "component_type", "value": 3}, "needs a str"),
        ({"target": "plate_width_mm", "value": 10, "unit": "mm"}, "no parameter"),
    ],
)
def test_an_invalid_operation_is_refused_before_anything_is_written(
    store: rv.RevisionStore, op: dict[str, Any], message: str
) -> None:
    r = request(op)
    with pytest.raises(rv.ChangeError, match=message):
        rv.propose(store, r, CONTENT, SETS, ORG)
    assert not store.change_dir(UUID, r.id).exists()


def test_a_changed_revision_or_working_copy_is_detected(store: rv.RevisionStore) -> None:
    proposal = rv.propose(
        store, request({"target": "plate_thickness_mm", "value": 10, "unit": "mm"}), CONTENT, SETS, ORG
    )
    work = store.change_dir(UUID, proposal.request.id) / "record.json"
    work.write_text(work.read_text().replace('"value":10', '"value":12'))
    with pytest.raises(rv.ChangeError, match="changed after it was checked"):
        rv.approve(store, proposal.request.id, "engineering_owner", ORG)

    approved = store.record_dir(UUID) / "revisions" / "0001" / "record.json"
    os.chmod(approved, 0o644)
    approved.write_text(approved.read_text().replace('"value":8', '"value":12'))
    with pytest.raises(rv.ChangeError, match="changed after approval"):
        store.revisions(UUID)
