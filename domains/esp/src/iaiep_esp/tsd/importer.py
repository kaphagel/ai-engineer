"""TSD importer, template v2.0 (Appendix B.2 F-3, v4 §10.4; Appendix C.1).

Reads the company's technical specification document (TSD, one Excel workbook per ESP) into a design basis in
which every value carries its cell reference. Deterministic, no AI. The workbook is read as last saved by Excel
(cached formula results); nothing is recalculated.

What the importer does not do:

- It never invents or completes a value. A cell that holds free text where a number is expected keeps its text
  in ``raw``, its ``value`` stays empty and a finding is reported.
- It does not interpret design pressure, seismic or wind data: those cells mix units, cases and conditions.
- Values are not approved design criteria (E-02). What the hopper needs and the TSD does not give is listed in
  ``doc/tsd-hopper-mapping.md``.

Project managers insert and delete rows and columns, so the same template version does not give stable cell
positions. Every value is therefore located by its row label (which must occur exactly once in its column), and
the column headings and unit cells next to it are compared with the template. A value whose label, heading or unit
does not match is not read; an error finding says why. Only the formula-driven sheet 'ESP Code' is read by fixed
cell, and its labels are checked as well.
"""

import hashlib
import re
import warnings
from datetime import date, datetime, time
from pathlib import Path
from typing import Literal

from openpyxl import load_workbook
from openpyxl.utils import column_index_from_string, get_column_letter
from openpyxl.workbook.workbook import Workbook
from pydantic import BaseModel, ConfigDict

from iaiep_esp.tsd.esp_code import HOPPER_TYPES, EspCode, EspCodeError, parse_esp_code

TEMPLATE_VERSION = "2.0"
DESIGN_BASIS_SCHEMA_VERSION = 1

type Raw = bool | int | float | str | None
type Severity = Literal["error", "warning", "info"]


class UnsupportedTemplateError(ValueError):
    """The workbook is not a TSD of a supported template version."""


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Sourced[T](_Model):
    """A value read from one cell. ``value`` is None when the cell is empty, cannot be interpreted or could not be
    located; ``raw`` is the cell content as read."""

    value: T | None
    raw: Raw
    source: str  # "<sheet>!<cell>", or "<sheet>!?" when the cell could not be located


class Finding(_Model):
    severity: Severity
    message: str
    sources: list[str]


class ScopeItem(_Model):
    """One row of a scope table (sheets MD1, MD2, DT): included yes/no and the specification as written."""

    name: str
    included: Sourced[bool]
    specification: Sourced[str]


class Accessory(_Model):
    """A hopper accessory row of sheet MD2."""

    name: str
    included: Sourced[bool]
    quantity: Sourced[str]
    specification_1: Sourced[str]
    specification_2: Sourced[str]


class ProjectData(_Model):
    esp_code: Sourced[str]
    application: Sourced[str]
    chambers: Sourced[int]


class ProcessData(_Model):
    """Sheet PDD, first process case column. Case names are project-specific ('Design 1', 'Case II', ...)."""

    design_case: Sourced[str]
    gas_temperature_c: Sourced[float]
    collected_dust_t_h: Sourced[float]


class MechanicalDesign(_Model):
    """Sheet PDD, mechanical design data."""

    ambient_temperature_min_c: Sourced[float]
    ambient_temperature_max_c: Sourced[float]
    altitude_m: Sourced[float]
    sticky_dust: Sourced[bool]
    abrasive_dust: Sourced[bool]
    live_load_roof_kn_m2: Sourced[float]
    live_load_access_kn_m2: Sourced[float]
    snow_load_kn_m2: Sourced[float]
    wind_load_kn_m2: Sourced[float]
    design_temperature_operating_c: Sourced[float]
    design_temperature_maximum_c: Sourced[float]
    # Free text: the unit is written in the row label and differs between projects; cases need a person.
    design_pressure_unit: Sourced[str]
    design_pressure_operating: Sourced[str]
    design_pressure_maximum: Sourced[str]
    dust_density_hopper_t_m3: Sourced[float]
    dust_density_transport_t_m3: Sourced[float]


class Casing(_Model):
    """Sheet MD1: casing and hopper scope."""

    casing_side_walls: ScopeItem
    casing_plate_thickness_mm: Sourced[float]
    hopper: ScopeItem
    hopper_plate_thickness_mm: Sourced[float]
    trough: ScopeItem
    pyramid: ScopeItem
    flat_bottom: ScopeItem
    hopper_heating: ScopeItem
    inspection_door: ScopeItem
    profile_standard: ScopeItem


