#!/bin/sh
# Spike P0-1: run SysML cells in the spike image. Docker-outside-of-Docker: files are copied, not mounted.
#   sh spikes/sysml-v2/run.sh OUT_DIR CELL_FILE [CELL_FILE ...]
# Cells are run in order in one kernel session; OUT_DIR receives result.json and anything the cells write to /work/out.
set -e
here=$(cd "$(dirname "$0")" && pwd)
out=$1; shift
stage=$(mktemp -d)
mkdir -p "$stage/cells" "$stage/out" "$out"
cp "$here/kernel_run.py" "$stage/"
names=""
for f in "$@"; do cp "$f" "$stage/cells/"; names="$names cells/$(basename "$f")"; done
cid=$(docker create ${NETWORK:+--network "$NETWORK"} -w /work iaiep-sysml-spike:0.63.1 sh -c "python kernel_run.py $names > out/kernel.log 2>&1")
trap 'docker rm -f "$cid" >/dev/null; rm -rf "$stage"' EXIT
docker cp "$stage/." "$cid:/work"
timeout 1200 docker start -a "$cid"
docker cp "$cid:/work/out/." "$out"
