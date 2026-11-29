"""Operation plan of the ESP hopper (ADR-0005, ADR-0007): the input set becomes an EKM (``ekm``), the rule packages
derive its values, and the general capabilities and the drawing layout of the trough pattern turn it into the parts,
regions and drawing definition of the plan. No hopper geometry is computed here.
"""

from collections.abc import Mapping

from iaiep.cad.build import build
from iaiep.cad.drawing_def import drawing_definition
from iaiep.cad.plan import Plan
from iaiep.ekm.library import LibraryItem, find_items
from iaiep_esp.hopper import GENERATOR_ID, GENERATOR_VERSION
from iaiep_esp.hopper.ekm import LIBRARY, derived_ekm
from iaiep_esp.hopper.inputs import HopperCase


def build_plan(case: HopperCase, library: Mapping[str, LibraryItem] | None = None) -> Plan:
    """The plan of a hopper input set: the input set becomes an EKM, the rules derive its values and the general
    capabilities and the drawing layout of the trough pattern turn it into parts, regions and the drawing."""
    ekm, _ = derived_ekm(case)
    built = build(ekm, library if library is not None else find_items(LIBRARY))
    generator = {"id": GENERATOR_ID, "version": GENERATOR_VERSION}
    return Plan(
        generator=generator,
        name="hopper",
        parts=built.parts,
        assemblies=built.assemblies,
        cuts=built.cuts,
        regions=built.regions,
        drawing=drawing_definition(ekm, built, generator),
        record={name: str(value) for name, value in case.parameters.values().items()},
    )