class TsdDesignBasis(_Model):
    schema_version: int = DESIGN_BASIS_SCHEMA_VERSION
    file_name: str
    file_sha256: str
    template_version: Sourced[str]
    project: ProjectData
    esp: EspCode | None  # None: the ESP code cannot be parsed (see findings)
    process: ProcessData
    mechanical: MechanicalDesign
    casing: Casing
    hopper_accessories: list[Accessory]
    dust_transport: list[ScopeItem]
    findings: list[Finding]

    @property
    def errors(self) -> list[Finding]:
        return [f for f in self.findings if f.severity == "error"]


# Template v2.0 labels.
_VERSION_CELL = ("ESP Code", "K57")
_MD1_ROWS = {
    "casing_side_walls": "Casing side walls",
    "hopper": "Hopper",
    "trough": "Trough",
    "pyramid": "Pyramid",
    "flat_bottom": "Flat bottom",
    "hopper_heating": "Heating elements in hopper",
    "inspection_door": "Inspection door",
    "profile_standard": "Profile Standard",
}
_MD2_ACCESSORIES = [
    "Hopper rapping",
    "Hopper Level indicator",
    "Poke Holes",
    "Slide Gates",
    "Heating Elements",
    "Hammering Edges",
    "Bypass Chute",
    "thrmostat",  # sic
]
_DT_ROWS = [
    "Drag chain Conveyor",
    "Scraper Conveyor",
    "Rotary feeder",
    "Screw Conveyor",
    "Double Cone Valve",
    "Double Flap Valve",
]
_LOAD_COLUMNS = ("J", "N")  # the load values sit somewhere right of their labels in column I
# Expanded fields on sheet 'ESP Code', calculated by the template from the code. Rows 20 and 26 (fifth field)
# show dm instead of mm in template v2.0.
_EXPANDED_LENGTH_ROWS = range(16, 21)
_EXPANDED_WIDTH_ROWS = range(22, 27)
_DM_ROWS = {20, 26}
# Which MD1 hopper row is expected to be YES for each hopper type. An assumption to be confirmed by the engineering
# owner, hence warnings, not errors.
_HOPPER_ROW_FOR_TYPE = {"A1": "trough", "A6": "trough", "A2": "pyramid", "A3": "flat_bottom", "A7": "flat_bottom"}

_NUMBER = re.compile(r"([-+]?\d+(?:[.,]\d+)?)\s*([^\d\s]*)")


def _ref(sheet: str, cell: str | None) -> str:
    return f"{sheet}!{cell or '?'}"


def _norm(text: object) -> str:
    return " ".join(str(text).split()).casefold().rstrip(" :")


