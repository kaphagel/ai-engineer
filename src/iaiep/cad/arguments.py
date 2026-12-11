"""The arguments each capability takes (authoring standard, ADR-0035).

A capability reads its element's ``args``; a key it does not know used to be ignored without a word (a design value
put in the wrong place simply had no effect). Every capability's arguments are declared here; ``check`` refuses an
unknown argument before the capability runs, naming the nearest known one. Arguments that are tables, lists of
tables or tables keyed by data (a hopper's ``trusses``, a bracket's ``plates`` per wall kind) declare their keys
too, at any depth. The JSON Schemas for editors (``iaiep.schemas``) are generated from the
same declaration, so the editor and the build agree.
"""

import difflib
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Table:
    """A table (TOML inline table) with these keys; a key's value may be described further."""

    keys: Mapping[str, "Spec | None"]


@dataclass(frozen=True)
class ListOf:
    """A list whose items are described by ``item`` (items of another type, numbers for example, are not checked)."""

    item: "Spec"


@dataclass(frozen=True)
class PerKey:
    """A table keyed by data (a wall kind, a role), each value described by ``value``."""

    value: "Spec"


Spec = Table | ListOf | PerKey


def table(*keys: str, **nested: Spec) -> Table:
    return Table({**dict.fromkeys(keys), **nested})


POSITIONS = ListOf(table("count", "from", "pitch", "start", "to"))  # a list of numbers and position grids

# Per capability: argument -> its structure, or None (any value; checked by the capability).
ARGUMENTS: dict[str, dict[str, Spec | None]] = {
    "bent_plate": {
        **dict.fromkeys(
            ["bends_deg", "density_kg_m3", "description", "inner_radius_mm", "k_factor", "legs_measured", "legs_mm",
             "length_mm", "material", "name", "origin", "role", "thickness_mm", "x_axis", "y_axis", "zone"]
        ),
        "anchor": table("leg", "at"),
        "holes": ListOf(
            table("leg", "diameter_mm", "size_mm", "corner_radius_mm", across_mm=POSITIONS, u_mm=POSITIONS)
        ),
    },
    "column_stubs": dict.fromkeys(
        ["base_description", "base_name", "base_plate_mm", "base_role", "cap_description", "cap_name",
         "cap_offset_mm", "cap_plate_mm", "cap_role", "density_kg_m3", "description", "grid_x", "grid_y", "host",
         "length_mm", "mark_prefix", "material", "name", "profile", "role", "top_level_mm", "zone_label"]
    ),
    "corner_members": dict.fromkeys(
        ["corners", "description", "end_clearance_mm", "host", "mark_prefix", "name", "role", "section", "zone_label"]
    ),
    "edge_members": dict.fromkeys(
        ["at", "description", "extensions", "host", "mark_prefix", "name", "orientation", "profiles", "role",
         "splits", "underside_level_mm", "zone_label"]
    ),
    "face_pattern": {
        **dict.fromkeys(
            ["description", "extend_over", "host", "interrupt_margin_mm", "mark_prefix", "min_length_mm", "name",
             "role", "zone_label"]
        ),
        "layouts": ListOf(
            table(
                "kind", "tier", "position", "plates", "offsets", "bays", "profiles", "stops_mm",
                "bottom_clearance_mm", "top_extension_mm", "clip_to_plate",
                spacing=table("max_mm", "fixed", "profile", "fixed_profile"),
                stop_below=table("element", "clearance_mm"),
            )
        ),
    },
    "flat_plate": dict.fromkeys(
        ["density_kg_m3", "description", "material", "name", "origin", "outline_mm", "role", "thickness_mm",
         "x_axis", "y_axis", "zone"]
    ),
    "joint_strips": dict.fromkeys(
        ["density_kg_m3", "description", "host", "lap_mm", "material", "name", "role", "thickness_mm"]
    ),
    "level_members": dict.fromkeys(
        ["bend_profiles", "description", "end_clearance_mm", "host", "interrupt_margin_mm", "levels", "mark_prefix",
         "min_length_mm", "name", "profiles", "role", "zone_label"]
    ),
    "member": {
        **dict.fromkeys(
            ["description", "length_mm", "mark_prefix", "name", "orientation", "origin", "role", "section", "x_axis",
             "y_axis", "zone"]
        ),
        "notches": ListOf(table("outline_mm", "width_mm", u_mm=POSITIONS)),
    },
    "openings": dict.fromkeys(
        ["axis", "centre_mm", "diameter_mm", "length_axis", "segments", "size_mm", "targets", "through_mm"]
    ),
    "round_to_rectangle": {
        **dict.fromkeys(
            ["base_centre_mm", "base_length_mm", "base_width_mm", "density_kg_m3", "description", "material", "name",
             "role", "seams", "seat", "segments_per_corner", "thickness_mm", "top_centre_mm", "top_diameter_mm"]
        ),
        "flange": table(
            "outer_diameter_mm", "thickness_mm", "name", "description", "material", "arc_segments",
            holes=table("count", "diameter_mm", "pitch_diameter_mm", "start_deg", "segments"),
        ),
        "corner_members": table("section", "name", "description", "mark_prefix", "role", "end_clearance_mm"),
    },
    "shell_from_sections": {
        **dict.fromkeys(
            ["density_kg_m3", "description", "description_mixed", "divisions", "joint_gap_mm", "levels", "material",
             "mitre_with", "name_format", "role", "split_suffixes", "thickness_mm", "top_gap_mm"]
        ),
        "sections": table("polygons", rectangles=table("lengths", "widths", "centres_x", "centres_y")),
        "keep_out": table("id", "inset_mm"),
        "walls": ListOf(table("edge", "name", "kind", "when")),
    },
    "spans": {
        **dict.fromkeys(
            ["at", "density_kg_m3", "description", "direction", "end_labels", "end_plate_description",
             "end_plate_role", "host", "mark_prefix", "material", "plate_description", "plate_role", "role",
             "strut_name", "truss_name", "zone"]
        ),
        "struts": ListOf(
            table("profile", "division", "level_offset_mm", "overhang_mm", "plate_projection_mm", "end_plate_mm")
        ),
        "trusses": ListOf(
            table("profile", "upper_below_top_mm", "depth_mm", "end_clearance_mm", "web_thickness_mm",
                  "web_end_inset_mm", "end_plate_thickness_mm", "end_plate_below_mm", "end_plate_width_mm",
                  "end_plate_height_mm", "end_plate_above_top_mm")
        ),
    },
    "wall_brackets": {
        **dict.fromkeys(
            ["columns", "density_kg_m3", "depth_mm", "description", "first_end", "half_width", "host",
             "keep_on_host", "material", "name", "role", "z_top_mm", "zone_roles"]
        ),
        "layout": PerKey(table("a", "n", "z", "size", "plane", "outline", "range")),
        "plates": PerKey(ListOf(table("role", "thickness_mm", "size_mm", "level_mm", "quantity", "dims_mm"))),
    },
}  # fmt: skip


