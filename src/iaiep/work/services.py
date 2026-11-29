"""Services that agents run (ADR-0014).

A service is a callable taking a :class:`ServiceContext` and returning a :class:`ServiceResult`. Domain packages
register theirs as entry points of the group ``iaiep.services`` (name = service ID), so the platform core knows no
equipment.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from importlib.metadata import entry_points
from pathlib import Path
from typing import Any
from uuid import UUID

GROUP = "iaiep.services"


@dataclass(frozen=True)
class ServiceContext:
    project_id: UUID
    project: str
    task: str
    parameters: Mapping[str, str]  # project parameters; paths are relative to ``root``
    inputs: Mapping[str, Path]  # artifacts of earlier tasks, keyed "<task>/<name>"
    workdir: Path  # empty directory for this task's outputs
    root: Path

    def path(self, parameter: str) -> Path:
        return self.root / self.parameters[parameter]


@dataclass
class ServiceResult:
    ok: bool
    outputs: dict[str, Path] = field(default_factory=dict)  # name -> file in the work directory
    summary: dict[str, Any] = field(default_factory=dict)
    message: str = ""
    version: str = ""  # service, skill or generator version, recorded with the result


Service = Callable[[ServiceContext], ServiceResult]


def registered() -> dict[str, Service]:
    return {ep.name: ep.load() for ep in entry_points(group=GROUP)}


def files_in(directory: Path, skip_suffixes: tuple[str, ...] = (".FCBak",)) -> dict[str, Path]:
    """Every file a service wrote, by its path relative to the work directory."""
    return {
        str(p.relative_to(directory)): p
        for p in sorted(directory.rglob("*"))
        if p.is_file() and not p.name.endswith(skip_suffixes)
    }
