"""JSON Schemas of the authored files (ADR-0035): current with the models, and every committed file valid."""

import json
import tomllib
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

from iaiep import schemas

ROOT = Path(__file__).parents[2]
# File kind -> the files of that kind (the same globs as .taplo.toml). The hopper sizing input is an older, separate
# input of the requirement-analysis demo, not an EKM record.
FILES = {
    "ekm-record": ["domains/*/examples/*.toml"],
    "pattern": ["domains/*/src/*/data/patterns/*.toml"],
    "rule-package": ["domains/*/src/*/data/rules/*/rules.toml", "src/iaiep/data/rules/*/rules.toml"],
    "design-basis": [
        "domains/*/src/*/data/design-basis/*.toml",
        "src/iaiep/data/design-basis/*.toml",
        "domains/*/examples/design-basis/*.toml",
    ],
    "library-item": ["domains/*/src/*/data/library/*.toml"],
    "acceptance-rule-set": ["src/iaiep/data/acceptance/test-*.toml"],
    "designation-policy": ["domains/*/src/*/data/designation-policies/*.toml"],
}
NOT_RECORDS = {"hopper_sizing_synthetic.toml"}


def validator(kind: str) -> Draft202012Validator:
    return Draft202012Validator(json.loads((schemas.SCHEMA_DIR / f"{kind}.schema.json").read_text(encoding="utf-8")))


def test_the_committed_schemas_are_current() -> None:
    assert schemas.main(["--check"]) == 0, "run: uv run python -m iaiep.schemas"


@pytest.mark.parametrize("kind", sorted(FILES))
def test_every_committed_file_is_valid_against_its_schema(kind: str) -> None:
    paths = sorted({p for g in FILES[kind] for p in ROOT.glob(g) if p.name not in NOT_RECORDS})
    assert paths
    v = validator(kind)
    errors = {
        str(p.relative_to(ROOT)): [e.message for e in v.iter_errors(tomllib.loads(p.read_text(encoding="utf-8")))]
        for p in paths
    }
    assert not {k: e for k, e in errors.items() if e}


def test_the_schema_refuses_an_argument_in_the_wrong_place() -> None:
    """The editor shows what the build refuses: a pattern key written after an element table lands in its args."""
    pattern = tomllib.loads((ROOT / "domains/esp/src/iaiep_esp/data/patterns/hopper-trough.toml").read_text())
    assert not list(validator("pattern").iter_errors(pattern))
    bracing = next(e for e in pattern["elements"] if e["id"] == "bracing")
    bracing["args"]["joints_complete"] = True
    messages = [e.message for e in validator("pattern").iter_errors(pattern)]
    assert any("'joints_complete' was unexpected" in m for m in messages)


def test_a_misspelt_key_deep_in_an_argument_is_refused_by_the_build_and_the_schema() -> None:
    """Tables at any depth: a stiffener layout's spacing, a bracket's plates per wall kind."""
    from iaiep.cad.arguments import check

    layouts = [{"kind": "side", "position": "bottom", "spacing": {"max_mm": 800, "profle": "L75"}}]
    with pytest.raises(ValueError, match=r"layouts\[0\]\.spacing takes no argument 'profle' \(did you mean 'profile'"):
        check("stiffeners", "face_pattern", {"layouts": layouts})
    plates = {"side": [{"role": "gusset", "thickness_mm": 12, "quantiy": 2}]}
    with pytest.raises(ValueError, match=r"plates\.side\[0\] takes no argument 'quantiy'"):
        check("brackets", "wall_brackets", {"plates": plates})
    check("brackets", "wall_brackets", {"plates": "=bracket_plates"})  # an expression is left to the build

    pattern = tomllib.loads((ROOT / "domains/esp/src/iaiep_esp/data/patterns/hopper-trough.toml").read_text())
    stiffeners = next(e for e in pattern["elements"] if e["capability"] == "face_pattern")
    stiffeners["args"]["layouts"] = layouts
    assert any("'profle' was unexpected" in e.message for e in validator("pattern").iter_errors(pattern))
