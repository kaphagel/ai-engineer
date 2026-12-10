"""Connected changes (ADR-0030, ADR-0031): the synthetic bracket is bolted to a support plate with screws, nuts and
washers. Changing the bracket's holes breaks the joint; the system names the parts that must change, traces a part's
own failing rule to the values that could fix it, suggests the follow-on changes, and approves the change only when
the whole joint fits again."""

import tomllib
import uuid
from pathlib import Path
from typing import Any

import pytest

from iaiep import revisions as rv
from iaiep.acceptance import load_rule_sets
from iaiep.cad.change import main, parse_set
from iaiep.cad.dependencies import fact_dependencies
from iaiep.cad.system import system_records
from iaiep.ekm.model import read_record
from iaiep.org import Organisation
from iaiep_esp.content import esp_content

EXAMPLES = Path(__file__).parents[1] / "examples"
SYSTEM = EXAMPLES / "bracket_assembly_synthetic.toml"
ORG = Organisation.load(Path(__file__).parents[3] / "config" / "organisation.toml")
CONTENT = esp_content()
SETS = load_rule_sets()
DATA = rv.bundle(read_record(SYSTEM), system_records(SYSTEM))
UUID = uuid.UUID(DATA["system"]["uuid"])

# The engineer's change set grows as the system reports what else must change.
STEP_1 = {"bracket.hole_diameter_mm": 13}  # the bracket gets clearance holes for M12
STEP_2 = STEP_1 | {"screws.screw_diameter_mm": 12}
STEP_3 = STEP_2 | {
    "nuts.thread_diameter_mm": 12,
    "nuts.nut_height_mm": 10,
    "washers.inner_diameter_mm": 13,
    "washers.washer_thickness_mm": 2.5,
    "wall.hole_diameter_mm": 13,
}
STEP_4 = STEP_3 | {"screws.screw_length_mm": 40}
STEP_5 = STEP_4 | {"bracket.hole_u_mm": [28, 72]}  # the larger holes move away from the edge
STEP_6 = STEP_5 | {"wall.hole_u_mm": [28, 72]}  # and the support plate's holes follow

EDGE = "bracket.acceptance.TEST-GEO@2.0/GEO-02"  # the bracket's own rule: hole centre to edge >= 2.1 x diameter
HOLES_U = {"bracket": ["bracket.hole_u_mm"]}  # traced from EDGE: moving the holes fixes it


def change(values: dict[str, Any], expected: int = 1) -> rv.ChangeRequest:
    return rv.ChangeRequest(
        schema_version=1,
        id=uuid.uuid4(),
        record=UUID,
        expected_revision=expected,
        description="bracket for M12 screws",
        rationale="higher load (synthetic)",
        proposed_by="intake_agent",
        operations=[rv.Operation(op="set_parameter", target=t, value=v, unit="mm") for t, v in values.items()],
    )


@pytest.fixture
def store(tmp_path: Path) -> rv.RevisionStore:
    s = rv.RevisionStore(tmp_path / "store")
    rv.baseline(s, DATA, CONTENT, SETS, "engineering_owner", ORG)
    return s


def propose(store: rv.RevisionStore, values: dict[str, Any]) -> rv.Proposal:
    proposal = rv.propose(store, change(values), CONTENT, SETS, ORG)
    if not proposal.approvable:
        rv.reject(store, proposal.request.id, "intake_agent", "incomplete: connected parts must change", ORG)
    return proposal


@pytest.mark.parametrize(
    ("values", "must_change", "may_be_affected", "own"),
    [
        (
            STEP_1,
            {"screws": ["screws.screw_diameter_mm"]} | HOLES_U,
            {"wall.hole_diameter_mm", "nuts.thread_diameter_mm", "washers.inner_diameter_mm", "wall.hole_u_mm"},
            [EDGE],
        ),
        (
            STEP_2,
            {
                "wall": ["wall.hole_diameter_mm"],
                "nuts": ["nuts.thread_diameter_mm"],
                "washers": ["washers.inner_diameter_mm"],
            }
            | HOLES_U,
            {"wall.hole_u_mm"},
            [EDGE],
        ),
        # The M12 nut and washer are thicker: the screws are now too short (or a plate must be thinner).
        (
            STEP_3,
            {
                "bracket": ["bracket.plate_thickness_mm", "bracket.hole_u_mm"],
                "screws": ["screws.screw_length_mm"],
                "wall": ["wall.plate_thickness_mm"],
            },
            {"wall.hole_u_mm"},
            [EDGE],
        ),
        # The joint fits, but the bracket's own rule still fails: its holes are too near the edge.
        (STEP_4, HOLES_U, {"wall.hole_u_mm"}, [EDGE]),
        # Moving the bracket's holes breaks their alignment with the support plate's.
        (STEP_5, {"wall": ["wall.hole_u_mm"]}, set(), []),
    ],
    ids=["holes", "screws", "nuts-washers-wall", "screw-length", "hole-positions"],
)
def test_an_incomplete_change_names_the_connected_parts_and_cannot_be_approved(
    store: rv.RevisionStore,
    values: dict[str, Any],
    must_change: dict[str, list[str]],
    may_be_affected: set[str],
    own: list[str],
) -> None:
    proposal = propose(store, values)
    assert not proposal.approvable and proposal.impact is not None
    assert proposal.impact.must_change == must_change
    assert {a.name for a in proposal.impact.may_be_affected} == may_be_affected
    assert [c.check for c in proposal.impact.part_checks] == own
    assert '"event": "rejected"' in (store.record_dir(UUID) / "log.jsonl").read_text()
    assert [r.number for r in store.revisions(UUID)] == [1]  # nothing changed


