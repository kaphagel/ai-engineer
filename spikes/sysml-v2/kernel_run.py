"""Spike P0-1: run SysML v2 text through the pilot implementation's Jupyter kernel, headless.

    python kernel_run.py CELL_FILE [CELL_FILE ...]      (inside the iaiep-sysml-spike image)

Each file is one cell (a SysML model or a % command). Writes out/result.json: a JSON list with, per cell, the kernel's text output
and any error. Throw-away code (ADR-0008, P0-1).
"""

import base64
import json
import re
import sys

from jupyter_client.manager import start_new_kernel

km, kc = start_new_kernel(kernel_name="sysml", startup_timeout=180)
results = []
try:
    for path in sys.argv[1:]:
        code = open(path, encoding="utf-8").read()
        msg_id = kc.execute(code)
        texts, errors, other = [], [], []
        while True:
            msg = kc.get_iopub_msg(timeout=600)
            if msg["parent_header"].get("msg_id") != msg_id:
                continue
            kind, content = msg["msg_type"], msg["content"]
            if kind == "stream":
                (errors if content["name"] == "stderr" else texts).append(content["text"])
            elif kind in ("execute_result", "display_data"):
                texts.append(content["data"].get("text/plain", ""))
                html = content["data"].get("text/html", "")
                if m := re.search(r'download="([^"]+)" href="data:application/json;base64,([^"]+)"', html):
                    with open(f"out/{m[1]}", "wb") as fh:  # %export sends the file as a browser download
                        fh.write(base64.b64decode(m[2]))
                    texts.append(f"exported out/{m[1]}")
            elif kind not in ("status", "execute_input"):
                other.append({"msg_type": kind, "content": content})
            elif kind == "error":
                errors.append(f"{content['ename']}: {content['evalue']}")
            elif kind == "status" and content["execution_state"] == "idle":
                break
        results.append({"cell": path, "output": "".join(texts), "errors": errors, "other": other})
finally:
    kc.stop_channels()
    km.shutdown_kernel(now=True)
with open("out/result.json", "w", encoding="utf-8") as fh:
    json.dump(results, fh, indent=1)
