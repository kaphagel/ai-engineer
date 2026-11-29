# TSD → hopper input mapping (TSD template v2.0)

- **Status:** Draft, for review by the engineering owner (Appendix C.6, E-02)
- **Date:** 2026-11-23
- **Related:** `domains/esp/src/iaiep_esp/tsd/` (importer and ESP code parser), `domains/esp/src/iaiep_esp/hopper/inputs.py` (hopper case), ADR-0004, ADR-0005

The TSD is the company's input document for a whole ESP. The importer (`iaiep-tsd TSD.xlsx --out basis.json`) reads it into a design basis in which every value carries its cell reference, and checks the ESP code against the fields the template expanded from it. This table shows, for every input of the hopper case, whether the TSD gives it:

- **TSD:** read directly (the importer field is given).
- **Rule:** follows from TSD values by a company design rule that the engineering owner must state and approve (E-02).
- **Missing:** the TSD does not give it, and no TSD value leads to it.

No values are given here: the TSDs are confidential (D-15).

## Hopper geometry and material

| Hopper input | Source | TSD field (importer) | Notes |
|:---|:---|:---|:---|
| Number of hoppers per ESP | Rule | `esp.chambers`, `esp.fields`, `esp.hopper_type` | Q1 |
| `top_length_outside_mm`, `top_width_outside_mm` | Rule | `esp.fields[].length_mm`, `esp.fields[].width_mm`, `esp.hopper_type` | Transversal types (A6, A7) run across the gas flow. Casing and column allowances needed (Q2) |
| `slot_length_inside_mm`, `slot_width_inside_mm` | Rule | `dust_transport[]` (conveyor type), `esp.hopper_type` | Conveyor sizes are not in the TSD (Q4) |
| `height_mm`, `tier_heights_mm`, `end_wall_vertical_height_mm` | Missing | – | Q3 |
| `min_valley_angle_deg` (design basis) | Missing | `mechanical.sticky_dust` may affect it | Q3 |
| Storage capacity (not yet an input; checked against the calculated capacity) | Rule | `process.collected_dust_t_h`, `mechanical.dust_density_hopper_t_m3` | Required storage time (Q5) |
| `plate_thickness_mm` | TSD | `casing.hopper_plate_thickness_mm` | Read from the MD1 'Hopper' specification, for example "5 mm" |
| `panel_gap_mm`, `top_gap_mm` | Missing | – | Joint details, already open (status §4) |
| `material` (steel grade, standard, density) | Missing | `casing` row 'Any special material used' is not read yet | Q6 |
| Profiles (catalogue) | TSD + Rule | `casing.profile_standard.specification` | The TSD names the profile standard; the sizes follow from stiffening rules |

## Stiffening, supports and bracing

| Hopper input | Source | TSD field (importer) | Notes |
|:---|:---|:---|:---|
| `stiffening.rules`, `tier_beams`, `top_beams` | Rule | Loads below | Derived rules exist, not approved (status §4) |
| Loads for a future strength check | TSD (partly free text) | `mechanical.design_pressure_*` (text, unit from the row label), `design_temperature_*`, `dust_density_hopper_t_m3`, `live_load_*`, `snow_load_kn_m2`, `wind_load_kn_m2` | Pressure, seismic and wind cells mix units and cases: a person interprets them (Q7) |
| `supports` (column grid), `brackets`, `bracing` | Missing | Sheet 'Support' is not read yet | Follows from the ESP support structure (GA) |

## Accessories (hopper step 6)

| Accessory | Source | TSD field (importer) | Notes |
|:---|:---|:---|:---|
| Inspection doors | TSD + Rule | `casing.inspection_door` | Yes/no and type; number and position are a rule |
| Level indicators | TSD | `hopper_accessories['Hopper Level indicator']` | Yes/no, quantity, levels |
| Heating | TSD | `casing.hopper_heating`, `hopper_accessories['Heating Elements']` | Free-text specification |
| Hopper rapping, poke holes, slide gates, hammering edges, bypass chute, thermostat | TSD | `hopper_accessories[...]` | Yes/no, quantity, specification |

## Drawing metadata

| Hopper input | Source | Notes |
|:---|:---|:---|
| `drawing.*` (title, number, revision, author, owner) | Missing | The project number is in sheet 'Project Data' but not read: the sheet also holds personal data. Drawing numbering stays interim until the company standard is checked (v4 §9.1, Phase 4). |
| `general_tolerances`, `standard_notes` | Missing | Company drawing standard, not project data |

## Consistency checks made by the importer

- ESP code against the expanded fields on sheet 'ESP Code' (type, number of fields, duct spacing, field lengths and widths, field height, hopper type, U-code): **error** on a difference.
- Chambers in the ESP code against 'No. of Chambers': **error** on a difference; **warning** when the code does not state chambers.
- Hopper type against the MD1 rows 'Trough', 'Pyramid', 'Flat bottom': **warning** on a difference. The mapping A1/A6 → Trough, A2 → Pyramid, A3/A7 → Flat bottom is assumed (Q8).
- Code values not in the template's tables (hopper type, electrode type, drives, collecting plate type, rapping position): **warning**.

The template's own decoder has two faults the importer does not copy: it reads the duct-spacing letter X (600 mm) as a count separator, and it shows the fifth field's length and width in dm instead of mm.

## Questions for the engineering owner (E-02)

1. How many hoppers does an ESP have for each hopper type (per field, per chamber, or one across all chambers for A6 and A7)?
2. How do the hopper top dimensions follow from the field length, field width and chambers for each hopper type? Which casing, column and wall allowances apply?
3. How are the hopper height, the number and heights of tiers, the vertical part of the end wall and the minimum valley angle chosen? Does sticky dust change the valley angle?
4. What slot size does each conveyor type (scraper, drag chain, rotary feeder) need, and where do the conveyor sizes come from?
5. Is there a required storage time (hours of collected dust at the hopper dust density)?
6. Which steel grade and standard apply when 'Any special material used' is NO? Steel density 7850 kg/m³?
7. Which loads govern the hopper plate and stiffener design (dust load, design pressure case, seismic), and how are the free-text pressure cells to be read?
8. Is the assumed mapping of hopper types to the MD1 rows correct (A1, A6 trough; A2 pyramid; A3, A7 flat bottom)?
9. What does the ESP code's U-code mean? (Also asked by the product owner.)
