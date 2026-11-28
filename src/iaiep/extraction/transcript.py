"""Readable transcript of one model conversation, from an execution record (spec §6.8.5, §6.8.10).

The transcript contains the full prompt, including the source documents: it has the same data classification as
the sources (D-15) and is written next to the record, never committed for confidential cases.
"""

import json
from typing import Any

_FENCE = "````"


def _block(text: str, language: str = "text") -> str:
    return f"{_FENCE}{language}\n{text.rstrip()}\n{_FENCE}"


def transcript(record: dict[str, Any]) -> str:
    skill, model = record.get("skill", {}), record.get("model", {})
    response = record.get("response", {})
    lines = [
        f"# Conversation: {skill.get('skill_id')} {skill.get('version')} ({skill.get('status')})",
        "",
        f"- Model: `{model.get('model')}` at {model.get('base_url')} (route approved up to "
        f"{model.get('route_classification')})",
        f"- Started: {record.get('started_at')}; development run: {record.get('development_run')}",
        f"- Skill package hash: `{skill.get('package_hash')}`",
        f"- Prompt: {record.get('prompt_characters')} characters, {response.get('prompt_tokens')} tokens; "
        f"completion: {response.get('completion_tokens')} tokens; {response.get('seconds')} s",
        "",
    ]
    prompt = record.get("prompt")
    if prompt is None:
        lines += ["*The prompt was not recorded for this run (record from an earlier runner version).*", ""]
    else:
        for number, message in enumerate(prompt["messages"], start=1):
            what = {"system": "skill instructions and runtime notes", "user": "target fields and source documents"}
            lines += [
                f"## {number}. {message['role'].capitalize()}: {what.get(message['role'], '')}",
                "",
                _block(message["content"]),
                "",
            ]
        lines += [
            "<details><summary>Tool offered to the model</summary>",
            "",
            _block(json.dumps(prompt["tool"], indent=2, ensure_ascii=False), "json"),
            "",
            "</details>",
            "",
        ]
    lines += [
        "## Assistant: text (for reasoning models, the model's reasoning)",
        "",
        _block(response.get("content") or "(no text)"),
        "",
        "## Assistant: tool call `submit_extraction`",
        "",
    ]
    arguments = response.get("tool_arguments")
    if arguments is None:
        lines.append("*No tool call.*")
    else:
        try:
            lines.append(_block(json.dumps(json.loads(arguments), indent=2, ensure_ascii=False), "json"))
        except json.JSONDecodeError:
            lines.append(_block(arguments))
    if checks := record.get("checks"):
        lines += ["", "## Runtime checks of the model's output", ""]
        for check in checks:
            lines.append(f"- {'ok' if check['passed'] else '**FAIL**'} `{check['name']}`")
            lines += [f"  - {detail}" for detail in check["details"]]
    return "\n".join(lines) + "\n"
