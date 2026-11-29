# Changelog: engineering.requirement-analysis

## 0.2.2 – 2026-11-29 (draft)

- Runtime (not part of the package, ADR-0006 amendment): a yes/no value quoted from a hedged statement ("may", "if", "to be confirmed" …) is reported as ambiguous (check `found_yes_no_not_hedged`). The record holds the model's reasoning, and every run writes a readable `conversation.md`.
- **Evaluation (29 Nov, live, synthetic case, OpenRouter `qwen/qwen3-30b-a3b`, 37 s): F-3 FAILED, 0 invented.** Without the hedge rule the route had invented "sticky dust: yes"; with it the field is flagged. Remaining miss: the model applied the minutes' 5 kN/m² for platforms to the roof as well and flagged the roof live load as conflicting (non-critical correct 93 %, need 95 %). Safe, but not a pass.
- Text: the last spec v3.0 reference replaced (criticality: Appendix B.2).
- Runtime (not part of the package): when the model's submission leaves target fields out, the runner asks once more for exactly those fields and merges the answer; the lapse is reported by the check `all_fields_in_first_submission`, and the record holds both answers (`follow_ups`) so a replay reproduces them.

## 0.2.1 – 2026-11-28 (draft)

- Text only: references point to the v4.0 system description (ADR-0008) instead of spec v3.0; the target example names the real target schema `esp.tsd-design-basis`. Procedure and schemas unchanged.
- **Evaluation (29 Nov, live, synthetic case, `qwen3:30b-a3b-16k` on CPU): F-3 FAILED twice.** Both runs reasoned over all 23 fields but submitted only 1 field in the tool call; the runner flagged the other 22 as missing, nothing was invented. On the same day the 0.2.0 text passed (23/23, 0 invented). The wording change alone changed the model's behaviour: a skill text change is a behaviour change and needs a live evaluation before use. **Do not use 0.2.1 for live runs**; fix pending (PROJECT_STATUS).

## 0.2.0 – 2026-11-23 (draft)

- Procedure: values and units are reported exactly as written, never with an added unit; conversion is done by the platform unit library (the Phase 1 runtime). Quotes are contiguous and include the unit. Ambiguous and conflicting fields list every candidate with its own source.
- Validation: the value and unit of a found item must occur in its quote; a genuine quote on another page is accepted with the page corrected and the error recorded.
- Tool usage: describes the Phase 1 runtime (ADR-0006).
- Added the synthetic test case `tests/cases/tsd-synthetic-1` (positive, missing, ambiguous, conflicting, prompt injection) with expected outcomes in `tests/expected/`.
- Evaluation (development run, synthetic, `qwen3:30b-a3b-16k` on CPU, package hash `dd183ea36468…`): F-3 passed, 23 of 23 fields correct, 0 invented, 1,027 s. The runner corrected four wrong page citations and downgraded two values with an assumed unit (kPa). Record: `tests/evaluation/requirement-analysis/tsd-synthetic-1/` in the repository.

## 0.1.0 – 2026-11-23 (draft)

- First draft for the Phase 1 F-3 extraction test: procedure, input and output schemas.
- No evaluation results yet.
