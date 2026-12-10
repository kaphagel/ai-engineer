"""The design basis (ADR-0019): engineering values and tables that are not part of one design (a bend table, later
load cases, thickness and spacing tables), kept as data in layers so that a company or project replaces them
without code changes.

A design-basis file (TOML) has a level, and a higher level overrides a lower one, value by value:

- ``platform``: general defaults shipped with the platform, normally ``assumed`` (``iaiep/data/design-basis``);
- ``domain``: defaults of an equipment domain package;
- ``company``: the company's standards, given as extra directories (for example confidential company data);
- ``project``: one project's or customer's values; applies only to a record that names it in ``project_basis``.

A value given in the record itself overrides them all. Two files of the same level in effect must not define the
same value, and a higher level must keep a table's columns and a value's unit. Values are plain data, never
expressions; records and rules use them by name, tables through ``lookup(table, key, ...)``.

A record receives, as parameters, only the design-basis values it refers to (by name in its elements, components,
parameters or rule packages), with their status and a source naming the file, its version and its level. The record
lists the design-basis files in effect in ``design_basis`` (provenance).
"""

import json
import re
import tomllib
from collections.abc import Iterable, Mapping
from enum import IntEnum
from pathlib import Path
from typing import Any, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from iaiep.ekm.model import EkmRecord, Parameter, Status
from iaiep.rules.model import NAME, VERSION, RulePackage

BASIS_SCHEMA_VERSION = 1


class Level(IntEnum):
    PLATFORM = 1
    DOMAIN = 2
    COMPANY = 3
    PROJECT = 4


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class BasisValue(_Model):
    value: float | int | bool | str | list[Any]
    unit: str = ""
    description: str = Field(min_length=1)
    # A table is a list of rows [key, ..., result]; its columns name the keys and the result (``lookup``).
    columns: list[str] | None = Field(default=None, min_length=2)
    status: Status
    source: str = Field(min_length=1)

    @model_validator(mode="after")
    def _shape(self) -> Self:
        if self.status not in (Status.SPECIFIED, Status.ASSUMED):
            raise ValueError("a design-basis value is specified or assumed")
        if self.columns is not None:
            rows = self.value if isinstance(self.value, list) else None
            if not rows or not all(isinstance(r, list) and len(r) == len(self.columns) for r in rows):
                raise ValueError(f"a table needs rows of {len(self.columns)} entries (columns {self.columns})")
        return self


class DesignBasis(_Model):
    """One design-basis file. ``source`` and ``status`` are defaults for values that do not set them."""

    schema_version: int
    id: str = Field(pattern=r"^[a-z0-9-]+\.[a-z0-9-]+$")
    version: str = Field(pattern=VERSION)
    level: str = Field(pattern="^(platform|domain|company|project)$")
    description: str = Field(min_length=1)
    values: dict[str, BasisValue] = Field(min_length=1)

    @model_validator(mode="before")
    @classmethod
    def _defaults(cls, data: Any) -> Any:
        if isinstance(data, dict) and isinstance(data.get("values"), dict):
            defaults = {k: data.pop(k) for k in ("source", "status") if k in data}
            data["values"] = {n: {**defaults, **v} if isinstance(v, dict) else v for n, v in data["values"].items()}
        return data

    @model_validator(mode="after")
    def _valid(self) -> Self:
        if self.schema_version != BASIS_SCHEMA_VERSION:
            raise ValueError(f"unsupported design-basis schema_version {self.schema_version}")
        bad = [n for n in self.values if not re.match(NAME, n)]
        if bad:
            raise ValueError(f"{self.id}: value names not allowed: {', '.join(bad)}")
        return self

    @property
    def rank(self) -> Level:
        return Level[self.level.upper()]

    @property
    def ref(self) -> str:
        return f"{self.id}@{self.version}"

    @classmethod
    def load(cls, path: Path) -> "DesignBasis":
        with path.open("rb") as fh:
            return cls.model_validate(tomllib.load(fh))


def find_bases(directory: Path) -> dict[str, DesignBasis]:
    """Every design-basis file below ``directory`` (``*.toml``), by ID."""
    found: dict[str, DesignBasis] = {}
    for path in sorted(directory.rglob("*.toml")):
        basis = DesignBasis.load(path)
        if basis.id in found:
            raise ValueError(f"design basis {basis.id} defined twice")
        found[basis.id] = basis
    return found


