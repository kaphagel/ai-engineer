#!/bin/sh
# Spike P0-3: run a spike script in the worker image. Docker-outside-of-Docker: files are copied, not mounted.
#   sh spikes/ap242/run_in_worker.sh SCRIPT.py IN.step IDENTITY.json [OUT.step] [CANDIDATE.step]
# SCRIPT reads /tmp/s/in.step, identity.json and candidate.step; OUT.step is copied back from /tmp/s/out.step.
set -e
here=$(cd "$(dirname "$0")" && pwd)
stage=$(mktemp -d)
cp "$here/$1" "$stage/script.py" && cp "$2" "$stage/in.step" && cp "$3" "$stage/identity.json"
[ -n "$5" ] && cp "$5" "$stage/candidate.step"
cid=$(docker create iaiep-freecad-worker:dev freecadcmd /tmp/s/script.py)
trap 'docker rm -f "$cid" >/dev/null; rm -rf "$stage"' EXIT
docker cp "$stage/." "$cid:/tmp/s"
timeout 900 docker start -a "$cid"
if [ -n "$4" ] && [ "$4" != "-" ]; then docker cp "$cid:/tmp/s/out.step" "$4"; fi
