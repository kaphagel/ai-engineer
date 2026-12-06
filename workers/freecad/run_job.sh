#!/bin/sh
# Step 1: model, checks, drawing page and exports without GUI. Step 2: PDF export with the GUI binary.
# The timeouts stop a hung FreeCAD process; the platform sets them (IAIEP_FREECAD_*_TIMEOUT_S) and also enforces an
# overall timeout. The export waits for the views FreeCAD computes when it opens the model (ADR-0001, findings 20-21).
set -e
timeout "${IAIEP_BUILD_TIMEOUT_S:-600}" freecadcmd /opt/worker/main.py
timeout "${IAIEP_EXPORT_TIMEOUT_S:-1080}" freecad /opt/worker/export_pdf.py