def in_effect(bases: Mapping[str, DesignBasis], projects: Iterable[str] = ()) -> list[DesignBasis]:
    """The files in effect for a record, lowest level first: every platform, domain and company file, and the
    project files the record names."""
    named = list(projects)
    for p in named:
        if p not in bases:
            raise ValueError(f"project design basis {p!r} not found")
        if bases[p].rank is not Level.PROJECT:
            raise ValueError(f"design basis {p!r} is a {bases[p].level} file, not a project file")
    chosen = [b for b in bases.values() if b.rank is not Level.PROJECT] + [bases[p] for p in named]
    return sorted(chosen, key=lambda b: (b.rank, b.id))


def resolve(bases: Iterable[DesignBasis]) -> dict[str, tuple[BasisValue, DesignBasis]]:
    """Each value with the file that gives it: the highest level wins. Two files of one level must not both give a
    value; a higher level must keep a table's columns and a value's unit."""
    resolved: dict[str, tuple[BasisValue, DesignBasis]] = {}
    for basis in sorted(bases, key=lambda b: b.rank):
        for name, value in basis.values.items():
            if name in resolved:
                below, owner = resolved[name]
                if owner.rank == basis.rank:
                    raise ValueError(f"{name} is given by both {owner.ref} and {basis.ref} ({basis.level} level)")
                if below.columns != value.columns or below.unit != value.unit:
                    raise ValueError(
                        f"{basis.ref} changes {name}: columns {value.columns} unit {value.unit!r}, "
                        f"but {owner.ref} has columns {below.columns} unit {below.unit!r}"
                    )
            resolved[name] = (value, basis)
    return resolved


def apply(ekm: EkmRecord, bases: Mapping[str, DesignBasis], packages: Mapping[str, RulePackage]) -> EkmRecord:
    """The record with the design-basis values it refers to added as parameters (a value the record gives itself
    wins) and ``design_basis`` set to the files in effect. Applying it again changes nothing."""
    effective = in_effect(bases, ekm.project_basis)
    resolved = resolve(effective)
    used = _names_used(ekm, packages) & resolved.keys()
    params = dict(ekm.parameters)
    for name in sorted(used - params.keys()):
        value, basis = resolved[name]
        params[name] = Parameter(
            value=value.value,
            unit=value.unit,
            status=value.status,
            source=f"design basis {basis.ref} ({basis.level}): {value.source}",
        )
    return ekm.model_copy(update={"parameters": params, "design_basis": [b.ref for b in effective]})


def _names_used(ekm: EkmRecord, packages: Mapping[str, RulePackage]) -> set[str]:
    """Every name that occurs in the record or in the rules of its rule packages that will run (a generous superset
    of the names they read). A rule whose output the record gives does not run, so its inputs are not needed."""
    texts = [ekm.model_dump_json()]
    for p in ekm.rule_packages:
        if p in packages:
            rules = [r for r in packages[p].rules if r.output is None or r.output not in ekm.parameters]
            texts += [json.dumps(r.model_dump(mode="json")) for r in rules]
    return {n for t in texts for n in re.findall(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*", t)}


def table(bases: Mapping[str, DesignBasis], ekm: EkmRecord, name: str) -> tuple[list[str], list[list[Any]], bool]:
    """The columns and rows of the design-basis table ``name`` in effect for the record, and whether the table is
    specified (rather than assumed)."""
    found = resolve(in_effect(bases, ekm.project_basis)).get(name)
    if found is None or found[0].columns is None or not isinstance(found[0].value, list):
        raise ValueError(f"no design-basis table {name!r}")
    value = found[0]
    rows = value.value if isinstance(value.value, list) else []
    return list(value.columns or []), [list(r) for r in rows], value.status is Status.SPECIFIED


def matching_row(columns: list[str], rows: list[list[Any]], values: Mapping[str, Any]) -> list[Any] | None:
    """The row whose columns equal ``values`` (column -> value; numbers within 1e-9), if any."""
    for row in rows:
        if all(_same(row[columns.index(c)], v) for c, v in values.items()):
            return row
    return None


def _same(a: Any, b: Any) -> bool:
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool):
        return abs(float(a) - float(b)) <= 1e-9 * (1 + abs(float(a)))
    return bool(a == b)