class _Reader:
    def __init__(self, wb: Workbook) -> None:
        self.wb = wb
        self.findings: list[Finding] = []
        self._checked: dict[tuple[str, str, str], object] = {}

    def finding(self, severity: Severity, message: str, *sources: str) -> None:
        self.findings.append(Finding(severity=severity, message=message, sources=list(sources)))

    def raw(self, sheet: str, cell: str | None) -> Raw:
        if cell is None or sheet not in self.wb.sheetnames:
            return None
        v = self.wb[sheet][cell].value
        if isinstance(v, datetime | date | time):
            return v.isoformat()
        if isinstance(v, str):
            return v.strip() or None
        return v if isinstance(v, bool | int | float) else None

    def row_of(self, sheet: str, label: str, column: str = "B") -> int | None:
        """The one row whose label in ``column`` starts with ``label``. Missing or ambiguous labels are reported
        once."""
        key = (sheet, column, label)
        if key not in self._checked:
            rows: list[int] = []
            if sheet in self.wb.sheetnames:
                ws = self.wb[sheet]
                rows = [
                    row
                    for row in range(1, ws.max_row + 1)
                    if (v := self.raw(sheet, f"{column}{row}")) is not None and _norm(v).startswith(_norm(label))
                ]
            self._checked[key] = rows[0] if len(rows) == 1 else None
            if sheet not in self.wb.sheetnames:
                self.finding("error", f"sheet {sheet!r} is missing", _ref(sheet, None))
            elif not rows:
                self.finding("error", f"label {label!r} not found in column {column}; not read", _ref(sheet, None))
            elif len(rows) > 1:
                cells = [_ref(sheet, f"{column}{r}") for r in rows]
                self.finding("error", f"label {label!r} found {len(rows)} times; not read", *cells)
        row = self._checked[key]
        return row if isinstance(row, int) else None

    def heading_ok(self, sheet: str, cell: str, expected: str) -> bool:
        """A column heading or unit cell matches the template. A mismatch is reported once."""
        key = (sheet, cell, expected)
        if key not in self._checked:
            actual = self.raw(sheet, cell)
            self._checked[key] = actual is not None and _norm(actual).startswith(_norm(expected))
            if not self._checked[key]:
                self.finding(
                    "error",
                    f"expected {expected!r}, found {actual!r}: differs from template v{TEMPLATE_VERSION}; not read",
                    _ref(sheet, cell),
                )
        return self._checked[key] is True

    def cell(self, sheet: str, label: str, column: str, row_offset: int = 0, label_column: str = "B") -> str | None:
        row = self.row_of(sheet, label, label_column)
        return None if row is None else f"{column}{row + row_offset}"

    def text(self, sheet: str, cell: str | None) -> Sourced[str]:
        raw = self.raw(sheet, cell)
        return Sourced[str](value=None if raw is None else str(raw), raw=raw, source=_ref(sheet, cell))

    def number(self, sheet: str, cell: str | None, unit: str = "") -> Sourced[float]:
        """A number. Text such as '5 mm' or '1,5' is accepted if its unit, when written, is ``unit``."""
        raw = self.raw(sheet, cell)
        value: float | None = None
        if isinstance(raw, int | float) and not isinstance(raw, bool):
            value = float(raw)
        elif isinstance(raw, str):
            m = _NUMBER.fullmatch(raw)
            if m and _norm(m[2]) in {"", _norm(unit)}:
                value = float(m[1].replace(",", "."))
        if raw is not None and value is None:
            expected = f"a number in {unit}" if unit else "a number"
            self.finding("warning", f"{raw!r} is not {expected}; kept as text, not interpreted", _ref(sheet, cell))
        return Sourced[float](value=value, raw=raw, source=_ref(sheet, cell))

    def integer(self, sheet: str, cell: str | None) -> Sourced[int]:
        n = self.number(sheet, cell)
        value = int(n.value) if n.value is not None and n.value.is_integer() else None
        if n.value is not None and value is None:
            self.finding("warning", f"{n.raw!r} is not a whole number", n.source)
        return Sourced[int](value=value, raw=n.raw, source=n.source)

    def yes_no(self, sheet: str, cell: str | None) -> Sourced[bool]:
        raw = self.raw(sheet, cell)
        value = {"yes": True, "no": False}.get(_norm(raw)) if isinstance(raw, str) else None
        if raw is not None and value is None:
            self.finding("warning", f"{raw!r} is not YES or NO", _ref(sheet, cell))
        return Sourced[bool](value=value, raw=raw, source=_ref(sheet, cell))

    def scope_item(self, sheet: str, name: str, included: str, specification: str) -> ScopeItem:
        return ScopeItem(
            name=name,
            included=self.yes_no(sheet, self.cell(sheet, name, included)),
            specification=self.text(sheet, self.cell(sheet, name, specification)),
        )


def _template_version(r: _Reader) -> Sourced[str]:
    raw = r.raw(*_VERSION_CELL)
    m = re.search(r"Ver\.\s*(\d+(?:\.\d+)*)", str(raw)) if raw is not None else None
    if m is None:
        raise UnsupportedTemplateError(f"no TSD template version in {_ref(*_VERSION_CELL)}: {raw!r}")
    if m[1] != TEMPLATE_VERSION:
        raise UnsupportedTemplateError(f"TSD template version {m[1]} is not supported (only {TEMPLATE_VERSION})")
    return Sourced[str](value=m[1], raw=raw, source=_ref(*_VERSION_CELL))


def _read_process(r: _Reader) -> ProcessData:
    s = "PDD"
    header = r.row_of(s, "Process data")
    case_cell = None if header is None else f"H{header}"

    def value(label: str, unit: str) -> Sourced[float]:
        row = r.row_of(s, label)
        ok = case_cell is not None and row is not None and r.heading_ok(s, f"F{row}", unit)
        return r.number(s, f"H{row}" if ok else None)

    return ProcessData(
        design_case=r.text(s, case_cell),
        gas_temperature_c=value("Gas tem", "deg C"),  # the template spells it "temparature"
        collected_dust_t_h=value("Collected dust", "t/hour"),
    )


