#!/usr/bin/env bash
# Build the whole synthetic ESP as far as it is modelled: every subsystem of the ESP system record (hopper, casing
# walls, inlet and outlet nozzles, hot roof, primary structure, collecting plates), the general arrangement as one
# model, and all checks. Optionally the subsystems not yet part of the system record (inlet screen, discharge
# rapping drive).
#
#   scripts/build-esp.sh [--drawings] [--standalone] [--out DIR] [--skip-image]
#
#   --drawings     also make the drawings and PDFs (slow: many minutes)
#   --standalone   also build the inlet screen and the discharge rapping drive (not in the ESP record yet)
#   --out DIR      output directory (default out/esp); it is replaced
#   --skip-image   do not refresh the FreeCAD worker image (it is cached, so refreshing is quick when unchanged)
#
# If the ESP has been baselined in the revision store (ADR-0032), the store is the design: the script builds its
# current revision (checked out to DIR/checkout) instead of the repository seed, which the tools would refuse.
# Results: DIR/system.md (all checks), DIR/arrangement/ (the whole ESP: .FCStd, .step), DIR/<subsystem>/.
set -euo pipefail

cd "$(dirname "$0")/.."
export UV_LINK_MODE=copy

ESP=domains/esp/examples/esp_synthetic.toml
ESP_UUID=17b4236d-eaea-4904-b789-29081d293308
OUT=out/esp
DRAWINGS=()
STANDALONE=0
SKIP_IMAGE=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --drawings) DRAWINGS=(--drawings) ;;
    --standalone) STANDALONE=1 ;;
    --skip-image) SKIP_IMAGE=1 ;;
    --out) OUT="$2"; shift ;;
    -h|--help) sed -n '2,16p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "unknown option: $1 (see --help)" >&2; exit 2 ;;
  esac
  shift
done

if [[ $SKIP_IMAGE -eq 0 ]]; then
  echo "== Refreshing the FreeCAD worker image"
  docker build -q --build-arg UID="$(id -u)" -t "${IAIEP_FREECAD_IMAGE:-iaiep-freecad-worker:dev}" workers/freecad >/dev/null
fi

rm -rf "$OUT"
mkdir -p "$OUT"
start=$(date +%s)

STORE="${IAIEP_STORE:-store}"
SOURCE="$ESP"
if [[ -d "$STORE/$ESP_UUID/revisions" ]]; then
  echo "== The ESP is in the revision store ($STORE): building its current revision"
  uv run iaiep-change checkout "$ESP_UUID" --store "$STORE" --out "$OUT/checkout"
  SOURCE="$OUT/checkout/system.json"
fi

echo "== Building the ESP from $SOURCE${DRAWINGS[*]:+ with drawings}"
status=0
uv run iaiep-system "$SOURCE" --out "$OUT" --build ${DRAWINGS[@]+"${DRAWINGS[@]}"} || status=$?

if [[ $STANDALONE -eq 1 ]]; then
  for record in inlet_screen rapping_drive; do
    echo "== Building $record (not in the ESP record yet)"
    uv run iaiep-build "domains/esp/examples/${record}_synthetic.toml" --out "$OUT/standalone/$record" \
      ${DRAWINGS[@]+"${DRAWINGS[@]}"} || status=$?
  done
fi

echo
echo "Done in $(( $(date +%s) - start )) s (exit code $status: 0 all checks passed, 1 a check failed, 2 could not build)."
echo "  All checks:  $OUT/system.md"
echo "  Whole ESP:   $(ls "$OUT"/arrangement/*.step 2>/dev/null || echo "$OUT/arrangement/ (not built)")"
echo "  Subsystems:  $OUT/<subsystem>/report.md"
if [[ $STANDALONE -eq 1 ]]; then echo "  Standalone:  $OUT/standalone/"; fi
exit $status
