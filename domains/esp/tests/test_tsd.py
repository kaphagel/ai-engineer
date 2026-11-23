"""ESP code parser and TSD importer, on synthetic data only (D-15)."""

from pathlib import Path

import pytest
from openpyxl import Workbook

from iaiep_esp.tsd.cli import main
from iaiep_esp.tsd.esp_code import EspCodeError, parse_esp_code
from iaiep_esp.tsd.importer import UnsupportedTemplateError, read_tsd

CODE = "2 x FTA- 2x30M 1x35S-3x90-120-A1-U0-E522-C133"
EXPANDED = {
    "E11": "2*FTA",
    "E13": 3,
    "F16": "M(400)",
    "G16": 3000,
    "F17": "M(400)",
    "G17": 3000,
    "F18": "S(500)",
    "G18": 3500,
    "G22": 9000,
    "G23": 9000,
    "G24": 9000,
    "G28": 12000,
    "E30": "Trough hopper",
    "E32": "U0",
}


def write_tsd(
    path: Path,
    *,
    code: str = CODE,
    expanded: dict[str, object] | None = None,
    pdd_shift: int = 0,
    load_column: str = "M",
    version: str = "2.0",
    edits: dict[tuple[str, str], object] | None = None,
) -> Path:
    """A synthetic TSD with the template v2.0 layout. ``pdd_shift`` moves the PDD rows as a project manager
    deleting or inserting rows would."""

    def p(row: int) -> int:
        return row + pdd_shift

    sheets: dict[str, dict[str, object]] = {
        "Project Data": {
            "B33": "Precipitator Code :",
            "G33": code,
            "B35": "Precipitator Application :",
            "G35": "Synthetic boiler",
            "B41": "No. of Chambers :",
            "G41": 2,
        },
        "ESP Code": {
            "K57": f"Template : Ver. {version} Dated : 01-01-2024",
            "B11": "Type of ESP :",
            "B13": "Number of Fields :",
            "B16": "Duct Spacing an Field Length:",
            "B22": "Field Width:",
            "B28": "Field Height:",
            "B30": "Type of Hopper :",
            "B32": "U-Code:",
            **(EXPANDED if expanded is None else expanded),
        },
        "PDD": {
            f"B{p(5)}": "Process data",
            f"H{p(5)}": "Design 1",
            f"B{p(9)}": "Gas temparature",
            f"F{p(9)}": "deg C",
            f"H{p(9)}": 160,
            f"B{p(17)}": "Collected dust",
            f"F{p(17)}": "t/hour",
            f"H{p(17)}": "2,5",
            f"B{p(20)}": "Amb. Temp deg C Min",
            f"F{p(20)}": -20,
            f"B{p(21)}": "Amb. Temp deg C Max",
            f"F{p(21)}": 35,
            f"B{p(22)}": "Altitude(m)",
            f"F{p(22)}": 100,
            f"B{p(24)}": "Sticky dust",
            f"F{p(24)}": "NO",
            f"B{p(25)}": "Abrasive dust",
            f"F{p(25)}": "yes",
            f"I{p(20)}": "Live Load on roof kN/m2",
            f"{load_column}{p(20)}": 2.5,
            f"I{p(21)}": "Live Load on access kN/m2",
            f"{load_column}{p(21)}": 5,
            f"I{p(22)}": "Snow Load  kN/m2",
            f"{load_column}{p(22)}": 1.5,
            f"I{p(23)}": "Wind Load kN/m2",
            f"{load_column}{p(23)}": "1,2 up to 20 m",
            f"B{p(27)}": "Temp deg C",
            f"F{p(27)}": "Operating",
            f"H{p(27)}": "Maximum",
            f"F{p(28)}": 160,
            f"H{p(28)}": 220,
            f"B{p(29)}": "Pressure kPa",
            f"F{p(29)}": "Operating",
            f"H{p(29)}": "Maximum",
            f"F{p(30)}": "-3",
            f"H{p(30)}": "-5/+5",
            f"B{p(31)}": "Dust density \nt/m3",
            f"F{p(31)}": "Hopper",
            f"H{p(31)}": "Transport",
            f"F{p(32)}": 0.8,
            f"H{p(32)}": 1.1,
        },
        "MD1": {},
        "MD2": {"A32": "HOPPER"},
        "DT": {},
    }
    md1 = [
        ("Casing side walls", "YES", "6 mm"),
        ("Hopper", "YES", "8 mm"),
        ("Trough", "YES", None),
        ("Pyramid", "NO", None),
        ("Flat bottom", "NO", None),
        ("Heating elements in hopper", "NO", None),
        ("Inspection door", "YES", "Standard"),
        ("Profile Standard", "YES", "EN"),
    ]
    for row, (label, included, spec) in enumerate(md1, start=10):
        sheets["MD1"] |= {f"B{row}": label, f"E{row}": included, f"F{row}": spec}
    md2 = ["Hopper rapping", "Hopper Level indicator", "Poke Holes", "Slide Gates", "Heating Elements"]
    md2 += ["Hammering Edges", "Bypass Chute", "thrmostat"]
    for row, label in enumerate(md2, start=37):
        sheets["MD2"] |= {f"B{row}": label, f"E{row}": "NO"}
    sheets["MD2"] |= {"E38": "YES", "F38": 2, "G38": "1-Level"}
    dt = ["Drag chain Conveyor", "Scraper Conveyor", "Rotary feeder", "Screw Conveyor", "Double Cone Valve"]
    dt += ["Double Flap Valve"]
    for row, label in enumerate(dt, start=9):
        sheets["DT"] |= {f"B{row}": label, f"D{row}": "YES" if row == 9 else "NO"}
    for (sheet, cell), value in (edits or {}).items():
        sheets[sheet][cell] = value

    wb = Workbook()
    wb.remove(wb.worksheets[0])
    for name, cells in sheets.items():
        ws = wb.create_sheet(name)
        for cell, value in cells.items():
            ws[cell] = value
    wb.save(path)
    return path