def _read_mechanical(r: _Reader) -> MechanicalDesign:
    s = "PDD"

    def load(label: str) -> Sourced[float]:
        row = r.row_of(s, label, "I")
        if row is None:
            return r.number(s, None)
        first, last = (column_index_from_string(c) for c in _LOAD_COLUMNS)
        cells = [f"{get_column_letter(c)}{row}" for c in range(first, last + 1)]
        return r.number(s, next((c for c in cells if r.raw(s, c) is not None), cells[-1]))

    def below(label: str, column: str, heading: str) -> str | None:
        """Cell under a column heading in the row of ``label``: the two-row tables of PDD."""
        row = r.row_of(s, label)
        return f"{column}{row + 1}" if row is not None and r.heading_ok(s, f"{column}{row}", heading) else None

    pressure_row = r.row_of(s, "Pressure")
    unit_cell = None if pressure_row is None else f"B{pressure_row}"
    unit_raw = r.raw(s, unit_cell)
    unit = str(unit_raw)[len("Pressure") :].strip() if unit_raw is not None else None
    return MechanicalDesign(
        ambient_temperature_min_c=r.number(s, r.cell(s, "Amb. Temp deg C Min", "F")),
        ambient_temperature_max_c=r.number(s, r.cell(s, "Amb. Temp deg C Max", "F")),
        altitude_m=r.number(s, r.cell(s, "Altitude(m)", "F")),
        sticky_dust=r.yes_no(s, r.cell(s, "Sticky dust", "F")),
        abrasive_dust=r.yes_no(s, r.cell(s, "Abrasive dust", "F")),
        live_load_roof_kn_m2=load("Live Load on roof kN/m2"),
        live_load_access_kn_m2=load("Live Load on access kN/m2"),
        snow_load_kn_m2=load("Snow Load kN/m2"),
        wind_load_kn_m2=load("Wind Load kN/m2"),
        design_temperature_operating_c=r.number(s, below("Temp deg C", "F", "Operating")),
        design_temperature_maximum_c=r.number(s, below("Temp deg C", "H", "Maximum")),
        design_pressure_unit=Sourced[str](value=unit or None, raw=unit_raw, source=_ref(s, unit_cell)),
        design_pressure_operating=r.text(s, below("Pressure", "F", "Operating")),
        design_pressure_maximum=r.text(s, below("Pressure", "H", "Maximum")),
        dust_density_hopper_t_m3=r.number(s, below("Dust density t/m3", "F", "Hopper")),
        dust_density_transport_t_m3=r.number(s, below("Dust density t/m3", "H", "Transport")),
    )


def _read_casing(r: _Reader) -> Casing:
    s = "MD1"
    items = {name: r.scope_item(s, label, "E", "F") for name, label in _MD1_ROWS.items()}
    return Casing(
        casing_side_walls=items["casing_side_walls"],
        casing_plate_thickness_mm=r.number(s, r.cell(s, _MD1_ROWS["casing_side_walls"], "F"), unit="mm"),
        hopper=items["hopper"],
        hopper_plate_thickness_mm=r.number(s, r.cell(s, _MD1_ROWS["hopper"], "F"), unit="mm"),
        trough=items["trough"],
        pyramid=items["pyramid"],
        flat_bottom=items["flat_bottom"],
        hopper_heating=items["hopper_heating"],
        inspection_door=items["inspection_door"],
        profile_standard=items["profile_standard"],
    )


def _read_accessories(r: _Reader) -> list[Accessory]:
    s = "MD2"
    return [
        Accessory(
            name=name,
            included=r.yes_no(s, r.cell(s, name, "E")),
            quantity=r.text(s, r.cell(s, name, "F")),
            specification_1=r.text(s, r.cell(s, name, "G")),
            specification_2=r.text(s, r.cell(s, name, "H")),
        )
        for name in _MD2_ACCESSORIES
    ]


