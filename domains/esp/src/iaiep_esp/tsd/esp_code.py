"""ESP code parser, TSD template v2.0.

The ESP code describes the configuration of a whole precipitator in one string, for example
``2xFTA-2x32M 1x36S-2x64 1x66-115-A1-U0-E522-C133`` (synthetic), with eight sections separated by ``-``:

1. chambers and ESP type: ``[<chambers>x]<type>``
2. field groups: ``<count>x<field length dm><duct spacing letter>``, one group per field size
3. field widths: ``<count>x<width dm>`` groups, or one width for every field
4. field height in dm
5. hopper type: ``A<n>``
6. U-code (meaning not yet known, kept as written)
7. discharge system: ``E<electrode type><levels><drive>``, one code for every field or ``<count>x`` groups
8. collecting system: ``C<drive><plate type><rapping position>``, same grouping as 7

Group counts are one digit, as in the template's own decoder (hidden sheet ``Database``). ``x``, ``X`` and ``*`` are
accepted as the count separator, ``_`` as the section separator and ``/`` or whitespace between groups. Unlike the
template's decoder, the duct-spacing letter ``X`` is not mistaken for a count separator.
"""

import re
from typing import Self

from pydantic import BaseModel, ConfigDict, model_validator

DUCT_SPACING_MM = {"H": 300, "M": 400, "S": 500, "X": 600}
HOPPER_TYPES = {
    "A1": "Trough hopper",
    "A2": "Pyramid hopper",
    "A3": "Chain scraper",
    "A6": "Transversal trough hopper",
    "A7": "Transversal chain scraper",
}
ELECTRODE_TYPES = {1: "Spiral with hook", 5: "Multipeak electrodes"}
DISCHARGE_DRIVES = {1: "Rapper side drive", 2: "Rapper top drive"}
COLLECTING_DRIVES = {1: "One-sided rapping drive", 2: "Two-sided rapping drive"}
COLLECTING_PLATES = {
    3: "GS-500, firm connection",
    6: "GS-750, firm connection",
    7: "GS-600, firm connection",
    8: "GS-800, firm connection",
}
RAPPING_POSITIONS = {
    1: "Single bottom rapping",
    2: "Double bottom rapping",
    3: "Top rapping, centred on top of field (FTA)",
}

_SECTIONS = ("ESP type", "field groups", "field widths", "field height", "hopper type", "U-code", "E-code", "C-code")
_COUNT = r"(?:(?P<count>\d)[*X])"
_LENGTH_GROUP = re.compile(_COUNT + r"?(?P<length>\d+)(?P<spacing>[HMSX])")
_WIDTH_GROUP = re.compile(_COUNT + r"?(?P<width>\d+?)(?=\d[*X]|$)")
_SYSTEM_GROUP = re.compile(_COUNT + r"?(?P<code>[EC]\d{3})")
_ESP_TYPE = re.compile(r"(?:(?P<chambers>\d+)[*X])?(?P<type>[A-Z]+)")


class EspCodeError(ValueError):
    """The ESP code cannot be parsed. The message lists every problem found."""


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class DischargeSystem(_Model):
    code: str
    electrode_type: int
    electrode_type_name: str | None  # None: not in the template v2.0 table
    electrode_levels: int
    drive: int
    drive_name: str | None


class CollectingSystem(_Model):
    code: str
    drive: int
    drive_name: str | None
    plate_type: int
    plate_type_name: str | None
    rapping_position: int
    rapping_position_name: str | None


class Field(_Model):
    number: int  # 1 = inlet field
    length_mm: int
    duct_spacing_code: str
    duct_spacing_mm: int
    width_mm: int
    discharge: DischargeSystem
    collecting: CollectingSystem


class EspCode(_Model):
    code: str  # as written in the TSD
    chambers: int | None  # None: not written in the code
    esp_type: str
    field_height_mm: int
    hopper_type: str
    hopper_type_name: str | None
    u_code: str
    fields: list[Field]

    @model_validator(mode="after")
    def _numbered(self) -> Self:
        if [f.number for f in self.fields] != list(range(1, len(self.fields) + 1)):
            raise ValueError("fields must be numbered 1, 2, ... from the inlet")
        return self

    def unknown_codes(self) -> list[str]:
        """Code values that are well-formed but not in the template v2.0 tables."""
        unknown = [] if self.hopper_type_name else [f"hopper type {self.hopper_type}"]
        for f in self.fields:
            d, c = f.discharge, f.collecting
            for name, label, value, code in (
                (d.electrode_type_name, "electrode type", d.electrode_type, d.code),
                (d.drive_name, "discharge drive", d.drive, d.code),
                (c.drive_name, "collecting drive", c.drive, c.code),
                (c.plate_type_name, "collecting plate type", c.plate_type, c.code),
                (c.rapping_position_name, "rapping position", c.rapping_position, c.code),
            ):
                if name is None:
                    unknown.append(f"field {f.number}: {label} {value} in {code}")
        return unknown