# ESP code


def test_esp_code_expands_groups_into_fields() -> None:
    esp = parse_esp_code(CODE)
    assert (esp.chambers, esp.esp_type, esp.field_height_mm, esp.hopper_type_name) == (2, "FTA", 12000, "Trough hopper")
    assert [(f.number, f.length_mm, f.duct_spacing_mm, f.width_mm) for f in esp.fields] == [
        (1, 3000, 400, 9000),
        (2, 3000, 400, 9000),
        (3, 3500, 500, 9000),
    ]
    assert {f.discharge.code for f in esp.fields} == {"E522"}
    d, c = esp.fields[0].discharge, esp.fields[0].collecting
    assert (d.electrode_type_name, d.electrode_levels, d.drive_name) == ("Multipeak electrodes", 2, "Rapper top drive")
    assert (c.drive, c.plate_type, c.rapping_position) == (1, 3, 3)


def test_esp_code_in_the_templates_normalised_form() -> None:
    """Groups written together, as the template's decoder writes them; the count is the digit before '*'."""
    esp = parse_esp_code("FTA-2*32H2*36M-2*642*66-115-A7-U0-1*E5223*E122-4*C133")
    assert esp.chambers is None
    assert [f.length_mm for f in esp.fields] == [3200, 3200, 3600, 3600]
    assert [f.width_mm for f in esp.fields] == [6400, 6400, 6600, 6600]
    assert [f.discharge.code for f in esp.fields] == ["E522", "E122", "E122", "E122"]


def test_duct_spacing_x_is_not_a_count_separator() -> None:
    """The template's decoder replaces every X with '*' and so misreads spacing X (600 mm)."""
    esp = parse_esp_code("FTA-2x30X1x28H-64-100-A2-U0-E522-C133")
    assert [(f.length_mm, f.duct_spacing_mm) for f in esp.fields] == [(3000, 600), (3000, 600), (2800, 300)]


def test_esp_code_errors_are_listed_together() -> None:
    with pytest.raises(EspCodeError) as e:
        parse_esp_code("FTA-2x30M-3x64-1.5-B1-U0-E522-C133")
    message = str(e.value)
    assert "field widths: the groups give 3 fields, the field groups give 2" in message
    assert "field height" in message
    assert "hopper type" in message
    with pytest.raises(EspCodeError, match="expected 8 sections"):
        parse_esp_code("FTA-2x30M-64-100-A2-U0-E522")


def test_codes_missing_from_the_template_tables_are_reported() -> None:
    esp = parse_esp_code("FTA-1x30M-64-100-A9-U0-E922-C143")
    assert esp.hopper_type_name is None
    assert esp.unknown_codes() == [
        "hopper type A9",
        "field 1: electrode type 9 in E922",
        "field 1: collecting plate type 4 in C143",
    ]


# TSD importer


def test_reads_every_value_with_its_cell(tmp_path: Path) -> None:
    basis = read_tsd(write_tsd(tmp_path / "tsd.xlsx"))
    assert basis.esp is not None and len(basis.esp.fields) == 3
    assert basis.project.chambers.value == 2
    assert basis.process.design_case.value == "Design 1"
    assert (basis.process.collected_dust_t_h.value, basis.process.collected_dust_t_h.source) == (2.5, "PDD!H17")
    m = basis.mechanical
    assert (m.dust_density_hopper_t_m3.value, m.dust_density_hopper_t_m3.source) == (0.8, "PDD!F32")
    assert (m.sticky_dust.value, m.abrasive_dust.value) == (False, True)
    assert (m.design_pressure_unit.value, m.design_pressure_maximum.value) == ("kPa", "-5/+5")
    assert (basis.casing.hopper_plate_thickness_mm.value, basis.casing.hopper_plate_thickness_mm.source) == (
        8.0,
        "MD1!F11",
    )
    level = basis.hopper_accessories[1]
    assert (level.name, level.included.value, level.quantity.value) == ("Hopper Level indicator", True, "2")
    assert [d.name for d in basis.dust_transport if d.included.value] == ["Drag chain Conveyor"]
    # Free text where a number is expected: kept, not interpreted, reported.
    assert (m.wind_load_kn_m2.value, m.wind_load_kn_m2.raw) == (None, "1,2 up to 20 m")
    assert [(f.severity, f.sources) for f in basis.findings] == [("warning", ["PDD!M23"])]


