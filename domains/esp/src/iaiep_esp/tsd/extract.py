"""Extract the hopper-relevant TSD fields from customer documents with the requirement-analysis skill (F-3).

    iaiep-tsd-extract CASE.json --out DIR [--expected EXPECTED.json | --tsd TSD.xlsx] [--replay RECORD.json]

Runs the draft skill ``engineering.requirement-analysis`` (development run) on the case's sources with the model
configured by LLM_BASE_URL, LLM_MODEL, LLM_API_KEY, LLM_ROUTE_CLASSIFICATION and LLM_CONTEXT_TOKENS, or replays a
recorded run. Writes result.json (the skill output), record.json (the execution record), conversation.md (the
record as a readable conversation with the model, see iaiep-conversation) and, with expectations, evaluation.json.
Exit code: 0 done (and F-3 passed, if evaluated), 1 F-3 failed, 2 refused or failed.
"""

import argparse
import json
import sys
from pathlib import Path

from pydantic import ValidationError

from iaiep.config import ConfigError, LLMSettings
from iaiep.extraction.conversation import render
from iaiep.extraction.evaluation import Expectation, evaluate
from iaiep.extraction.requirement_analysis import (
    ModelClient,
    OpenAICompatibleClient,
    ReplayClient,
    SkillRefusedError,
    SkillRunError,
    load_case,
    run_requirement_analysis,
)
from iaiep.skills.package import SkillPackageError, load_skill
from iaiep_esp.tsd.importer import UnsupportedTemplateError, read_tsd
from iaiep_esp.tsd.target import TARGET, expectations_from_tsd

DEFAULT_SKILL = Path("skills/engineering/requirement-analysis")


def load_expectations(path: Path) -> dict[str, Expectation]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return {name: Expectation.model_validate(e) for name, e in data.items()}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="iaiep-tsd-extract", description=__doc__.split("\n\n")[0])
    parser.add_argument("case", type=Path, help="case.json: project, sources and target")
    parser.add_argument("--out", type=Path, required=True, help="output directory")
    truth = parser.add_mutually_exclusive_group()
    truth.add_argument("--expected", type=Path, help="expected outcome per field (synthetic cases)")
    truth.add_argument("--tsd", type=Path, help="the project's TSD as ground truth (confidential cases)")
    parser.add_argument("--replay", type=Path, help="replay the model response of a record.json, no model call")
    parser.add_argument("--skill", type=Path, default=DEFAULT_SKILL, help=f"skill package (default {DEFAULT_SKILL})")
    args = parser.parse_args(argv)

    try:
        skill = load_skill(args.skill)
        case = load_case(args.case)
        if (case.target.schema_id, case.target.schema_version) != (TARGET.schema_id, TARGET.schema_version):
            raise ValueError(
                f"the case targets {case.target.schema_id} v{case.target.schema_version}, not "
                f"{TARGET.schema_id} v{TARGET.schema_version}"
            )
        expectations = None
        if args.expected:
            expectations = load_expectations(args.expected)
        elif args.tsd:
            expectations = expectations_from_tsd(read_tsd(args.tsd))
        client: ModelClient
        if args.replay:
            record = json.loads(args.replay.read_text(encoding="utf-8"))
            model = record["model"]
            settings = LLMSettings(model["base_url"], model["model"], "replay", model["route_classification"])
            client = ReplayClient(record)
        else:
            settings = LLMSettings.from_env()
            client = OpenAICompatibleClient(settings)
    except (OSError, ValueError, ConfigError, SkillPackageError, ValidationError, UnsupportedTemplateError) as e:
        print(f"cannot start: {e}", file=sys.stderr)
        return 2

    status = f"{skill.manifest.status}, development run"
    print(f"{skill.skill_id} {skill.version} ({status}), package {skill.package_hash[:12]}")
    print(
        f"case {case.case_id}: {len(case.sources)} sources -> {settings.model} at {settings.base_url}"
        + (" (replay)" if args.replay else ""),
        flush=True,
    )
    args.out.mkdir(parents=True, exist_ok=True)
    try:
        run = run_requirement_analysis(skill, case.project_id, case.sources, TARGET, client, settings, development=True)
    except SkillRefusedError as e:
        print(f"REFUSED: {e}", file=sys.stderr)
        return 2
    except SkillRunError as e:
        (args.out / "record.json").write_text(json.dumps(e.record, indent=2, ensure_ascii=False) + "\n")
        (args.out / "conversation.md").write_text(render(e.record) + "\n", encoding="utf-8")
        print(f"FAILED: {e} (record and conversation in {args.out})", file=sys.stderr)
        return 2

    (args.out / "result.json").write_text(json.dumps(run.result, indent=2, ensure_ascii=False) + "\n")
    (args.out / "record.json").write_text(json.dumps(run.record, indent=2, ensure_ascii=False) + "\n")
    (args.out / "conversation.md").write_text(render(run.record, run.result) + "\n", encoding="utf-8")
    response = run.record["response"]
    print(
        f"model: {response['seconds']} s, {response['prompt_tokens']} prompt + "
        f"{response['completion_tokens']} completion tokens"
    )
    print(f"conversation with the model: {args.out / 'conversation.md'}")
    print("summary: " + ", ".join(f"{k} {v}" for k, v in run.result["summary"].items()))
    for check in run.checks:
        print(f"check {'ok  ' if check.passed else 'FAIL'} {check.name}" + "".join(f"\n  {d}" for d in check.details))
    if expectations is None:
        return 0
    evaluation = evaluate(run.result, expectations)
    (args.out / "evaluation.json").write_text(evaluation.model_dump_json(indent=2) + "\n")
    print(evaluation.summary())
    return 0 if evaluation.passed else 1


if __name__ == "__main__":
    sys.exit(main())
