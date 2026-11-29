# ADR-0006: Phase 1 skill runner: the model reports, deterministic code verifies

- **Status:** Accepted
- **Date:** 2026-11-23
- **Related:** spec §6.8 (skill layer), §6.8.5 (deterministic boundaries), §25 Phase 1, §1.2 F-3, D-15, D-16, ADR-0002
- **Code:** `src/iaiep/skills/` (package loader and hash), `src/iaiep/extraction/` (runner, evaluation), `src/iaiep/documents.py`, `src/iaiep/units.py`, `domains/esp/src/iaiep_esp/tsd/target.py` and `extract.py`

## Context

Phase 1 needs the draft skill `engineering.requirement-analysis` to run on documents (F-3) without the Phase 2 registry and runtime (§6.8.8). The first target is the hopper-relevant part of the company TSD, because the TSD the project manager filled in from the customer documents is a ready ground truth (`doc/tsd-hopper-mapping.md`).

The first live run on a synthetic case (`qwen3:30b-a3b`, CPU) produced a schema-valid result and resisted a prompt injection, but:

- it cited genuine quotes with the wrong page number (4 of 23 fields);
- it added a unit (`kPa`) that the source does not write, turning an ambiguous pressure `-5 / +3` into two found values (F-3 counts these as invented);
- Ollama silently truncated the prompt to 2,669 tokens: its OpenAI-compatible endpoint uses the server's default context and ignores `num_ctx`.

## Decision

1. **The skill package is loaded directly** (`iaiep.skills.package.load_skill`) and validated as Phase 2 will: manifest schema, frontmatter, directory and `skill_id` agreement, the platform tool and permission vocabulary, JSON Schemas, no `scripts/`. The canonical package hash follows §6.8.3: per file in path order, the relative POSIX path, NUL, the content length, NUL and the content with LF line endings; `CHANGELOG.md`, `README.md` and caches excluded. A draft skill runs only in a run marked as a development run.
2. **The model reports, the runner decides.** The model submits, through one tool, each value and unit exactly as written plus its quote. Deterministic code then:
   - checks that every quote occurs verbatim (whitespace, case and typographic characters normalized) on the cited page of the cited artifact;
   - checks that the number and the unit of every found value occur in its quote; otherwise the item becomes `ambiguous` (the value or unit may have been calculated or assumed);
   - converts units with `iaiep.units` and keeps the original value and unit;
   - copies the criticality from the target, adds an open issue for every critical field not found, computes the summary, and validates the result against the skill's output schema.
   A value that fails these checks is never passed on as `found`. Each check is reported, so model errors stay visible even when the runner corrects or downgrades them.
3. **Page correction.** A genuine quote that occurs on exactly one other page is accepted with the page corrected; the correction is reported as a failed `cited_page_correct` check. A quote found nowhere, or on several pages, is rejected.
4. **Refusal before any model call** (stop conditions of the skill): a source whose classification exceeds the route's approval (`LLM_ROUTE_CLASSIFICATION`, default `public`; restricted never), an unreadable source, an input that fails the skill's input schema, or a prompt that may not fit `LLM_CONTEXT_TOKENS`. After the call, a server that reports far fewer prompt tokens than the prompt can have is treated as truncation and the run fails.
5. **Ollama context.** For the development model, a derived tag `qwen3:30b-a3b-16k` (`num_ctx 16384`, no copied weights) was created on `ecsserver` with the product owner's approval. Runs use `LLM_MODEL=qwen3:30b-a3b-16k LLM_CONTEXT_TOKENS=16384`. The provider-neutral interface of ADR-0002 is unchanged.
6. **Evaluation.** `iaiep.extraction.evaluation` scores each field as correct, flagged, wrong, invented or needs_review and applies the F-3 criteria. Synthetic cases carry expected outcomes in the skill package (`tests/expected/`); for real cases the project's TSD is the ground truth, and fields the TSD leaves empty or as free text need a person (`needs_review`). CI replays a recorded model response (`tests/evaluation/requirement-analysis/`, outside the package so that the package hash in the record stays valid); live runs are on demand.

## Consequences

- Run 1's response replayed through the final runner passes F-3 (23/23 correct, 0 invented), while its checks still show the four wrong page numbers and the two assumed units. A fresh run 2 with skill 0.2.0 (whose prompt forbids adding units) made the same two mistakes, which the runner caught again: F-3 passed, 23/23. These model errors are repeatable and must be caught by code, not by prompting. This is still one synthetic case: the checks are general, but F-3 evidence needs the reference cases.
- The value check compares numbers only; a model can still report a genuine number from the wrong sentence (for example the injected "12 mm" in the synthetic minutes, which is in its quote). The evaluation against expectations or the TSD catches this; the runner cannot.
- A unit written only in a table heading, away from the value, fails the unit check and gives `ambiguous`. That is the safe direction; revisit with real documents.
- The development model needs 13–14 minutes per run of this size on CPU (about 4,400 prompt and 6,000 completion tokens, mostly reasoning).
- The runner is Phase 1 orchestration. In Phase 2 the registry, permission intersection and immutable execution records replace the direct loading and the JSON record file; the checks, units, evaluation and package hash are kept.

## Amendment 2026-11-29: follow-up request for fields left out

Live runs with skill text 0.2.1 showed a new failure: the model reasoned over all 23 fields but submitted only one in its tool call, twice; the same model passed with the 0.2.0 text. A wording change alone changed the model's behaviour. The product owner chose to make the runner robust instead of tuning the wording:

- When the submission leaves target fields out, the runner asks the model once more, in the same conversation, for exactly those fields, and merges the answer. Every merged value goes through the same checks.
- The lapse stays visible: the check `all_fields_in_first_submission` fails and names the fields that were asked again.
- The execution record holds both answers (`follow_ups`), so a replay reproduces the run.
- Any change to a skill's text is a behaviour change and needs a live evaluation before use.

## Amendment 2026-11-29: hedged yes/no answers, output limit, readable conversation

On OpenRouter the same model reported "sticky dust: yes" from "the ash *may* become sticky": an invented fact that the
quote checks could not catch, because a yes/no value does not occur in its quote. The product owner chose a runner rule:

- A yes/no value whose quote contains a hedge word (may, might, could, possibly, likely, if, unless, depending, to be
  confirmed, optional and similar; English only, heuristic) is reported as ambiguous, not found. The check
  `found_yes_no_not_hedged` names the field.
- The model's output limit is configurable (`LLM_MAX_OUTPUT_TOKENS`, default 8000). It is sent as `max_tokens` (paid
  providers reserve credit for the limit) and used in the prompt-size check.
- The record also holds the model's reasoning when the server returns it separately (`reasoning`). Every run writes
  `conversation.md` next to `record.json`: the prompt, the answers, the follow-up, the checks and a per-field table of
  what the model claimed against what the runner concluded (`iaiep-conversation RECORD.json` renders older records).
  Like the record, it contains the source text and keeps the sources' classification (D-15).