def test_rows_and_columns_moved_by_the_project_manager_are_followed(tmp_path: Path) -> None:
    basis = read_tsd(write_tsd(tmp_path / "tsd.xlsx", pdd_shift=-4, load_column="L"))
    m = basis.mechanical
    assert (m.dust_density_hopper_t_m3.value, m.dust_density_hopper_t_m3.source) == (0.8, "PDD!F28")
    assert (m.snow_load_kn_m2.value, m.snow_load_kn_m2.source) == (1.5, "PDD!L18")
    assert basis.process.collected_dust_t_h.source == "PDD!H13"
    assert not basis.errors


def test_values_with_a_wrong_heading_unit_or_ambiguous_label_are_not_read(tmp_path: Path) -> None:
    edits: dict[tuple[str, str], object] = {
        ("PDD", "F31"): "Transport",  # heading
        ("PDD", "F17"): "kg/hour",  # unit
        ("MD1", "B20"): "Hopper",  # second row labelled "Hopper"
    }
    basis = read_tsd(write_tsd(tmp_path / "tsd.xlsx", edits=edits))
    assert basis.mechanical.dust_density_hopper_t_m3.value is None
    assert basis.mechanical.dust_density_transport_t_m3.value == 1.1
    assert basis.process.collected_dust_t_h.value is None
    assert basis.casing.hopper_plate_thickness_mm.value is None
    assert {tuple(f.sources) for f in basis.errors} == {("PDD!F31",), ("PDD!F17",), ("MD1!B11", "MD1!B20")}


def test_esp_code_is_checked_against_the_expanded_fields_and_chambers(tmp_path: Path) -> None:
    edits: dict[tuple[str, str], object] = {("Project Data", "G41"): 1}
    expanded = EXPANDED | {"G18": 3000, "G24": 8800}
    basis = read_tsd(write_tsd(tmp_path / "tsd.xlsx", expanded=expanded, edits=edits))
    assert sorted(f.sources[-1] for f in basis.errors) == ["ESP Code!G18", "ESP Code!G24", "Project Data!G41"]
    assert all(f.sources[0] == "Project Data!G33" for f in basis.errors)


def test_expanded_fields_not_calculated_by_excel(tmp_path: Path) -> None:
    basis = read_tsd(write_tsd(tmp_path / "tsd.xlsx", expanded={}))
    assert [(f.severity, f.sources) for f in basis.findings if f.severity != "warning"] == [("info", ["ESP Code!E11"])]


def test_hopper_type_and_md1_hopper_rows_disagree(tmp_path: Path) -> None:
    edits: dict[tuple[str, str], object] = {("MD1", "E12"): "NO", ("MD1", "E14"): "YES"}
    basis = read_tsd(write_tsd(tmp_path / "tsd.xlsx", edits=edits))
    assert [f.sources for f in basis.findings if "hopper type A1" in f.message] == [["MD1!E12"], ["MD1!E14"]]


def test_unparseable_esp_code_is_an_error_not_an_exception(tmp_path: Path) -> None:
    basis = read_tsd(write_tsd(tmp_path / "tsd.xlsx", code="FTA-2x30M"))
    assert basis.esp is None
    assert [f.sources for f in basis.errors] == [["Project Data!G33"]]


def test_cli(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = tmp_path / "basis.json"
    assert main([str(write_tsd(tmp_path / "tsd.xlsx")), "--out", str(out)]) == 0
    assert "field 3: length 3500 mm" in capsys.readouterr().out
    assert '"source": "PDD!F32"' in out.read_text()
    assert main([str(write_tsd(tmp_path / "old.xlsx", version="1.0"))]) == 2
    with pytest.raises(UnsupportedTemplateError, match=r"1\.0 is not supported"):
        read_tsd(tmp_path / "old.xlsx")


def test_tsd_values_become_expectations_for_the_extraction(tmp_path: Path) -> None:
    from iaiep_esp.tsd.target import TARGET, expectations_from_tsd

    empty_altitude: dict[tuple[str, str], object] = {("PDD", "F22"): None}
    expectations = expectations_from_tsd(read_tsd(write_tsd(tmp_path / "tsd.xlsx", edits=empty_altitude)))
    assert set(expectations) == {f.field for f in TARGET.fields}
    density = expectations["mechanical.dust_density_hopper_t_m3"]
    assert (density.status, density.value, density.source) == (["found"], 0.8, "PDD!F32")
    assert expectations["mechanical.abrasive_dust"].value == "yes"
    assert expectations["hopper_accessories.level_indicator.included"].value == "yes"
    # Free text in the TSD, design pressures and empty cells have no ground truth.
    for name in ("mechanical.wind_load_kn_m2", "mechanical.design_pressure_operating_kpa", "mechanical.altitude_m"):
        assert expectations[name].status == ["unknown"], name