def test_the_impact_shows_the_path_along_the_chain(store: rv.RevisionStore) -> None:
    impact = propose(store, STEP_1).impact
    assert impact is not None
    paths = {a.name: a.path for a in impact.may_be_affected}
    assert paths["nuts.thread_diameter_mm"] == [
        "screws.screw_diameter_mm",
        "[interface screws-nuts]",
        "nuts.thread_diameter_mm",
    ]
    # From the bracket's own failing rule, through the holes that must line up, to the plate.
    assert paths["wall.hole_u_mm"] == ["bracket.hole_u_mm", "[interface bracket-wall]", "wall.hole_u_mm"]
    assert impact.rule_options == ["hole_clearance_max_mm"]  # or, deliberately, change the joint rule


def test_a_geometry_fact_is_traced_to_the_values_it_depends_on() -> None:
    bracket = DATA["records"]["bracket"]
    facts = ["Bracket.hole_edge_distance_min_mm", "Bracket.thickness_mm", "Bracket.developed_width_mm"]
    deps = fact_dependencies(bracket, CONTENT, facts)
    assert deps["Bracket.hole_edge_distance_min_mm"] == ["hole_u_mm"]
    assert deps["Bracket.thickness_mm"] == ["plate_thickness_mm"]
    # The flat width follows the legs, the thickness and the bend radius.
    expected = {"base_leg_mm", "upright_leg_mm", "plate_thickness_mm", "bend_radius_mm"}
    assert expected <= set(deps["Bracket.developed_width_mm"])


def test_the_suggestion_completes_the_change_from_the_engineers_two_decisions(store: rv.RevisionStore) -> None:
    """Holes of 13 mm at 28 and 72 mm: the system suggests every other value, never changing those two."""
    proposal = propose(store, {"bracket.hole_diameter_mm": 13, "bracket.hole_u_mm": [28, 72]})
    assert proposal.suggestion is not None and proposal.suggestion.closed
    suggested = {o.target: o.value for o in proposal.suggestion.operations}
    assert suggested == {
        "screws.screw_diameter_mm": 12,
        "screws.screw_length_mm": 40,  # a longer screw (a catalogue row), not a thinner plate
        "nuts.thread_diameter_mm": 12,
        "nuts.nut_height_mm": 10,
        "washers.inner_diameter_mm": 13,
        "washers.washer_thickness_mm": 2.5,
        "wall.hole_diameter_mm": 12.5,
        "wall.hole_u_mm": [28, 72],
    }
    assert all(o.reason.startswith("restores ") for o in proposal.suggestion.operations)


def test_accepted_suggestions_stay_marked_as_suggestions_in_the_revision(store: rv.RevisionStore) -> None:
    """The engineer's values are specified; the system's accepted suggestions are selected, with their reason."""
    decisions = {"bracket.hole_diameter_mm": 13, "bracket.hole_u_mm": [28, 72]}
    first = rv.propose(store, change(decisions), CONTENT, SETS, ORG)
    text = (store.change_dir(UUID, first.request.id) / "suggested-request.toml").read_text()
    assert 'suggested = "restores screws-nuts' in text
    rv.reject(store, first.request.id, "engineering_owner", "use the suggestion", ORG)
    second = rv.ChangeRequest.model_validate(tomllib.loads(text))
    proposal = rv.propose(store, second, CONTENT, SETS, ORG)
    assert proposal.approvable and proposal.suggestion is None
    report = (store.change_dir(UUID, second.id) / "report.md").read_text()
    assert "Values the system suggested (heuristic, ADR-0031): review each" in report
    rev = rv.approve(store, second.id, "engineering_owner", ORG)

    records = store.record_data(UUID, rev.number)["records"]
    hole = records["bracket"]["parameters"]["hole_diameter_mm"]
    screw = records["screws"]["parameters"]["screw_diameter_mm"]
    assert hole["status"] == "specified" and "rationale" not in hole
    assert screw["status"] == "selected" and screw["rationale"].startswith("suggested by the system (heuristic")
    assert "restores bracket-screws" in screw["rationale"]


