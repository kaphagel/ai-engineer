"""The revision store is authoritative (ADR-0032): once a design has a baseline, only what the store vouches for may
be built: the current revision, a system's part as stored or as the system resolves it, or an open change's working
copy. A diverged copy is refused; a design without revisions (a seed) is built as before."""

import json
import tomllib
import uuid
from pathlib import Path
from typing import Any

import pytest

from iaiep import authority
from iaiep import revisions as rv
from iaiep.acceptance import load_rule_sets
from iaiep.cad import cli as build_cli
from iaiep.cad import system as system_cli
from iaiep.cad.change import main as change_main
from iaiep.cad.system import system_records
from iaiep.ekm.model import read_record
from iaiep.org import Organisation
from iaiep_esp.content import esp_content

EXAMPLES = Path(__file__).parents[1] / "examples"
ORG = Organisation.load(Path(__file__).parents[3] / "config" / "organisation.toml")
CONTENT = esp_content()
SETS = load_rule_sets()


def content_for(_domain: str) -> Any:
    return CONTENT


def bracket() -> dict[str, Any]:
    return tomllib.loads((EXAMPLES / "bracket_synthetic.toml").read_text(encoding="utf-8"))


def thicker(record: dict[str, Any]) -> dict[str, Any]:
    params = record["parameters"] | {"plate_thickness_mm": record["parameters"]["plate_thickness_mm"] | {"value": 9}}
    return record | {"parameters": params}


def allowed(data: dict[str, Any], root: Path) -> bool:
    return authority.check(data, root, content_for).allowed


def test_a_seed_is_built_and_after_its_baseline_only_the_approved_content(tmp_path: Path) -> None:
    store = rv.RevisionStore(tmp_path)
    assert allowed(thicker(bracket()), tmp_path)  # no revisions: a seed may be anything
    rv.baseline(store, bracket(), CONTENT, SETS, "engineering_owner", ORG)
    assert allowed(bracket(), tmp_path)  # equal to revision 1
    verdict = authority.check(thicker(bracket()), tmp_path, content_for)
    assert not verdict.allowed and "authoritative" in verdict.message


def test_an_open_change_is_built_and_an_old_revision_is_not(tmp_path: Path) -> None:
    store = rv.RevisionStore(tmp_path)
    first = rv.baseline(store, bracket(), CONTENT, SETS, "engineering_owner", ORG)
    request = rv.ChangeRequest(
        schema_version=1,
        id=uuid.uuid4(),
        record=first.record,
        expected_revision=1,
        description="9 mm",
        rationale="test",
        proposed_by="intake_agent",
        operations=[rv.Operation(op="set_parameter", target="plate_thickness_mm", value=9, unit="mm")],
    )
    rv.propose(store, request, CONTENT, SETS, ORG)
    working = json.loads((store.change_dir(first.record, request.id) / "record.json").read_bytes())
    assert allowed(working, tmp_path)  # the proposal's working copy can be built
    rv.approve(store, request.id, "engineering_owner", ORG)
    assert not allowed(bracket(), tmp_path)  # revision 1 is no longer current
    assert allowed(store.record_data(first.record, 2), tmp_path)


def test_a_systems_parts_are_built_as_stored_or_as_the_system_resolves_them(tmp_path: Path) -> None:
    esp = EXAMPLES / "esp_synthetic.toml"
    data = rv.bundle(read_record(esp), system_records(esp))
    rv.baseline(rv.RevisionStore(tmp_path), data, CONTENT, SETS, "engineering_owner", ORG)
    resolved = system_cli.resolve_system(esp)
    casing = resolved.subsystems["casing"]
    assert casing.driven  # the ESP drives the casing's sizes
    assert allowed(data["records"]["casing"], tmp_path)  # as stored
    assert allowed(casing.data, tmp_path)  # as iaiep-system writes it for the build
    wider = casing.data | {
        "parameters": casing.data["parameters"]
        | {"door_side_u_mm": {"value": 2000, "unit": "mm", "status": "specified", "source": "edited by hand"}}
    }
    verdict = authority.check(wider, tmp_path, content_for)
    assert not verdict.allowed and "part casing of system esp-synthetic" in verdict.message


def test_the_build_tools_refuse_a_diverged_copy_and_build_a_checkout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    store = tmp_path / "store"
    monkeypatch.setenv("IAIEP_STORE", str(store))
    system = EXAMPLES / "bracket_assembly_synthetic.toml"
    rv.baseline(
        rv.RevisionStore(store),
        rv.bundle(read_record(system), system_records(system)),
        CONTENT,
        SETS,
        "engineering_owner",
        ORG,
    )
    edited = tmp_path / "bracket.json"
    edited.write_text(json.dumps(thicker(bracket())), encoding="utf-8")
    assert build_cli.main([str(edited), "--out", str(tmp_path / "b")]) == 2  # refused before the CAD worker
    assert "part bracket of system bracket-assembly-synthetic" in capsys.readouterr().err

    uid = read_record(system)["uuid"]
    assert change_main(["checkout", uid, "--out", str(tmp_path / "co")]) == 0
    assert sorted(p.name for p in (tmp_path / "co").iterdir()) == [
        "bracket.json",
        "nuts.json",
        "screws.json",
        "system.json",
        "wall.json",
        "washers.json",
    ]
    assert system_cli.main([str(tmp_path / "co" / "system.json"), "--out", str(tmp_path / "sys")]) == 0
    assert system_cli.main([str(system), "--out", str(tmp_path / "seed")]) == 2  # the seed's file names differ


def test_without_a_store_the_tools_say_so(tmp_path: Path) -> None:
    verdict = authority.check(bracket(), tmp_path / "missing", content_for)
    assert verdict.allowed and "revision authority not checked" in verdict.message
