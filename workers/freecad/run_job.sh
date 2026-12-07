#!/bin/sh
# Step 1: model, checks, drawing page and exports without GUI. Step 2, with the GUI binary: the PDF export for a job
# that asks for drawings, and for every job the native file saved again from the GUI, so that it opens showing the
# model (ADR-0001 findings 12, 22). Without drawings step 2 opens no TechDraw page and takes seconds.
# The timeouts stop a hung FreeCAD process; the platform sets them (IAIEP_FREECAD_*_TIMEOUT_S) and also enforces an
# overall timeout. The export waits for the views FreeCAD computes when it opens the model (ADR-0001, findings 20-21).
set -e
timeout "${IAIEP_BUILD_TIMEOUT_S:-600}" freecadcmd /opt/worker/main.py
timeout "${IAIEP_EXPORT_TIMEOUT_S:-1080}" freecad /opt/worker/export_pdf.py