def _check_esp_code(r: _Reader, esp: EspCode, project: ProjectData) -> None:
    """Compare the parsed code with the fields the template expanded on sheet 'ESP Code', and with the chambers."""
    s, code_ref = "ESP Code", project.esp_code.source
    for unknown in esp.unknown_codes():
        r.finding("warning", f"ESP code: {unknown} is not in the template v{TEMPLATE_VERSION} tables", code_ref)

    type_shown = f"{esp.chambers}*{esp.esp_type}" if esp.chambers else esp.esp_type
    expected: list[tuple[str, str | int, tuple[str, str]]] = [
        ("E11", type_shown, ("B11", "Type of ESP")),
        ("E13", len(esp.fields), ("B13", "Number of Fields")),
        ("G28", esp.field_height_mm, ("B28", "Field Height")),
        ("E32", esp.u_code, ("B32", "U-Code")),
    ]
    if esp.hopper_type_name:
        expected.append(("E30", esp.hopper_type_name, ("B30", "Type of Hopper")))
    padded = [*esp.fields, *[None] * len(_EXPANDED_LENGTH_ROWS)]
    for row, field in zip(_EXPANDED_LENGTH_ROWS, padded, strict=False):
        factor = 100 if row in _DM_ROWS else 1
        spacing = ("B16", "Duct Spacing")
        expected.append((f"F{row}", f"{field.duct_spacing_code}({field.duct_spacing_mm})" if field else "", spacing))
        expected.append((f"G{row}", field.length_mm // factor if field else "", spacing))
    for row, field in zip(_EXPANDED_WIDTH_ROWS, padded, strict=False):
        factor = 100 if row in _DM_ROWS else 1
        expected.append((f"G{row}", field.width_mm // factor if field else "", ("B22", "Field Width")))

    shown = [(cell, r.raw(s, cell), value, label) for cell, value, label in expected if r.raw(s, cell) is not None]
    if not shown:
        r.finding(
            "info",
            "the expanded fields on sheet 'ESP Code' have no calculated values (file not saved by Excel); "
            "cross-check skipped",
            _ref(s, "E11"),
        )
    for cell, actual, value, (label_cell, label) in shown:
        if not r.heading_ok(s, label_cell, label):
            continue
        if isinstance(value, str):
            same = _norm(re.sub(r"^(\d+)\s*[xX*]\s*", r"\1*", str(actual))) == _norm(value)
        else:
            same = isinstance(actual, int | float) and not isinstance(actual, bool) and float(actual) == value
        if not same:
            r.finding(
                "error", f"the ESP code gives {value!r}, sheet 'ESP Code' shows {actual!r}", code_ref, _ref(s, cell)
            )

    chambers = project.chambers.value
    if chambers is not None and chambers != (esp.chambers or 1):
        written = esp.chambers or "not written (1 assumed)"
        r.finding(
            "error" if esp.chambers else "warning",
            f"chambers: the ESP code gives {written}, the project data give {chambers}",
            code_ref,
            project.chambers.source,
        )


def _check_hopper_type(r: _Reader, esp: EspCode, casing: Casing) -> None:
    expected_row = _HOPPER_ROW_FOR_TYPE.get(esp.hopper_type)
    if expected_row is None:
        return
    for name in ("trough", "pyramid", "flat_bottom"):
        item: ScopeItem = getattr(casing, name)
        if item.included.value is not None and item.included.value != (name == expected_row):
            r.finding(
                "warning",
                f"hopper type {esp.hopper_type} ({HOPPER_TYPES[esp.hopper_type]}) but {item.name!r} is "
                f"{'YES' if item.included.value else 'NO'} (expected mapping not yet confirmed, E-02)",
                item.included.source,
            )


def read_tsd(path: Path) -> TsdDesignBasis:
    """Read a TSD workbook of template v2.0. Raises UnsupportedTemplateError for other workbooks."""
    data = path.read_bytes()
    with warnings.catch_warnings():
        # openpyxl drops data-validation extensions (the dropdown lists); they are not needed here.
        warnings.filterwarnings("ignore", category=UserWarning, module="openpyxl")
        wb = load_workbook(path, data_only=True)
    r = _Reader(wb)
    template_version = _template_version(r)

    s = "Project Data"
    project = ProjectData(
        esp_code=r.text(s, r.cell(s, "Precipitator Code", "G")),
        application=r.text(s, r.cell(s, "Precipitator Application", "G")),
        chambers=r.integer(s, r.cell(s, "No. of Chambers", "G")),
    )
    process = _read_process(r)
    mechanical = _read_mechanical(r)
    casing = _read_casing(r)
    accessories = _read_accessories(r)
    dust_transport = [r.scope_item("DT", name, "D", "E") for name in _DT_ROWS]

    esp: EspCode | None = None
    if project.esp_code.value is None:
        r.finding("error", "no ESP code", project.esp_code.source)
    else:
        try:
            esp = parse_esp_code(project.esp_code.value)
        except EspCodeError as e:
            r.finding("error", f"ESP code: {e}", project.esp_code.source)
    if esp is not None:
        _check_esp_code(r, esp, project)
        _check_hopper_type(r, esp, casing)

    return TsdDesignBasis(
        file_name=path.name,
        file_sha256=hashlib.sha256(data).hexdigest(),
        template_version=template_version,
        project=project,
        esp=esp,
        process=process,
        mechanical=mechanical,
        casing=casing,
        hopper_accessories=accessories,
        dust_transport=dust_transport,
        findings=r.findings,
    )
