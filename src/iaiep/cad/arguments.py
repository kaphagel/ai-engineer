"""The arguments each capability takes (authoring standard, ADR-0035).

A capability reads its element's ``args``; a key it does not know used to be ignored without a word (a design value
put in the wrong place simply had no effect). Every capability's arguments are declared here; ``check`` refuses an
unknown argument before the capability runs, naming the nearest known one. Arguments that are lists of tables (a
hopper's ``trusses``) declare their keys too. The JSON Schemas for editors (``iaiep.schemas``) are generated from the
same declaration, so the editor and the build agree.
"""

import difflib
from collections.abc import Mapping
from typing import Any

# Per capability: argument -> the keys of each table in it (a list of tables), or None (any value).
ARGUMENTS: dict[str, dict[str, frozenset[str] | None]] = {
    "bent_plate": dict.fromkeys(
        ["anchor", "bends_deg", "density_kg_m3", "description", "holes", "inner_radius_mm", "k_factor",
         "legs_measured", "legs_mm", "length_mm", "material", "name", "origin", "role", "thickness_mm", "x_axis",
         "y_axis", "zone"]
    ),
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
         "splits", "zone_label"]
    ),
    "face_pattern": dict.fromkeys(
        ["description", "extend_over", "host", "interrupt_margin_mm", "layouts", "mark_prefix", "min_length_mm",
         "name", "role", "zone_label"]
    ),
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
    "member": dict.fromkeys(
        ["description", "length_mm", "mark_prefix", "name", "notches", "orientation", "origin", "role", "section",
         "x_axis", "y_axis", "zone"]
    ),
    "openings": dict.fromkeys(
        ["axis", "centre_mm", "diameter_mm", "length_axis", "segments", "size_mm", "targets", "through_mm"]
    ),
    "round_to_rectangle": dict.fromkeys(
        ["base_centre_mm", "base_length_mm", "base_width_mm", "corner_members", "density_kg_m3", "description",
         "flange", "material", "name", "role", "seams", "seat", "segments_per_corner", "thickness_mm",
         "top_centre_mm", "top_diameter_mm"]
    ),
    "shell_from_sections": dict.fromkeys(
        ["density_kg_m3", "description", "description_mixed", "divisions", "joint_gap_mm", "keep_out", "levels",
         "material", "mitre_with", "name_format", "role", "sections", "split_suffixes", "thickness_mm", "top_gap_mm",
         "walls"]
    ),
    "spans": {
        **dict.fromkeys(
            ["at", "density_kg_m3", "description", "direction", "end_labels", "end_plate_description",
             "end_plate_role", "host", "mark_prefix", "material", "plate_description", "plate_role", "role",
             "strut_name", "truss_name", "zone"]
        ),
        "struts": frozenset(
            ["profile", "division", "level_offset_mm", "overhang_mm", "plate_projection_mm", "end_plate_mm"]
        ),
        "trusses": frozenset(
            ["profile", "upper_below_top_mm", "depth_mm", "end_clearance_mm", "web_thickness_mm", "web_end_inset_mm",
             "end_plate_thickness_mm", "end_plate_below_mm"]
        ),
    },
    "wall_brackets": dict.fromkeys(
        ["columns", "density_kg_m3", "depth_mm", "description", "first_end", "half_width", "host", "keep_on_host",
         "layout", "material", "name", "plates", "role", "z_top_mm", "zone_roles"]
    ),
}  # fmt: skip


def check(element: str, capability: str, args: Mapping[str, Any]) -> None:
    """Refuse an argument the capability does not take (before it runs, so nothing is silently ignored)."""
    known = ARGUMENTS.get(capability)
    if known is None:
        return  # an unknown capability is refused by the builder
    errors = [_unknown(key, known, f"capability {capability}") for key in args if key not in known]
    for key, keys in known.items():
        value = args.get(key)
        if keys is None or not isinstance(value, list):
            continue
        for i, item in enumerate(value):
            if isinstance(item, Mapping):
                errors += [_unknown(k, keys, f"{key}[{i}]") for k in item if k not in keys]
    if errors:
        raise ValueError(f"element {element}: " + "; ".join(errors))


def _unknown(key: str, known: Mapping[str, Any] | frozenset[str], where: str) -> str:
    near = difflib.get_close_matches(key, list(known), n=1)
    hint = f" (did you mean {near[0]!r}?)" if near else ""
    return f"{where} takes no argument {key!r}{hint}"
