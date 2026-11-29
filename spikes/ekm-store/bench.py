"""Spike P0-4: load the EKM dependency graph into candidate stores and compare a change-impact query.

Runs in a Python container on the same Docker network as the stores (see run_bench.sh):

    python bench.py GRAPH_DIR [GRAPH_DIR ...]

Impact query: all nodes that depend, directly or transitively, on a changed node (edges point from a node to what it
depends on, so the query follows edges backwards). Start nodes: one extracted requirement and the rule with the most
dependents. Each store's answer is compared with a plain Python traversal. Prints a JSON report.
Stores: PostgreSQL 17 (tables + recursive CTE), Apache AGE on PostgreSQL 16 (Cypher), Apache Jena Fuseki (SPARQL).
Throw-away code (ADR-0008, P0-4).
"""

import json
import sys
import time
import urllib.parse
import urllib.request
from collections import defaultdict

import psycopg

PG = "host=p04-pg dbname=postgres user=postgres password=p04"
AGE = "host=p04-age dbname=postgres user=postgres password=p04"
FUSEKI = "http://p04-fuseki:3030/ekm"
NS = "urn:iaiep:"


def reference(edges, start):
    back = defaultdict(set)
    for a, b, _ in edges:
        back[b].add(a)
    seen, todo = set(), [start]
    while todo:
        for n in back[todo.pop()] - seen:
            seen.add(n)
            todo.append(n)
    return seen


def timed(fn, *args):
    t = time.perf_counter()
    out = fn(*args)
    return out, round(time.perf_counter() - t, 3)


# --- PostgreSQL: relational tables, recursive CTE ------------------------------------------------------------


def pg_load(nodes, edges):
    with psycopg.connect(PG, autocommit=True) as c:
        c.execute("DROP TABLE IF EXISTS edge; DROP TABLE IF EXISTS node")
        c.execute("CREATE TABLE node (id text PRIMARY KEY, kind text NOT NULL, name text, props jsonb)")
        c.execute("CREATE TABLE edge (src text NOT NULL REFERENCES node, dst text NOT NULL REFERENCES node, kind text)")
        with c.cursor().copy("COPY node (id, kind, name, props) FROM STDIN") as cp:
            for n in nodes:
                cp.write_row((n["id"], n["kind"], n["name"], json.dumps(n)))
        with c.cursor().copy("COPY edge (src, dst, kind) FROM STDIN") as cp:
            for e in edges:
                cp.write_row(e)
        c.execute("CREATE INDEX ON edge (dst)")
        c.execute("ANALYZE")


def pg_impact(start):
    q = """WITH RECURSIVE impact(id) AS (
             SELECT src FROM edge WHERE dst = %s
             UNION SELECT e.src FROM edge e JOIN impact i ON e.dst = i.id)
           SELECT id FROM impact"""
    with psycopg.connect(PG) as c:
        return {r[0] for r in c.execute(q, (start,))}


# --- Apache AGE: property graph in PostgreSQL, Cypher -----------------------------------------------------------


def age(c):
    c.execute("LOAD 'age'")
    c.execute('SET search_path = ag_catalog, "$user", public')


def age_load(nodes, edges):
    with psycopg.connect(AGE, autocommit=True) as c:
        c.execute("CREATE EXTENSION IF NOT EXISTS age")
        age(c)
        if c.execute("SELECT count(*) FROM ag_graph WHERE name = 'ekm'").fetchone()[0]:
            c.execute("SELECT drop_graph('ekm', true)")
        c.execute("SELECT create_graph('ekm')")
        c.execute("SELECT create_vlabel('ekm', 'N')")
        c.execute("SELECT create_elabel('ekm', 'D')")
        # Bulk load through the label tables (Cypher CREATE per element is far too slow for 100k+ elements).
        with c.cursor().copy('COPY ekm."N" (properties) FROM STDIN') as cp:
            for n in nodes:
                cp.write_row((json.dumps({"id": n["id"], "kind": n["kind"], "name": n["name"]}),))
        gid = {json.loads(props)["id"]: g for g, props in c.execute('SELECT id::text, properties::text FROM ekm."N"')}
        with c.cursor().copy('COPY ekm."D" (start_id, end_id, properties) FROM STDIN') as cp:
            for a, b, kind in edges:
                cp.write_row((gid[a], gid[b], json.dumps({"kind": kind})))
        c.execute('CREATE INDEX ON ekm."D" (end_id)')
        c.execute('CREATE INDEX ON ekm."D" (start_id)')
        c.execute("ANALYZE")


