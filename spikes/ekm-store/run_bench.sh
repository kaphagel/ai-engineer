#!/bin/sh
# Spike P0-4: start the candidate stores on a private Docker network, run bench.py against them, stop them.
#   sh spikes/ekm-store/run_bench.sh OUT.json GRAPH_DIR [GRAPH_DIR ...]
# Docker-outside-of-Docker: graph files are copied into the client container, not mounted.
set -e
here=$(cd "$(dirname "$0")" && pwd)
out=$1; shift
net=p04-ekm
cleanup() { docker rm -f p04-pg p04-age p04-fuseki p04-client >/dev/null 2>&1 || true; docker network rm $net >/dev/null 2>&1 || true; }
trap cleanup EXIT
cleanup
docker network create $net >/dev/null
docker run -d --name p04-pg --network $net -e POSTGRES_PASSWORD=p04 postgres:17 >/dev/null
docker run -d --name p04-age --network $net -e POSTGRES_PASSWORD=p04 apache/age:release_PG16_1.6.0 >/dev/null
docker run -d --name p04-fuseki --network $net -e ADMIN_PASSWORD=p04 -e FUSEKI_DATASET_1=ekm \
    -e JVM_ARGS=-Xmx4g stain/jena-fuseki:latest >/dev/null
stage=$(mktemp -d)
cp "$here/bench.py" "$stage/"
names=""
for g in "$@"; do mkdir -p "$stage/$(basename "$g")"; cp "$g"/*.json "$stage/$(basename "$g")/"; names="$names $(basename "$g")"; done
docker create --name p04-client --network $net -w /w python:3.12-slim sh -c \
    "pip install -q 'psycopg[binary]' >/dev/null 2>&1 && sleep 20 && python bench.py $names > report.json" >/dev/null
docker cp "$stage/." p04-client:/w
docker start -a p04-client
docker cp p04-client:/w/report.json "$out"
rm -rf "$stage"
