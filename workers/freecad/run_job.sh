#!/bin/sh
# Step 1: model, checks, drawing page and exports without GUI. Step 2: PDF export with the GUI binary.
# The timeouts stop a hung FreeCAD process; the platform sets them (IAIEP_FREECAD_*_TIMEOUT_S) and also enforces an
# overall timeout. The export recomputes every view with the GUI, much more slowly than headless (ADR-0001, finding 20).
set -e
timeout "${IAIEP_BUILD_TIMEOUT_S:-600}" freecadcmd /opt/worker/main.py
timeout "${IAIEP_EXPORT_TIMEOUT_S:-1080}" freecad /opt/worker/export_pdf.py
