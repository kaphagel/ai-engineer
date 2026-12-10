"""The ESP as one source of truth for agents (ADR-0032): the revision store holds it; the export is what an agent
reads; a change request against the export's change targets is the only way to change it; a checkout builds."""

import json
import uuid
from pathlib import Path
from typing import Any

import pytest

from iaiep import revisions as rv
from iaiep.acceptance import load_rule_sets
from iaiep.cad import system as system_cli
from iaiep.cad.change import main as change_main
from iaiep.cad.system import system_records
from iaiep.ekm.model import read_record
from iaiep.export import export
from iaiep.org import Organisation
from iaiep_esp.content import esp_content

ESP = Path(__file__).parents[1] / "examples" / "esp_synthetic.toml"
ORG = Organisation.load(Path(__file__).parents[3] / "config" / "organisation.toml")
CONTENT = esp_content()
SETS = load_rule_sets()


@pytest.fixture
def store(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> rv.RevisionStore:
    monkeypatch.setenv("IAIEP_STORE", str(tmp_path))
    s = rv.RevisionStore(tmp_path)
    rv.baseline(s, rv.bundle(read_record(ESP), system_records(ESP)), CONTENT, SETS, "engineering_owner", ORG)
    return s


def esp_uuid() -> uuid.UUID:
    return uuid.UUID(read_record(ESP)["uuid"])


def request_from(model: dict[str, Any], target: str, value: float) -> rv.ChangeRequest:
    """What an agent does: take a change target and the revision from the export."""
    return rv.ChangeRequest(
        schema_version=1,
        id=uuid.uuid4(),
        record=uuid.UUID(model["record"]["uuid"]),
        expected_revision=model["revision"]["number"],
        description=f"{target} = {value}",
        rationale="agent finding",
        proposed_by="intake_agent",
        operations=[rv.Operation(op="set_parameter", target=target, value=value, unit="mm")],
    )


def test_the_export_holds_the_whole_esp_and_says_how_to_change_each_value(store: rv.RevisionStore) -> None:
    model = export(store, esp_uuid(), CONTENT, SETS)
    assert set(model["parts"]) == {"hopper", "casing", "inlet", "outlet", "roof", "structure", "collecting"}
    assert sum(len(p["parts"]) for p in model["parts"].values()) > 700
    casing = model["parts"]["casing"]["parameters"]
    assert casing["casing_width_mm"]["change_target"] is None
    assert casing["casing_width_mm"]["change_instead"] == ["field_width_mm"]  # driven by the ESP
    assert casing["door_side_u_mm"]["change_target"] == "casing.door_side_u_mm"
    assert model["system"]["parameters"]["field_width_mm"]["change_target"] == "field_width_mm"
    # every part is checked as iaiep-build would, and nothing unproven is shown as a plain pass
    ids = {c["id"] for c in model["checks"]}
    assert {"hopper.design.hidden_values", "casing.structure.stiffeners", "roof.design.designations"} <= ids
    assert model["summary"]["passed_against_unapproved_criteria"] and model["cad"]["status"] == "not_run"
    every_target = [
        p["change_target"]
        for part in model["parts"].values()
        for p in part["parameters"].values()
        if p["change_target"]
    ]
    assert all(t.split(".")[0] in model["parts"] for t in every_target)


def test_an_agent_changes_the_esp_through_the_export_and_a_stale_export_is_refused(
    store: rv.RevisionStore, tmp_path: Path
) -> None:
    model = export(store, esp_uuid(), CONTENT, SETS)
    first = rv.propose(
        store, request_from(model, "structure.structure_suspension_pipe_offset_mm", 90), CONTENT, SETS, ORG
    )
    assert not first.approvable and first.suggestion is not None and first.suggestion.closed
    rv.reject(store, first.request.id, "intake_agent", "take the suggestion", ORG)
    complete = rv.ChangeRequest.model_validate_json(
        json.dumps(
            first.request.model_dump(mode="json")
            | {
                "id": str(uuid.uuid4()),
                "operations": [o.model_dump(mode="json") for o in first.request.operations]
                + [
                    {"op": "set_parameter", "target": o.target, "value": o.value, "unit": o.unit, "suggested": o.reason}
                    for o in first.suggestion.operations
                ],
            }
        )
    )
    assert rv.propose(store, complete, CONTENT, SETS, ORG).approvable
    assert rv.approve(store, complete.id, "engineering_owner", ORG).number == 2

    with pytest.raises(rv.RevisionConflict):  # an agent still holding the revision-1 export
        rv.propose(store, request_from(model, "casing.door_side_u_mm", 2000), CONTENT, SETS, ORG)
    again = export(store, esp_uuid(), CONTENT, SETS)
    assert again["revision"]["number"] == 2
    assert again["parts"]["structure"]["parameters"]["structure_suspension_pipe_offset_mm"]["value"] == 90

    out = tmp_path / "checkout"
    assert change_main(["checkout", str(esp_uuid()), "--out", str(out)]) == 0
    assert system_cli.main([str(out / "system.json"), "--out", str(tmp_path / "system")]) == 0
    assert system_cli.main([str(ESP), "--out", str(tmp_path / "seed")]) == 2  # the seed is not the design any more


def test_a_design_that_is_not_public_is_exported_only_on_request(store: rv.RevisionStore, tmp_path: Path) -> None:
    secret = rv.RevisionStore(tmp_path / "secret")
    data = rv.bundle(read_record(ESP), system_records(ESP))
    data["system"]["uuid"] = str(uuid.uuid4())
    data["system"]["data_classification"] = "confidential"
    for r in data["records"].values():
        r["uuid"] = str(uuid.uuid4())
    rv.baseline(secret, data, CONTENT, SETS, "engineering_owner", ORG)
    args = ["export", data["system"]["uuid"], "--store", str(tmp_path / "secret")]
    assert change_main(args) == 1
    assert change_main([*args, "--confidential"]) == 0
