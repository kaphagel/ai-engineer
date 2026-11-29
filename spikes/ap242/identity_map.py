"""Spike P0-3: identity map of the synthetic hopper for the AP242 experiments (platform side).

    uv run python spikes/ap242/identity_map.py OUT.json

Writes the record (UUID, designation), its owners (elements and placed components with UUID and full product
designation) and every plan part with its owner, UUID and designation. Throw-away code (ADR-0008, P0-3).
"""

import json
import sys
from pathlib import Path

from iaiep.cad.build import build
from iaiep.designation import Aspect
from iaiep.ekm.library import find_items
from iaiep_esp.hopper.ekm import LIBRARY, derived_ekm
from iaiep_esp.hopper.inputs import HopperCase

CASE = Path(__file__).parents[2] / "domains" / "esp" / "examples" / "hopper_synthetic.toml"


def main() -> None:
    ekm, _ = derived_ekm(HopperCase.load(CASE))
    built = build(ekm, find_items(LIBRARY))
    owners = {o.id: o for o in [*ekm.elements, *ekm.components]}
    parts = {p.name: p for p in built.parts}
    out = {
        "record": {
            "id": ekm.id,
            "uuid": str(ekm.uuid),
            "designation": ekm.designations.get(Aspect.PRODUCT),
        },
        "owners": [
            {
                "id": oid,
                "uuid": str(ekm.uuid_of(owners[oid])),
                "designation": ekm.designation_of(owners[oid], Aspect.PRODUCT),
                "parts": [{"name": n, "uuid": str(parts[n].uuid)} for n in names],
            }
            for oid, names in built.element_parts.items()
            if names
        ],
    }
    Path(sys.argv[1]).write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(sum(len(o["parts"]) for o in out["owners"]), "parts in", len(out["owners"]), "owners")


if __name__ == "__main__":
    main()
