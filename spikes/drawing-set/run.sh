#!/bin/sh
# Spike for plan step 2.1: run both phases in the worker image and copy the outputs to OUT_DIR.
#   sh spikes/drawing-set/run.sh OUT_DIR
set -e
here=$(cd "$(dirname "$0")" && pwd)
cid=$(docker create iaiep-freecad-worker:dev sh -c \
  "timeout 300 freecadcmd /tmp/s/views_freecad.py && QT_QPA_PLATFORM=offscreen timeout 300 freecad /tmp/s/export_freecad.py")
trap 'docker rm -f "$cid" >/dev/null' EXIT
docker cp "$here/." "$cid:/tmp/s"
docker start -a "$cid" || true
mkdir -p "$1" && docker cp "$cid:/tmp/s/out/." "$1"
