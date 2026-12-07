#!/bin/sh
# Step 1: model, checks, drawing page and exports without GUI. Step 2: PDF export with the GUI binary, only for a job
# that asks for drawings (job.json is written by the platform with sorted keys and two-space indentation).
# The timeouts stop a hung FreeCAD process; the platform sets them (IAIEP_FREECAD_*_TIMEOUT_S) and also enforces an
# overall timeout. The export waits for the views FreeCAD computes when it opens the model (ADR-0001, findings 20-21).
set -e
timeout "${IAIEP_BUILD_TIMEOUT_S:-600}" freecadcmd /opt/worker/main.py
if ! grep -q '^  "drawings": false' "${IAIEP_JOB_DIR:-/job}/job.json"; then
  timeout "${IAIEP_EXPORT_TIMEOUT_S:-1080}" freecad /opt/worker/export_pdf.py
fi
