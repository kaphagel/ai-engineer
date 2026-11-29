"""Spike P0-4: the hopper's EKM record as a dependency graph (platform side).

    uv run python spikes/ekm-store/graph_export.py CASE.json EXTRACTION_RESULT.json OUT_DIR [--copies N]

Nodes: record, elements, components, parts (with UUIDs), parameters (with status), rules, library items, drawing
dimensions, requirements (extracted fields) and source documents. Edges point from a node to what it depends on:
  derived_from (parameter -> input parameter), derived_by (parameter -> rule), uses (element/dimension/parameter ->
  parameter), hosted_by (element -> element it refers to by name), part_of (part -> owner), owned_by (element/component -> record), placed_on (component -> element),
  instance_of (component -> library item), specified_by (parameter -> requirement), cites (requirement -> document).
With --copies N the graph is repeated N times with fresh IDs (a scale test). Writes nodes.json and edges.json.
Throw-away code (ADR-0008, P0-4).
"""

import argparse
import json
import re
import uuid
from pathlib import Path
from typing import Any

from iaiep.cad.build import build
from iaiep.ekm.library import find_items
from iaiep.ekm.model import EXPRESSION_PREFIX
from iaiep.rules.expressions import parse
from iaiep_esp.hopper.ekm import LIBRARY, derived_ekm
from iaiep_esp.hopper.inputs import HopperCase

EXTRACTION = re.compile(r"extraction: ([a-z_.]+) ")


def names_in(value: Any) -> set[str]:
    if isinstance(value, str) and value.startswith(EXPRESSION_PREFIX):
        try:
            return set(parse(value[len(EXPRESSION_PREFIX) :]).names)
        except ValueError:
            return set()
    if isinstance(value, dict):
        return set().union(*(names_in(v) for v in value.values())) if value else set()
    if isinstance(value, list):
        return set().union(*(names_in(v) for v in value)) if value else set()
    return set()


def element_names(value: Any, known: set[str]) -> set[str]:
    if isinstance(value, str):
        return {value} & known
    if isinstance(value, dict):
        return set().union(*(element_names(v, known) for v in value.values())) if value else set()
    if isinstance(value, list):
        return set().union(*(element_names(v, known) for v in value)) if value else set()
    return set()


def graph(case_path: Path, result_path: Path) -> tuple[list[dict[str, Any]], list[tuple[str, str, str]]]:
    ekm, _ = derived_ekm(HopperCase.load(case_path))
    built = build(ekm, find_items(LIBRARY))
    result = json.loads(result_path.read_text(encoding="utf-8"))
    rec = str(ekm.uuid)
    nodes: dict[str, dict[str, Any]] = {}
    edges: list[tuple[str, str, str]] = []

    def node(nid: str, kind: str, name: str, **props: Any) -> str:
        nodes.setdefault(nid, {"id": nid, "kind": kind, "name": name, **props})
        return nid

    def param(name: str) -> str:
        return f"{rec}/param/{name}"

    node(rec, "record", ekm.id)
    for name, p in ekm.parameters.items():
        pid = node(param(name), "parameter", name, status=p.status.value)
        for i in p.inputs:
            edges.append((pid, param(i), "derived_from"))
        if p.rule:
            edges.append((pid, node(f"rule/{p.rule}", "rule", p.rule), "derived_by"))
        edges += [(pid, param(n), "uses") for n in names_in(p.value) if n in ekm.parameters]
        if p.source and (m := EXTRACTION.search(p.source)):
            edges.append((pid, f"req/{m[1]}", "specified_by"))
    element_ids = {e.id: str(ekm.uuid_of(e)) for e in ekm.elements}
    for e in ekm.elements:
        eid = node(str(ekm.uuid_of(e)), "element", e.id)
        edges.append((eid, rec, "owned_by"))
        edges += [(eid, param(n), "uses") for n in names_in(e.args) if n in ekm.parameters]
        # Elements refer to other elements by name in their arguments (host, extend_over, stop_below, ...): an
        # implicit dependency the record does not declare as a relationship.
        edges += [(eid, element_ids[n], "hosted_by") for n in element_names(e.args, set(element_ids)) if n != e.id]
    for c in ekm.components:
        cid = node(str(ekm.uuid_of(c)), "component", c.id)
        edges.append((cid, rec, "owned_by"))
        host = next(e for e in ekm.elements if e.id == c.placement.element)
        edges.append((cid, str(ekm.uuid_of(host)), "placed_on"))
        edges.append((cid, node(f"lib/{c.item}@{c.revision}", "library_item", c.item), "instance_of"))
        edges += [(cid, param(n), "uses") for n in names_in(c.placement.model_dump()) if n in ekm.parameters]
    owners = {o.id: str(ekm.uuid_of(o)) for o in [*ekm.elements, *ekm.components]}
    parts = {p.name: p for p in built.parts}
    for owner, names in built.element_parts.items():
        for n in names:
            edges.append((node(str(parts[n].uuid), "part", n), owners[owner], "part_of"))
    for k, d in enumerate(ekm.drawing_layout.dimensions if ekm.drawing_layout else []):
        did = node(f"{rec}/dim/{k}", "dimension", d.name)
        used = names_in("=" + d.a) | names_in("=" + d.b) | names_in("=" + d.expected)
        used |= names_in("=" + d.each) if d.each else set()
        edges += [(did, param(n), "uses") for n in used if n in ekm.parameters]
    for item in result["items"]:
        rid = node(f"req/{item['field']}", "requirement", item["field"], status=item["status"])
        for s in item.get("sources", []):
            doc = node(f"doc/{s['artifact_id']}@{s['revision']}", "document", s["artifact_id"])
            edges.append((rid, doc, "cites"))
    edges = [e for e in dict.fromkeys(edges) if e[1] in nodes]
    return list(nodes.values()), edges


def copies(nodes: list[dict[str, Any]], edges: list[tuple[str, str, str]], n: int) -> tuple[list[Any], list[Any]]:
    """The graph n times; shared nodes (rules, library items, documents, requirements) stay shared."""
    shared = {x["id"] for x in nodes if x["kind"] in ("rule", "library_item", "document", "requirement")}
    out_n: list[Any] = []
    out_e: list[Any] = []
    for k in range(n):

        def nid(i: str, k: int = k) -> str:
            return i if i in shared or k == 0 else str(uuid.uuid5(uuid.NAMESPACE_OID, f"{k}/{i}"))

        out_n += [{**x, "id": nid(x["id"])} for x in nodes if k == 0 or x["id"] not in shared]
        out_e += [(nid(a), nid(b), kind) for a, b, kind in edges]
    return out_n, out_e


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("case", type=Path)
    ap.add_argument("result", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--copies", type=int, default=1)
    args = ap.parse_args()
    nodes, edges = graph(args.case, args.result)
    nodes, edges = copies(nodes, edges, args.copies)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "nodes.json").write_text(json.dumps(nodes), encoding="utf-8")
    (args.out / "edges.json").write_text(json.dumps(edges), encoding="utf-8")
    kinds: dict[str, int] = {}
    for x in nodes:
        kinds[x["kind"]] = kinds.get(x["kind"], 0) + 1
    print(len(nodes), "nodes", len(edges), "edges", kinds)


if __name__ == "__main__":
    main()
