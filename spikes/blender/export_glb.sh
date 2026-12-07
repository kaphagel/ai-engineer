#!/bin/sh
# Spike: export a built FreeCAD model (FCStd) as glTF (.glb, metres) for Blender, in the worker image.
# Docker-outside-of-Docker: files are copied, not mounted.
#   sh spikes/blender/export_glb.sh out/esp-synthetic/arrangement/esp_synthetic.FCStd out/esp-synthetic/arrangement/esp_synthetic.glb
set -e
here=$(cd "$(dirname "$0")" && pwd)
stage=$(mktemp -d)
cp "$here/export_glb.py" "$stage/export.py" && cp "$1" "$stage/in.FCStd"
cid=$(docker create iaiep-freecad-worker:dev freecadcmd /tmp/s/export.py)
trap 'docker rm -f "$cid" >/dev/null; rm -rf "$stage"' EXIT
docker cp "$stage/." "$cid:/tmp/s"
timeout 900 docker start -a "$cid" | grep -v "%)"
docker cp "$cid:/tmp/s/esp.glb" "$2"