def check(element: str, capability: str, args: Mapping[str, Any]) -> None:
    """Refuse an argument the capability does not take, at any depth (before it runs, so nothing is silently
    ignored)."""
    known = ARGUMENTS.get(capability)
    if known is None:
        return  # an unknown capability is refused by the builder
    errors = _check(args, Table(known), f"capability {capability}")
    if errors:
        raise ValueError(f"element {element}: " + "; ".join(errors))


def _check(value: Any, spec: Spec | None, where: str) -> list[str]:
    if spec is None:
        return []
    if isinstance(spec, Table):
        if not isinstance(value, Mapping):
            return []
        errors = [_unknown(k, spec.keys, where) for k in value if k not in spec.keys]
        return errors + [e for k, s in spec.keys.items() if k in value for e in _check(value[k], s, f"{where}.{k}")]
    if isinstance(spec, ListOf):
        if not isinstance(value, list):
            return []
        return [e for i, item in enumerate(value) for e in _check(item, spec.item, f"{where}[{i}]")]
    if not isinstance(value, Mapping):
        return []
    return [e for k, v in value.items() for e in _check(v, spec.value, f"{where}.{k}")]


def _unknown(key: str, known: Mapping[str, Any], where: str) -> str:
    near = difflib.get_close_matches(key, list(known), n=1)
    hint = f" (did you mean {near[0]!r}?)" if near else ""
    return f"{where} takes no argument {key!r}{hint}"