def test_a_value_left_open_is_named_when_nothing_can_be_suggested(store: rv.RevisionStore) -> None:
    """Only the hole size: the hole positions are a list the engineer chooses, so the suggestion stays open."""
    s = propose(store, STEP_1).suggestion
    assert s is not None and not s.closed
    assert any(o.startswith(EDGE) and "bracket.hole_u_mm" in o for o in s.open)


def test_a_part_of_a_system_is_changed_only_through_it(store: rv.RevisionStore) -> None:
    bracket = uuid.UUID(DATA["records"]["bracket"]["uuid"])
    alone = change({"plate_thickness_mm": 10}).model_copy(update={"record": bracket})
    with pytest.raises(rv.ChangeError, match=r"part of bracket-assembly-synthetic .* as bracket"):
        rv.propose(store, alone, CONTENT, SETS, ORG)
    with pytest.raises(rv.ChangeError, match="part of bracket-assembly-synthetic"):
        rv.baseline(store, DATA["records"]["bracket"], CONTENT, SETS, "engineering_owner", ORG)


def test_a_record_belongs_to_one_system(store: rv.RevisionStore) -> None:
    other = DATA | {"system": DATA["system"] | {"uuid": str(uuid.uuid4()), "id": "another-assembly"}}
    with pytest.raises(rv.ChangeError, match="already part bracket of bracket-assembly-synthetic"):
        rv.baseline(store, other, CONTENT, SETS, "engineering_owner", ORG)


def test_a_part_joins_a_system_only_as_its_approved_revision(tmp_path: Path) -> None:
    s = rv.RevisionStore(tmp_path)
    rv.baseline(s, DATA["records"]["bracket"], CONTENT, SETS, "engineering_owner", ORG)
    thicker = _with(DATA["records"]["bracket"], "plate_thickness_mm", 10)
    edited = DATA | {"records": DATA["records"] | {"bracket": thicker}}
    with pytest.raises(rv.ChangeError, match="differs from its own approved revision 1"):
        rv.baseline(s, edited, CONTENT, SETS, "engineering_owner", ORG)
    system = rv.baseline(s, DATA, CONTENT, SETS, "engineering_owner", ORG)
    assert system.parts["bracket"] == uuid.UUID(DATA["records"]["bracket"]["uuid"])


def test_a_combination_that_is_not_a_catalogue_row_fails(store: rv.RevisionStore) -> None:
    proposal = propose(store, {"nuts.nut_height_mm": 9})
    assert "nuts.design.selection.synthetic_nuts" in [c.id for c in proposal.checks if c.failed]
    assert proposal.suggestion is not None and not proposal.suggestion.closed  # the engineer's own value stands
    assert any("synthetic_nuts" in o for o in proposal.suggestion.open)


def test_the_complete_change_set_is_approved_as_one_revision_of_all_parts(store: rv.RevisionStore) -> None:
    proposal = rv.propose(store, change(STEP_6), CONTENT, SETS, ORG)
    assert proposal.approvable and proposal.impact is not None and proposal.impact.closed
    assert {p.name for p in proposal.parts} == {"bracket.Bracket", "wall.WallPlate"}  # the two parts with geometry
    rev = rv.approve(store, proposal.request.id, "engineering_owner", ORG)
    data = store.record_data(UUID, rev.number)
    values = {f"{s}.{n}": p["value"] for s, r in data["records"].items() for n, p in r["parameters"].items()}
    assert {k: values[k] for k in STEP_6} == STEP_6
    assert store.record_data(UUID, 1) == rv.bundle(read_record(SYSTEM), system_records(SYSTEM))  # kept


def test_the_what_if_command_reports_and_suggests(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["impact", str(SYSTEM), "--set", "bracket.hole_diameter_mm=13mm"]) == 1
    assert "- screws: screws.screw_diameter_mm" in capsys.readouterr().out
    two = ["--set", "bracket.hole_diameter_mm=13mm", "--set", "bracket.hole_u_mm=[28,72]mm", "--suggest"]
    assert main(["impact", str(SYSTEM), *two]) == 1
    assert "This suggestion completes the change set." in capsys.readouterr().out
    sets = [a for k, v in STEP_6.items() for a in ("--set", f"{k}={v}mm".replace(" ", ""))]
    assert main(["impact", str(SYSTEM), *sets]) == 0
    assert "Every interface holds" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("bracket.hole_diameter_mm=14mm", ("bracket.hole_diameter_mm", 14, "mm")),
        ("hole_u_mm=[25, 75] mm", ("hole_u_mm", [25, 75], "mm")),
        ("x=1.5e1", ("x", 15.0, None)),
        ("component_type=bracket", ("component_type", "bracket", None)),
        ("flag=true", ("flag", True, None)),
    ],
)
def test_set_values_are_parsed_with_their_unit(text: str, expected: tuple[str, Any, str | None]) -> None:
    op = parse_set(text)
    assert (op.target, op.value, op.unit) == expected


def _with(record: dict[str, Any], name: str, value: Any) -> dict[str, Any]:
    params = record["parameters"] | {name: record["parameters"][name] | {"value": value}}
    return record | {"parameters": params}
