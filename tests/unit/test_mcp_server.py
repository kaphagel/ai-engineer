"""Experimental MCP server (ADR-0018): read-only tools that answer from the rules and the plan builder, public
records only, refusals with their reason."""

import shutil
from pathlib import Path

import pytest

from iaiep.mcp_server import (
    Records,
    Refused,
    compare_variant,
    create_server,
    explain_value,
    list_content,
    plan_summary,
    validate_record,
)

EXAMPLES = Path(__file__).parents[2] / "domains" / "esp" / "examples"
RECORDS = Records((EXAMPLES,))
HOPPER = "hopper_synthetic.toml"


def test_the_public_records_and_their_domain_content_are_listed() -> None:
    listed = list_content(RECORDS)
    names = [r["name"] for r in listed["records"]]
    assert HOPPER in names and "inlet_screen_synthetic.toml" in names
    assert "hopper_sizing_synthetic.toml" not in names  # a sizing file, not an EKM record
    esp = listed["domains"]["esp"]
    assert "esp.hopper-trough" in {p["id"] for p in esp["patterns"]}
    assert all(item["id"].endswith("-synthetic") for item in esp["library"])


def test_a_record_is_validated_with_its_failed_rules_assumed_values_and_builder_refusals() -> None:
    ok = validate_record(RECORDS, HOPPER)
    assert ok["ok"] and "min_valley_angle_deg" in ok["assumed_values"] and ok["unapproved_rules"]
    assert ok["structural_sizing"]["status"] == "not_sized"
    wide = validate_record(RECORDS, HOPPER, {"top_width_outside_mm": 3800 * 1.6})
    assert not wide["ok"] and [r["rule"] for r in wide["failed_rules"]] == ["min-valley-angle@0.1.0"]
    low = validate_record(RECORDS, HOPPER, {"tier_heights_mm": [1000, 1000, 1100, 1100]})
    assert not low["ok"] and "does not fit on SideRight-T2" in low["error"]


def test_a_derived_value_is_explained_by_its_rule_and_inputs_and_a_given_one_by_what_uses_it() -> None:
    angle = explain_value(RECORDS, HOPPER, "valley_angle_deg")
    assert angle["status"] == "derived" and angle["derived_by"]["rule"] == "valley-angle@0.1.0"
    assert angle["derived_by"]["inputs"]["height_mm"] == 4200 and angle["derived_by"]["approved"] is False
    height = explain_value(RECORDS, HOPPER, "height_mm")
    assert height["status"] == "specified" and height["source"]
    assert "valley_angle_deg" in height["used_by"]["values"] and "brackets" in height["used_by"]["elements"]


def test_a_variant_is_compared_with_the_record_and_a_refused_variant_gives_the_reason() -> None:
    longer = compare_variant(RECORDS, HOPPER, {"top_length_outside_mm": 9000, "slot_length_inside_mm": 7500})
    assert longer["ok"] and longer["mass_difference_kg"] > 0 and longer["parts_changed"]["count"] > 0
    assert longer["variant"]["structural_sizing"]["status"] == "not_sized"
    assert longer["variant"]["overall_size_mm"][0] > longer["base"]["overall_size_mm"][0]
    refused = compare_variant(RECORDS, HOPPER, {"tier_heights_mm": [1000, 1000, 1100, 1100]})
    assert not refused["ok"] and "does not fit" in refused["error"]
    summary = plan_summary(RECORDS, "inlet_screen_synthetic.toml", {"plate_count": 6})
    assert summary["ok"] and summary["parts_by_role"]["screen plate"] == 6
    # A design-basis value (ADR-0019) can be changed too: the variant overrides it in the record.
    wider = compare_variant(RECORDS, HOPPER, {"panel_gap_mm": 40})
    assert wider["ok"] and wider["parts_changed"]["count"] > 0


def test_paths_confidential_or_unknown_records_and_unknown_parameters_are_refused(tmp_path: Path) -> None:
    with pytest.raises(Refused, match="by its file name, not a path"):
        validate_record(RECORDS, "../../data/reference/esp-project/hopper_record.toml")
    with pytest.raises(Refused, match=r"did you mean hopper_synthetic\.toml"):
        validate_record(RECORDS, "hoper_synthetic.toml")
    with pytest.raises(Refused, match="did you mean top_length_outside_mm"):
        plan_summary(RECORDS, HOPPER, {"top_lenght_outside_mm": 9000})
    with pytest.raises(Refused, match="not an EKM record"):
        validate_record(RECORDS, "hopper_sizing_synthetic.toml")
    secret = tmp_path / "secret.toml"
    shutil.copy(EXAMPLES / HOPPER, secret)
    secret.write_text(
        secret.read_text().replace('data_classification = "public"', 'data_classification = "confidential"')
    )
    with pytest.raises(Refused, match="classified 'confidential'"):
        validate_record(Records((tmp_path,)), "secret.toml")
    assert list_content(Records((tmp_path,)))["records"] == []


@pytest.mark.anyio
async def test_the_mcp_server_offers_read_only_tools_and_returns_refusals_with_their_reason() -> None:
    from mcp.server.mcpserver.exceptions import ToolError

    server = create_server(RECORDS)
    tools = await server.list_tools()
    assert {t.name for t in tools} == {
        "iaiep_list_content",
        "iaiep_validate_record",
        "iaiep_explain_value",
        "iaiep_plan_summary",
        "iaiep_compare_variant",
    }
    assert all(t.annotations and t.annotations.read_only_hint for t in tools)
    result = await server.call_tool("iaiep_plan_summary", {"record": "casing_wall_synthetic.toml"})
    assert not result.is_error and result.structured_content and result.structured_content["ok"]
    with pytest.raises(ToolError, match="by its file name, not a path"):
        await server.call_tool("iaiep_validate_record", {"record": "/etc/passwd"})
