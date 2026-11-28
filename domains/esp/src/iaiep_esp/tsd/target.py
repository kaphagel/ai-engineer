"""Extraction target: the hopper-relevant TSD fields (Appendix B.2 F-3; doc/tsd-hopper-mapping.md).

The requirement-analysis skill fills these fields from customer documents; the project manager's TSD for the same
project is the ground truth (``expectations_from_tsd``). Only fields a customer document can state are listed:
the ESP code and other company design results are not extraction targets.

The criticality is a **draft** by the developer. The engineering owner classifies criticality (F-3) and must
confirm or change it before results count as F-3 evidence.
"""

from collections.abc import Callable

from iaiep.extraction.evaluation import Expectation
from iaiep.extraction.requirement_analysis import Criticality, Quantity, Target, TargetField
from iaiep_esp.tsd.importer import DESIGN_BASIS_SCHEMA_VERSION, Sourced, TsdDesignBasis

TARGET_SCHEMA_ID = "esp.tsd-design-basis"

type _Getter = Callable[[TsdDesignBasis], Sourced[float] | Sourced[int] | Sourced[bool] | Sourced[str] | None]


def _accessory(name: str) -> _Getter:
    return lambda b: next((a.included for a in b.hopper_accessories if a.name == name), None)


# field, quantity, unit, criticality (draft), description, TSD value
_FIELDS: list[tuple[str, Quantity, str, Criticality, str, _Getter]] = [
    (
        "project.chambers",
        "count",
        "",
        "critical",
        "Number of ESP chambers (parallel gas paths)",
        lambda b: b.project.chambers,
    ),
    (
        "process.gas_temperature_c",
        "temperature",
        "°C",
        "non_critical",
        "Flue gas temperature at the ESP inlet, main design case",
        lambda b: b.process.gas_temperature_c,
    ),
    (
        "process.collected_dust_t_h",
        "mass_flow",
        "t/h",
        "critical",
        "Dust collected by the ESP per hour, main design case",
        lambda b: b.process.collected_dust_t_h,
    ),
    (
        "mechanical.ambient_temperature_min_c",
        "temperature",
        "°C",
        "non_critical",
        "Minimum ambient temperature",
        lambda b: b.mechanical.ambient_temperature_min_c,
    ),
    (
        "mechanical.ambient_temperature_max_c",
        "temperature",
        "°C",
        "non_critical",
        "Maximum ambient temperature",
        lambda b: b.mechanical.ambient_temperature_max_c,
    ),
    (
        "mechanical.altitude_m",
        "length",
        "m",
        "non_critical",
        "Site altitude above sea level",
        lambda b: b.mechanical.altitude_m,
    ),
    (
        "mechanical.sticky_dust",
        "boolean",
        "",
        "critical",
        "Whether the dust is sticky",
        lambda b: b.mechanical.sticky_dust,
    ),
    (
        "mechanical.abrasive_dust",
        "boolean",
        "",
        "non_critical",
        "Whether the dust is abrasive",
        lambda b: b.mechanical.abrasive_dust,
    ),
    (
        "mechanical.live_load_roof_kn_m2",
        "pressure",
        "kN/m2",
        "non_critical",
        "Live load on the ESP roof",
        lambda b: b.mechanical.live_load_roof_kn_m2,
    ),
    (
        "mechanical.live_load_access_kn_m2",
        "pressure",
        "kN/m2",
        "non_critical",
        "Live load on platforms and access ways",
        lambda b: b.mechanical.live_load_access_kn_m2,
    ),
    (
        "mechanical.snow_load_kn_m2",
        "pressure",
        "kN/m2",
        "non_critical",
        "Snow load",
        lambda b: b.mechanical.snow_load_kn_m2,
    ),
    (
        "mechanical.wind_load_kn_m2",
        "pressure",
        "kN/m2",
        "non_critical",
        "Wind load (pressure)",
        lambda b: b.mechanical.wind_load_kn_m2,
    ),
    (
        "mechanical.design_temperature_operating_c",
        "temperature",
        "°C",
        "critical",
        "Operating (normal) design temperature of the casing and hopper",
        lambda b: b.mechanical.design_temperature_operating_c,
    ),
    (
        "mechanical.design_temperature_maximum_c",
        "temperature",
        "°C",
        "critical",
        "Maximum design temperature of the casing and hopper",
        lambda b: b.mechanical.design_temperature_maximum_c,
    ),
    (
        "mechanical.design_pressure_operating_kpa",
        "pressure",
        "kPa",
        "critical",
        "Operating design pressure of the casing (gauge; negative for suction)",
        lambda b: None,
    ),
    (
        "mechanical.design_pressure_maximum_kpa",
        "pressure",
        "kPa",
        "critical",
        "Maximum design pressure of the casing (gauge; negative for suction)",
        lambda b: None,
    ),
    (
        "mechanical.dust_density_hopper_t_m3",
        "density",
        "t/m3",
        "critical",
        "Bulk density of the dust in the hopper, for hopper loads and volume",
        lambda b: b.mechanical.dust_density_hopper_t_m3,
    ),
    (
        "mechanical.dust_density_transport_t_m3",
        "density",
        "t/m3",
        "non_critical",
        "Bulk density of the dust for dust transport",
        lambda b: b.mechanical.dust_density_transport_t_m3,
    ),
    (
        "casing.hopper_plate_thickness_mm",
        "length",
        "mm",
        "critical",
        "Hopper plate thickness",
        lambda b: b.casing.hopper_plate_thickness_mm,
    ),
    (
        "casing.profile_standard",
        "text",
        "",
        "non_critical",
        "Standard or national series of the rolled steel profiles",
        lambda b: b.casing.profile_standard.specification,
    ),
    (
        "casing.hopper_heating.included",
        "boolean",
        "",
        "non_critical",
        "Whether hopper heating is required",
        lambda b: b.casing.hopper_heating.included,
    ),
    (
        "casing.inspection_door.included",
        "boolean",
        "",
        "non_critical",
        "Whether the hopper has inspection doors",
        lambda b: b.casing.inspection_door.included,
    ),
    (
        "hopper_accessories.level_indicator.included",
        "boolean",
        "",
        "non_critical",
        "Whether hopper level indicators are required",
        _accessory("Hopper Level indicator"),
    ),
]

TARGET = Target(
    schema_id=TARGET_SCHEMA_ID,
    schema_version=DESIGN_BASIS_SCHEMA_VERSION,
    fields=[TargetField(field=f, quantity=q, unit=u, criticality=c, description=d) for f, q, u, c, d, _ in _FIELDS],
)


def expectations_from_tsd(basis: TsdDesignBasis) -> dict[str, Expectation]:
    """The TSD values as ground truth. A TSD value that is empty, free text or not read is ``unknown``: an empty
    cell does not prove that the customer documents are silent. Design pressures are always ``unknown``: the TSD
    keeps them as free text with the unit in the row label."""
    expectations = {}
    for name, quantity, _, _, _, get in _FIELDS:
        sourced = get(basis)
        if sourced is None or sourced.value is None:
            expectations[name] = Expectation.unknown(sourced.source if sourced else "")
        elif quantity == "boolean":
            expectations[name] = Expectation.found("yes" if sourced.value else "no", sourced.source)
        else:
            value = sourced.value
            assert not isinstance(value, bool)
            expectations[name] = Expectation.found(value, sourced.source)
    return expectations
