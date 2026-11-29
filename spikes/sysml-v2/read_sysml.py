"""Spike P0-1: read a SysML v2 model back from its Systems Modeling API JSON (as written by %export).

    uv run python spikes/sysml-v2/read_sysml.py EXPORT.json RESULT.json SIZING.toml

Collects the IAIEP metadata (identity of parts, sources of requirements) and the satisfy relationships, and
compares them with the requirement-analysis result and the hopper identity they were generated from.
Throw-away code (ADR-0008, P0-1).
"""

import json
import sys
import tomllib
from collections import defaultdict
from pathlib import Path
from typing import Any


def main() -> None:
    elements = [e["payload"] for e in json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))]
    result = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
    with Path(sys.argv[3]).open("rb") as fh:
        sizing = tomllib.load(fh)
    ix = {e["elementId"]: e for e in elements}
    value_of = {e["featureWithValue"]["@id"]: ix.get(e["value"]["@id"]) for e in elements if e["@type"] == "FeatureValue"}

    def ref(r: dict[str, str] | None) -> dict[str, Any]:
        return ix.get(r["@id"], {}) if r else {}

    metadata: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)  # element name -> definition -> values
    for m in (e for e in elements if e["@type"] == "MetadataUsage"):
        target = ref(m["annotatedElement"][0]).get("qualifiedName") or ref(m["annotatedElement"][0]).get("name")
        values = {}
        for f in m["ownedFeature"]:
            feature = ref(f)
            literal = value_of.get(feature.get("elementId"), {}) or {}
            values[feature.get("name")] = literal.get("value")
        metadata[target][ref(m["metadataDefinition"]).get("name")] = values

    satisfied = []
    for s in (e for e in elements if e["@type"] == "SatisfyRequirementUsage"):
        req = ref(s["satisfiedRequirement"]).get("name")
        by = ref(s["satisfyingFeature"])
        chain = [ref(c).get("name") for c in by.get("chainingFeature", [])] or [by.get("name")]
        satisfied.append((req, ".".join(n for n in chain if n)))

    sources = {v["IaiepSource"]["field"]: v["IaiepSource"] for v in metadata.values() if "IaiepSource" in v}
    mismatches = []
    for item in result["items"]:
        src = (item.get("sources") or [{}])[0]
        got = sources.get(item["field"])
        want = {"status": item["status"], "quote": src.get("quote", ""), "page": src.get("page") or 0}
        if got is None or any(got[k] != v for k, v in want.items()):
            mismatches.append(item["field"])
    identities = {k: v["IaiepIdentity"] for k, v in metadata.items() if "IaiepIdentity" in v}
    hopper = next((v for k, v in identities.items() if k.endswith("hopper1")), None)
    print(
        json.dumps(
            {
                "elements": len(elements),
                "requirements_with_source": len(sources),
                "source_mismatches": mismatches,
                "identities": identities,
                "hopper_uuid_matches": hopper is not None and hopper["uuid"] == sizing["uuid"],
                "satisfy": satisfied,
            },
            indent=1,
        )
    )


if __name__ == "__main__":
    main()
