"""A readable conversation from a skill execution record, for people who check a run.

    iaiep-conversation RECORD.json [--result RESULT.json] [--out FILE.md]

Shows what the runner sent to the model (instructions, task, document text, offered tool), what the model answered
(reasoning if the model returns it, message text, tool call), the runner's follow-up question and answer, the
runner's checks and, with the result, what the runner concluded per field. The record stays the authoritative copy.
The conversation contains the source text, like the record: keep it with the same classification as the sources (D-15).
"""

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any


def _block(text: str, lang: str = "") -> str:
    fence = "~" * max([4, *(len(m) + 1 for m in re.findall(r"~{3,}", text))])
    return f"{fence}{lang}\n{text.rstrip()}\n{fence}"


def _cell(text: object) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ")


def _pretty_json(raw: str | None) -> str:
    if raw is None:
        return "(no tool call)"
    try:
        return json.dumps(json.loads(raw), indent=2, ensure_ascii=False)
    except json.JSONDecodeError:
        return raw


def _claims(raw: str | None) -> dict[str, dict[str, Any]]:
    try:
        items = json.loads(raw or "").get("items", [])
        if isinstance(items, str):
            items = json.loads(items)
    except (json.JSONDecodeError, AttributeError):
        return {}
    return {i["field"]: i for i in items if isinstance(i, dict) and "field" in i}


def _claim_text(item: dict[str, Any] | None) -> str:
    if item is None:
        return "(not reported)"
    value = " ".join(str(item.get(k) or "") for k in ("value_as_stated", "unit_as_stated")).strip()
    quotes = "; ".join(
        f"“{s.get('quote', '')}” ({s.get('artifact_id')} p{s.get('page')})" for s in item.get("sources", [])
    )
    return " ".join(p for p in (f"**{item.get('status')}**", value, quotes) if p)


def _conclusion_text(item: dict[str, Any]) -> str:
    value = " ".join(str(item[k]) for k in ("value", "unit") if item.get(k) not in (None, ""))
    return " ".join(p for p in (f"**{item['status']}**", value, f"— {item['note']}" if item.get("note") else "") if p)


def _response(title: str, response: dict[str, Any]) -> list[str]:
    tokens = f"{response.get('prompt_tokens')} prompt + {response.get('completion_tokens')} completion tokens"
    lines = [f"## {title}", "", f"{response.get('seconds')} s, {tokens}.", ""]
    if response.get("reasoning"):
        lines += ["### Reasoning", "", _block(response["reasoning"]), ""]
    if response.get("content"):
        lines += ["### Message", "", _block(response["content"]), ""]
    lines += [
        "### Tool call (`submit_extraction`)",
        "",
        _block(_pretty_json(response.get("tool_arguments")), "json"),
        "",
    ]
    return lines


def render(record: dict[str, Any], result: dict[str, Any] | None = None) -> str:
    skill, model = record["skill"], record["model"]
    lines = [
        f"# Conversation: {skill['skill_id']} {skill['version']} ({skill['status']})",
        "",
        f"Model `{model['model']}` at {model['base_url']} (route approved for {model['route_classification']} data), "
        f"started {record.get('started_at')}, project {record['input']['project_id']}.",
        "",
    ]
    response, follow_ups = record.get("response"), record.get("follow_ups", [])
    if result is not None and response is not None:
        claims = _claims(response.get("tool_arguments"))
        for f in follow_ups:
            claims |= {k: v for k, v in _claims(f["response"].get("tool_arguments")).items() if k in f["missing"]}
        lines += [
            "## Per field: what the model claimed, what the runner concluded",
            "",
            "| Field | Model claimed | Runner concluded |",
            "|---|---|---|",
            *(
                f"| {_cell(i['field'])} | {_cell(_claim_text(claims.get(i['field'])))} | {_cell(_conclusion_text(i))} |"
                for i in result["items"]
            ),
            "",
            "Summary: " + ", ".join(f"{k} {v}" for k, v in result["summary"].items()) + ".",
            "",
        ]
        if result.get("open_issues"):
            lines += ["Open issues the model raised:", ""]
            lines += [
                f"- for {i['for_role']}: {i['description']} ({', '.join(i['fields'])})" for i in result["open_issues"]
            ]
            lines += [""]

    for n, message in enumerate(record["prompt"]["messages"], 1):
        lines += [f"## Message {n}: {message['role']}", "", _block(message["content"]), ""]
    tool = record["prompt"]["tool"]["function"]
    lines += [
        f"## Tool offered to the model: `{tool['name']}`",
        "",
        tool.get("description", ""),
        "",
        "<details><summary>Parameter schema</summary>",
        "",
        _block(json.dumps(tool["parameters"], indent=2, ensure_ascii=False), "json"),
        "",
        "</details>",
        "",
    ]
    if response is None:
        lines += ["## Model answer", "", "(none recorded)", ""]
    else:
        lines += _response("Model answer", response)
    for f in follow_ups:
        lines += ["## Runner follow-up question", "", _block(f["request"]), ""]
        lines += _response("Model answer to the follow-up", f["response"])
    if record.get("checks"):
        lines += ["## Runner checks", ""]
        for c in record["checks"]:
            lines += [f"- {'ok' if c['passed'] else '**FAIL**'} {c['name']}", *(f"  - {d}" for d in c["details"])]
        lines += [""]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="iaiep-conversation", description=__doc__.split("\n\n")[0])
    parser.add_argument("record", type=Path, help="record.json of a skill run")
    parser.add_argument("--result", type=Path, help="result.json of the run (default: next to the record, if present)")
    parser.add_argument("--out", type=Path, help="write Markdown here instead of standard output")
    args = parser.parse_args(argv)
    result_path = args.result or args.record.with_name("result.json")
    try:
        record = json.loads(args.record.read_text(encoding="utf-8"))
        result = json.loads(result_path.read_text(encoding="utf-8")) if result_path.exists() else None
        text = render(record, result)
    except (OSError, ValueError, KeyError) as e:
        print(f"cannot render: {e}", file=sys.stderr)
        return 2
    if args.out:
        args.out.write_text(text + "\n", encoding="utf-8")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
