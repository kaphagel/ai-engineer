"""Connected changes on the synthetic ESP (ADR-0030, ADR-0031): seven subsystems, values the system drives into them,
rule-derived values and ten interfaces. The same general mechanisms as for the bracket assembly, on a larger
system."""

import tomllib
import uuid
from pathlib import Path

import pytest

from iaiep import revisions as rv
from iaiep.acceptance import load_rule_sets
from iaiep.cad.system import system_records
from iaiep.ekm.model import read_record
from iaiep.org import Organisation
from iaiep_esp.content import esp_content

ESP = Path(__file__).parents[1] / "examples" / "esp_synthetic.toml"
ORG = Organisation.load(Path(__file__).parents[3] / "config" / "organisation.toml")
CONTENT = esp_content()
SETS = load_rule_sets()
DATA = rv.bundle(read_record(ESP), system_records(ESP))
UUID = uuid.UUID(DATA["system"]["uuid"])


def change(target: str, value: float) -> rv.ChangeRequest:
    return rv.ChangeRequest(
        schema_version=1,
        id=uuid.uuid4(),
        record=UUID,
        expected_revision=1,
        description=f"{target} = {value}",
        rationale="test",
        proposed_by="intake_agent",
        operations=[rv.Operation(op="set_parameter", target=target, value=value, unit="mm")],
    )


@pytest.fixture(scope="module")
def store(tmp_path_factory: pytest.TempPathFactory) -> rv.RevisionStore:
    s = rv.RevisionStore(tmp_path_factory.mktemp("esp"))
    first = rv.baseline(s, DATA, CONTENT, SETS, "engineering_owner", ORG)
    assert set(first.parts) == {"hopper", "casing", "inlet", "outlet", "roof", "structure", "collecting"}
    return s


def test_a_wider_esp_breaks_a_roof_rule_that_is_traced_and_fixed(store: rv.RevisionStore) -> None:
    """The width drives five parts; the roof's frames no longer fit on their panels. The trace follows the rule's
    derived inputs back to values a person sets, and the suggestion completes the change."""
    proposal = rv.propose(store, change("field_width_mm", 3990), CONTENT, SETS, ORG)
    assert not proposal.approvable and proposal.impact is not None
    assert not proposal.impact.broken  # the drives keep every interface
    driven = {c.name for c in proposal.parameters}
    assert {"casing.casing_width_mm", "inlet.opening_width_mm", "structure.casing_width_mm"} <= driven
    (roof,) = proposal.impact.part_checks
    assert roof.check == "roof.rule.frames-on-panels@0.1.0"
    assert {"roof.roof_frame_plate_mm", "roof.roof_suspension_points_mm"} <= set(roof.change_one_of)
    assert proposal.suggestion is not None and proposal.suggestion.closed
    assert [o.target for o in proposal.suggestion.operations] == ["roof.roof_frame_plate_mm"]

    text = (store.change_dir(UUID, proposal.request.id) / "suggested-request.toml").read_text()
    rv.reject(store, proposal.request.id, "engineering_owner", "take the suggestion", ORG)
    complete = rv.ChangeRequest.model_validate(tomllib.loads(text))
    again = rv.propose(store, complete, CONTENT, SETS, ORG)
    assert again.approvable
    rv.reject(store, complete.id, "engineering_owner", "test only", ORG)


def test_a_part_value_tied_to_another_part_is_followed_across_the_interface(store: rv.RevisionStore) -> None:
    proposal = rv.propose(store, change("structure.structure_suspension_pipe_offset_mm", 90), CONTENT, SETS, ORG)
    assert proposal.impact is not None
    assert [b.interface for b in proposal.impact.broken] == ["structure-collecting"]
    assert proposal.impact.must_change == {"collecting": ["collecting.collecting_hanger_offset_mm"]}
    assert proposal.impact.may_be_affected == []  # only derived values follow; the rules recompute them
    assert proposal.suggestion is not None and proposal.suggestion.closed
    (hanger,) = proposal.suggestion.operations
    assert hanger.target == "collecting.collecting_hanger_offset_mm" and abs(hanger.value - 90) <= 1
    rv.reject(store, proposal.request.id, "engineering_owner", "test only", ORG)


def test_a_change_that_keeps_the_interfaces_but_detaches_parts_is_not_closed(store: rv.RevisionStore) -> None:
    """ADR-0033: pipes 150 mm from the girder's middle leave the stiffeners they pass through (100 mm). The suggestion
    restores the interface (equal offsets), but then the pipes, the hinges and the curtains hanging from them are joined
    to nothing: the system is not one body, traced to the value that moved them, so the change set is not closed."""
    proposal = rv.propose(store, change("structure.structure_suspension_pipe_offset_mm", 150), CONTENT, SETS, ORG)
    assert proposal.suggestion is not None and not proposal.suggestion.closed
    loose = [o for o in proposal.suggestion.open if o.startswith("arrangement.model.connected.structure-SuspPipe-")]
    assert len(loose) == 2 and all("collecting-Plate-" in o for o in loose)  # the curtains hang from them
    assert all("no suggestion for: structure.structure_suspension_pipe_offset_mm" in o for o in loose)
    rv.reject(store, proposal.request.id, "engineering_owner", "test only", ORG)


def test_a_value_the_system_drives_is_changed_at_the_system(store: rv.RevisionStore) -> None:
    with pytest.raises(rv.ChangeError, match=r"derived by system esp-synthetic: drives casing\.casing_width_mm"):
        rv.propose(store, change("casing.casing_width_mm", 4000), CONTENT, SETS, ORG)


def test_a_subsystem_record_is_changed_only_through_the_esp(store: rv.RevisionStore) -> None:
    hopper = uuid.UUID(DATA["records"]["hopper"]["uuid"])
    alone = change("plate_thickness_mm", 8).model_copy(update={"record": hopper})
    with pytest.raises(rv.ChangeError, match=r"part of esp-synthetic .* as hopper"):
        rv.propose(store, alone, CONTENT, SETS, ORG)
