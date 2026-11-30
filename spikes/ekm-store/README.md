# Spike P0-4: EKM storage technology

Throw-away code for v4 Phase 0 (ADR-0008). Results and decisions: [ADR-0012](../../doc/adr/0012-ekm-storage.md).

Question: where do EKM records, identities and relationships live, and how is a change-impact query (v4 §7.2)
answered: relational with JSON, property graph or RDF?

## Run

All data is synthetic (the sized hopper of the end-to-end demo and the requirement-analysis case `tsd-synthetic-1`).

```bash
# Sized hopper from the recorded extraction (as in the README demo)
C=skills/engineering/requirement-analysis/tests/cases/tsd-synthetic-1
R=tests/evaluation/requirement-analysis/tsd-synthetic-1/run-2026-11-23.result.json
uv run iaiep-tsd-extract $C/case.json --out out/p04/extract \
    --replay tests/evaluation/requirement-analysis/tsd-synthetic-1/run-2026-11-23.record.json
uv run iaiep-hopper-size out/p04/extract --sizing domains/esp/examples/hopper_sizing_synthetic.toml --out out/p04/case

# Dependency graph of one hopper, and 500 copies sharing rules and requirements (scale test)
uv run python spikes/ekm-store/graph_export.py out/p04/case/ekm_record.json $R out/p04/g1
uv run python spikes/ekm-store/graph_export.py out/p04/case/ekm_record.json $R out/p04/g500 --copies 500

# PostgreSQL 17, Apache AGE (PostgreSQL 16) and Jena Fuseki on a private network; the same impact queries on each
sh spikes/ekm-store/run_bench.sh out/p04/report.json out/p04/g1 out/p04/g500
```

`run_bench.sh` starts and removes the stores itself and copies the graph files into a client container
(Docker-outside-of-Docker). Each store's answer is compared with a plain Python traversal.
