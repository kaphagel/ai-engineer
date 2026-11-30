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
from iaiep.ekm.model import EkmRecord, derive
from iaiep_esp.content import esp_content

RECORD = Path(__file__).parents[2] / "domains" / "esp" / "examples" / "hopper_synthetic.toml"


def main() -> None:
    content = esp_content()
    ekm, _ = derive(EkmRecord.load(RECORD, content.patterns), content.packages)
    built = build(ekm, content.library)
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