def _groups(section: str, pattern: re.Pattern[str], what: str, errors: list[str]) -> list[re.Match[str]]:
    """Split a section into groups. Whitespace and ``/`` separate groups; groups may also be written together."""
    groups: list[re.Match[str]] = []
    for token in re.split(r"[\s/]+", section):
        pos = 0
        while pos < len(token):
            m = pattern.match(token, pos)
            if m is None:
                errors.append(f"{what}: cannot read {token[pos:]!r} in {section!r}")
                break
            if m["count"] == "0":
                errors.append(f"{what}: group {m.group(0)!r} has a count of 0")
            groups.append(m)
            pos = m.end()
    if not groups and not any(e.startswith(what) for e in errors):
        errors.append(f"{what}: empty")
    return groups


def _expand(groups: list[re.Match[str]], key: str) -> list[str]:
    """One value per field; a group without a count stands for one field."""
    return [m[key] for m in groups for _ in range(int(m["count"] or 1))]


def _per_field(groups: list[re.Match[str]], key: str, total: int, what: str, errors: list[str]) -> list[str]:
    """Expand groups to one value per field. A single group without a count applies to every field."""
    if len(groups) == 1 and not groups[0]["count"]:
        return [groups[0][key]] * total
    values = _expand(groups, key)
    if groups and len(values) != total:
        errors.append(f"{what}: the groups give {len(values)} fields, the field groups give {total}")
    return values


def _discharge(code: str) -> DischargeSystem:
    electrode_type, levels, drive = (int(c) for c in code[1:])
    return DischargeSystem(
        code=code,
        electrode_type=electrode_type,
        electrode_type_name=ELECTRODE_TYPES.get(electrode_type),
        electrode_levels=levels,
        drive=drive,
        drive_name=DISCHARGE_DRIVES.get(drive),
    )


def _collecting(code: str) -> CollectingSystem:
    drive, plate, rapping = (int(c) for c in code[1:])
    return CollectingSystem(
        code=code,
        drive=drive,
        drive_name=COLLECTING_DRIVES.get(drive),
        plate_type=plate,
        plate_type_name=COLLECTING_PLATES.get(plate),
        rapping_position=rapping,
        rapping_position_name=RAPPING_POSITIONS.get(rapping),
    )


def parse_esp_code(code: str) -> EspCode:
    """Parse an ESP code as written in the TSD. Raises EspCodeError listing every problem."""
    sections = [s.strip() for s in code.upper().replace("_", "-").split("-")]
    if len(sections) != len(_SECTIONS):
        raise EspCodeError(
            f"expected {len(_SECTIONS)} sections separated by '-' ({', '.join(_SECTIONS)}), found {len(sections)}"
        )
    esp_type_s, lengths_s, widths_s, height_s, hopper_s, u_s, e_s, c_s = sections
    errors: list[str] = []

    esp_type = _ESP_TYPE.fullmatch(re.sub(r"\s+", "", esp_type_s))
    if esp_type is None:
        errors.append(f"ESP type: cannot read {esp_type_s!r}")

    length_groups = _groups(lengths_s, _LENGTH_GROUP, "field groups", errors)
    lengths = list(zip(_expand(length_groups, "length"), _expand(length_groups, "spacing"), strict=True))
    total = len(lengths)
    widths = _per_field(_groups(widths_s, _WIDTH_GROUP, "field widths", errors), "width", total, "field widths", errors)
    e_codes = _per_field(_groups(e_s, _SYSTEM_GROUP, "E-code", errors), "code", total, "E-code", errors)
    c_codes = _per_field(_groups(c_s, _SYSTEM_GROUP, "C-code", errors), "code", total, "C-code", errors)
    if any(not c.startswith("E") for c in e_codes):
        errors.append(f"E-code: {e_s!r} must contain E codes")
    if any(not c.startswith("C") for c in c_codes):
        errors.append(f"C-code: {c_s!r} must contain C codes")
    if not re.fullmatch(r"\d+", height_s):
        errors.append(f"field height: {height_s!r} is not a whole number of dm")
    if not re.fullmatch(r"A\d+", hopper_s):
        errors.append(f"hopper type: {hopper_s!r} is not A<number>")
    if not re.fullmatch(r"U\d+", u_s):
        errors.append(f"U-code: {u_s!r} is not U<number>")
    if errors or esp_type is None:
        raise EspCodeError("; ".join(errors))

    return EspCode(
        code=code.strip(),
        chambers=int(esp_type["chambers"]) if esp_type["chambers"] else None,
        esp_type=esp_type["type"],
        field_height_mm=int(height_s) * 100,
        hopper_type=hopper_s,
        hopper_type_name=HOPPER_TYPES.get(hopper_s),
        u_code=u_s,
        fields=[
            Field(
                number=i + 1,
                length_mm=int(length) * 100,
                duct_spacing_code=spacing,
                duct_spacing_mm=DUCT_SPACING_MM[spacing],
                width_mm=int(widths[i]) * 100,
                discharge=_discharge(e_codes[i]),
                collecting=_collecting(c_codes[i]),
            )
            for i, (length, spacing) in enumerate(lengths)
        ],
    )
