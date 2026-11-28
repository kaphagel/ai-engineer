"""Engineering rules as data (ADR-0007; spec §11.2): the rule file format.

A rule package holds the rules of one sub-assembly (for example the hopper shell) as TOML. Every rule has
an ID, a version, a type, its formula as a restricted expression (``iaiep.rules.expressions``), the unit of
its result, a source and an approval state, and may carry test cases. Rule types:

- ``equation``: ``output`` = ``expression``.
- ``solve``: ``output`` is the value ``x`` in ``bracket`` that satisfies ``equation`` (``lhs == rhs``), found
  by bisection to ``tolerance``; for relations that cannot be written as an explicit formula (spec §10.7.1).
- ``constraint``: ``expression`` must be true; a constraint that is not approved is reported as such.

``applies_if`` (an expression) limits a rule to the cases it is meant for. A value given in the design model
always wins over a rule that would derive it (spec §10.7: a derived value never overwrites a specified one).
"""

import tomllib
from pathlib import Path
from typing import Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from iaiep.rules.expressions import parse

RULE_SCHEMA_VERSION = 1
NAME = r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)*$"
VERSION = r"^\d+\.\d+\.\d+$"


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class RuleTest(_Model):
    given: dict[str, Any]
    expect: float | bool | list[float]
    tolerance: float = Field(default=1e-6, ge=0)


class Rule(_Model):
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]*$")
    version: str = Field(default="0.1.0", pattern=VERSION)
    type: Literal["equation", "solve", "constraint"]
    description: str = Field(min_length=1)
    output: str | None = Field(default=None, pattern=NAME)
    unit: str | None = None
    expression: str | None = None
    equation: str | None = None
    bracket: list[str] | None = Field(default=None, min_length=2, max_length=2)
    tolerance: float = Field(default=1e-13, gt=0)  # relative, for solve rules
    applies_if: str | None = None
    source: str = Field(min_length=1)
    approved: bool
    tests: list[RuleTest] = []

    @model_validator(mode="after")
    def _shape(self) -> Self:
        errors = []
        if self.type == "constraint":
            if self.expression is None or self.output is not None:
                errors.append("a constraint has an expression and no output")
        else:
            if self.output is None or self.unit is None:
                errors.append(f"an {self.type} rule needs output and unit")
            if self.type == "equation" and self.expression is None:
                errors.append("an equation rule needs an expression")
            if self.type == "solve" and (self.equation is None or self.bracket is None):
                errors.append("a solve rule needs equation and bracket")
        if errors:
            raise ValueError(f"rule {self.id}: " + "; ".join(errors))
        for text in [self.expression, self.equation, self.applies_if, *(self.bracket or [])]:
            if text is not None:
                parse(text)
        return self

    @property
    def ref(self) -> str:
        return f"{self.id}@{self.version}"


class RulePackage(_Model):
    """The rules of one sub-assembly. ``source`` and ``approved`` are defaults for rules that do not set them."""

    schema_version: int
    id: str = Field(pattern=r"^[a-z0-9-]+\.[a-z0-9-]+$")
    version: str = Field(pattern=VERSION)
    sub_assembly: str = Field(min_length=1)
    description: str = Field(min_length=1)
    rules: list[Rule] = Field(min_length=1)

    @model_validator(mode="before")
    @classmethod
    def _defaults(cls, data: Any) -> Any:
        if isinstance(data, dict) and isinstance(data.get("rules"), list):
            defaults = {k: data.pop(k) for k in ("source", "approved") if k in data}
            data["rules"] = [{**defaults, **r} if isinstance(r, dict) else r for r in data["rules"]]
        return data

    @model_validator(mode="after")
    def _unique(self) -> Self:
        if self.schema_version != RULE_SCHEMA_VERSION:
            raise ValueError(f"unsupported rule schema_version {self.schema_version}")
        ids = [r.id for r in self.rules]
        outputs = [r.output for r in self.rules if r.output is not None]
        if len(ids) != len(set(ids)):
            raise ValueError(f"{self.id}: rule IDs must be unique")
        if len(outputs) != len(set(outputs)):
            raise ValueError(f"{self.id}: two rules derive the same output")
        return self

    @property
    def ref(self) -> str:
        return f"{self.id}@{self.version}"

    @classmethod
    def load(cls, path: Path) -> "RulePackage":
        with path.open("rb") as fh:
            return cls.model_validate(tomllib.load(fh))


def find_packages(directory: Path) -> dict[str, RulePackage]:
    """Every rule package below ``directory`` (files named ``rules.toml``), by package ID."""
    found: dict[str, RulePackage] = {}
    for path in sorted(directory.rglob("rules.toml")):
        package = RulePackage.load(path)
        if package.id in found:
            raise ValueError(f"rule package {package.id} defined twice")
        found[package.id] = package
    return found