def age_impact(start):
    q = f"""SELECT * FROM cypher('ekm', $$
              MATCH (n:N)-[:D*]->(s:N {{id: '{start}'}}) RETURN DISTINCT n.id
            $$) AS (id agtype)"""
    with psycopg.connect(AGE) as c:
        age(c)
        c.execute("SET statement_timeout = '300s'")
        return {json.loads(r[0]) for r in c.execute(q)}


# --- Apache Jena Fuseki: RDF triples, SPARQL property path -------------------------------------------------------


def iri(x):
    return "<" + NS + urllib.parse.quote(x, safe="") + ">"


def fuseki_post(path, data, ctype):
    req = urllib.request.Request(f"{FUSEKI}/{path}", data=data, headers={"Content-Type": ctype}, method="POST")
    req.add_header("Accept", "application/sparql-results+json")
    req.add_header("Authorization", "Basic " + __import__("base64").b64encode(b"admin:p04").decode())
    with urllib.request.urlopen(req, timeout=900) as r:
        return r.read()


def fuseki_load(nodes, edges):
    fuseki_post("update", b"CLEAR DEFAULT", "application/sparql-update")
    lines = [f'{iri(n["id"])} <{NS}kind> "{n["kind"]}" .' for n in nodes]
    lines += [f"{iri(a)} <{NS}dependsOn> {iri(b)} ." for a, b, _ in edges]
    fuseki_post("data", "\n".join(lines).encode(), "application/n-triples")


def fuseki_impact(start):
    q = f"SELECT DISTINCT ?n WHERE {{ ?n <{NS}dependsOn>+ {iri(start)} }}"
    body = urllib.parse.urlencode({"query": q}).encode()
    out = json.loads(fuseki_post("query", body, "application/x-www-form-urlencoded"))
    return {urllib.parse.unquote(b["n"]["value"][len(NS) :]) for b in out["results"]["bindings"]}


STORES = {
    "postgresql_cte": (pg_load, pg_impact),
    "age_cypher": (age_load, age_impact),
    "fuseki_sparql": (fuseki_load, fuseki_impact),
}


def main():
    report = []
    for d in sys.argv[1:]:
        nodes = json.load(open(f"{d}/nodes.json"))
        edges = [tuple(e) for e in json.load(open(f"{d}/edges.json"))]
        kinds = {n["id"]: n["kind"] for n in nodes}
        rules = defaultdict(int)
        for a, b, k in edges:
            if k == "derived_by":
                rules[b] += 1
        starts = {
            "requirement": next(n["id"] for n in nodes if n["name"] == "casing.hopper_plate_thickness_mm"),
            "rule": max(rules, key=rules.get),
        }
        expected = {k: reference(edges, s) for k, s in starts.items()}
        entry = {
            "graph": d,
            "nodes": len(nodes),
            "edges": len(edges),
            "expected_sizes": {k: len(v) for k, v in expected.items()},
            "expected_kinds": {
                k: dict(sorted(__import__("collections").Counter(kinds[x] for x in v).items()))
                for k, v in expected.items()
            },
        }
        for name, (load, impact) in STORES.items():
            try:
                _, t_load = timed(load, nodes, edges)
                res = {"load_s": t_load}
                for k, s in starts.items():
                    got, t = timed(impact, s)
                    res[k] = {"s": t, "correct": got == expected[k], "size": len(got)}
            except Exception as exc:  # report and continue with the next store
                res = {"error": f"{type(exc).__name__}: {str(exc)[:300]}"}
            entry[name] = res
            print(name, d, res, file=sys.stderr, flush=True)
        report.append(entry)
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
