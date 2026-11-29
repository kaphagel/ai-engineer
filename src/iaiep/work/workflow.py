"""Workflow templates: the tasks of a project type, as data (ADR-0014).

A task names the department and permission it needs and either the service an agent runs or ``gate = true`` (a
human decision). ``depends_on`` orders the tasks; ``verifies`` names the tasks whose outputs a verification task
checks, so the platform can require an independent department (v4 §11.1).
"""

import tomllib
from pathlib import Path
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

SLUG = r"^[a-z][a-z0-9_]*$"


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class TaskTemplate(_Model):
    key: str = Field(pattern=SLUG)
    title: str = Field(min_length=1)
    department: str = Field(pattern=SLUG)
    permission: str = Field(min_length=1)
    service: str | None = None
    gate: bool = False
    depends_on: list[str] = []
    verifies: list[str] = []

    @model_validator(mode="after")
    def _kind(self) -> Self:
        if self.gate == (self.service is not None):
            raise ValueError(f"task {self.key}: either a service (agent work) or gate = true (human decision)")
        return self


class Workflow(_Model):
    id: str = Field(pattern=r"^[a-z][a-z0-9-]*$")
    version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    domain: str = Field(min_length=1)
    description: str = ""
    required_parameters: list[str] = []
    optional_parameters: list[str] = []
    tasks: list[TaskTemplate] = Field(min_length=1)

    @model_validator(mode="after")
    def _graph(self) -> Self:
        keys = [t.key for t in self.tasks]
        errors = ["task keys must be unique"] if len(keys) != len(set(keys)) else []
        before: set[str] = set()
        for t in self.tasks:  # dependencies must come earlier: this also rules out cycles
            errors += [
                f"task {t.key}: depends on {d!r}, which is not an earlier task" for d in t.depends_on if d not in before
            ]
            errors += [
                f"task {t.key}: verifies {v!r}, which is not an earlier task" for v in t.verifies if v not in before
            ]
            before.add(t.key)
        if errors:
            raise ValueError("; ".join(errors))
        return self

    @classmethod
    def load(cls, path: Path) -> "Workflow":
        with path.open("rb") as fh:
            return cls.model_validate(tomllib.load(fh))


def find(directory: Path, workflow_id: str) -> Workflow:
    for path in sorted(directory.glob("*.toml")):
        wf = Workflow.load(path)
        if wf.id == workflow_id:
            return wf
    raise ValueError(f"workflow {workflow_id!r} not found in {directory}")
