"""Skill packages: loading, validation and the canonical package hash (v4 §8.3, Appendix C.5).

Packages are loaded directly from their directory; the registry, lifecycle enforcement and execution records
follow with the agent runtime (v4 Phase 1). A package that fails validation is never returned: ``load_skill`` raises
``SkillPackageError`` listing every problem.
"""

import hashlib
import json
import re
from pathlib import Path
from typing import Any, Literal

import yaml
from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from iaiep.skills.vocabulary import VOCABULARY

NAME = r"[a-z0-9]+(?:-[a-z0-9]+)*"
_SKILL_ID = re.compile(rf"(?P<namespace>{NAME})\.(?P<name>{NAME})")
_SEMVER = r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)"
# Optional frontmatter keys of the public Agent Skills format besides name and description.
_FRONTMATTER_KEYS = {"name", "description", "license", "compatibility", "metadata", "allowed-tools"}
# Excluded from the package hash (Appendix C.5): change notes and local caches.
_HASH_EXCLUDED_FILES = {"CHANGELOG.md", "README.md"}
_HASH_EXCLUDED_DIRS = {"__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache"}
_HASH_EXCLUDED_SUFFIXES = {".pyc", ".pyo"}

type SkillStatus = Literal["draft", "tested", "reviewed", "approved", "deprecated", "withdrawn"]


class SkillPackageError(ValueError):
    """The skill package is malformed. The message lists every problem found."""


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Owner(_Model):
    department: str = Field(min_length=1)
    role: str = Field(min_length=1)


class Scope(_Model):
    task_types: list[str] = Field(min_length=1)
    domains: list[str] = Field(min_length=1)
    components: list[str] = []
    exclusions: list[str] = []


class Contract(_Model):
    schema_path: str = Field(alias="schema", min_length=1)
    required: list[str] = []
    artifact_types: list[str] = []


class Dependency(_Model):
    id: str = Field(min_length=1)
    version: str = Field(min_length=1)


class Dependencies(_Model):
    schemas: list[Dependency] = []
    domain_packages: list[Dependency] = []
    skills: list[Dependency] = []
    services: list[Dependency] = []


class Tools(_Model):
    allowed: list[str] = []
    prohibited: list[str] = []


class Permissions(_Model):
    requested: list[str] = []
    destructive: bool
    external_network: bool


class Procedure(_Model):
    entrypoint: str = Field(min_length=1)
    stop_on: list[str] = []


class Verification(_Model):
    required: list[str] = Field(min_length=1)


class Tests(_Model):
    directory: str
    required_categories: list[str] = []


class Compatibility(_Model):
    minimum_platform_version: str = Field(pattern=rf"^{_SEMVER}$")


class Governance(_Model):
    approval_required: bool
    approver_role: str = Field(min_length=1)
    effective_date: str | None = None


class Manifest(_Model):
    """``manifest.yaml``. ``name`` and ``description`` live only in the SKILL.md frontmatter (Appendix C.5)."""

    skill_id: str = Field(pattern=rf"^{_SKILL_ID.pattern}$")
    display_name: str = Field(min_length=1)
    version: str = Field(pattern=rf"^{_SEMVER}$")
    status: SkillStatus
    owner: Owner
    scope: Scope
    triggers: list[str] = Field(min_length=1)
    inputs: Contract
    outputs: Contract
    dependencies: Dependencies
    tools: Tools
    permissions: Permissions
    procedure: Procedure
    verification: Verification
    tests: Tests
    limitations: list[str] = []
    compatibility: Compatibility
    governance: Governance


class SkillPackage(_Model):
    """A validated skill package. ``instructions`` is the SKILL.md body without its frontmatter."""

    directory: Path
    name: str
    description: str
    manifest: Manifest
    instructions: str
    input_schema: dict[str, Any]
    output_schema: dict[str, Any]
    package_hash: str

    @property
    def skill_id(self) -> str:
        return self.manifest.skill_id

    @property
    def version(self) -> str:
        return self.manifest.version


def package_files(directory: Path) -> list[Path]:
    """The files that make up the package for hashing, sorted by relative POSIX path."""
    files = []
    for path in directory.rglob("*"):
        rel = path.relative_to(directory)
        if (
            path.is_file()
            and rel.as_posix() not in _HASH_EXCLUDED_FILES
            and not _HASH_EXCLUDED_DIRS.intersection(rel.parts)
            and path.suffix not in _HASH_EXCLUDED_SUFFIXES
        ):
            files.append(path)
    return sorted(files, key=lambda p: p.relative_to(directory).as_posix())


def package_hash(directory: Path) -> str:
    """Canonical SHA-256 of a package (Appendix C.5). Per file, in path order: its relative POSIX path, NUL, the length
    of its normalized content as decimal ASCII, NUL, and the content with CRLF and CR normalized to LF."""
    digest = hashlib.sha256()
    for path in package_files(directory):
        content = path.read_bytes().replace(b"\r\n", b"\n").replace(b"\r", b"\n")
        digest.update(path.relative_to(directory).as_posix().encode() + b"\0")
        digest.update(str(len(content)).encode() + b"\0" + content)
    return digest.hexdigest()


def _frontmatter(text: str) -> tuple[dict[str, Any], str]:
    text = text.replace("\r\n", "\n")
    m = re.match(r"---\n(.*?)\n---\n?", text, re.DOTALL)
    if m is None:
        raise SkillPackageError("SKILL.md: no YAML frontmatter between '---' lines")
    data = yaml.safe_load(m[1])
    if not isinstance(data, dict):
        raise SkillPackageError("SKILL.md: the frontmatter is not a mapping")
    return data, text[m.end() :]


def _json_schema(directory: Path, relative: str, errors: list[str]) -> dict[str, Any]:
    try:
        schema = json.loads((directory / relative).read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(schema)
    except FileNotFoundError:
        errors.append(f"schema {relative} does not exist")
        return {}
    except (json.JSONDecodeError, SchemaError) as e:
        errors.append(f"schema {relative} is not a valid JSON Schema: {str(e).splitlines()[0]}")
        return {}
    if not isinstance(schema, dict):
        errors.append(f"schema {relative} is not an object")
        return {}
    return schema


def load_skill(directory: Path) -> SkillPackage:
    """Load and validate the package in ``skills/<namespace>/<name>/``."""
    directory = directory.resolve()
    try:
        front, body = _frontmatter((directory / "SKILL.md").read_text(encoding="utf-8"))
        raw_manifest = yaml.safe_load((directory / "manifest.yaml").read_text(encoding="utf-8"))
    except FileNotFoundError as e:
        raise SkillPackageError(f"{directory}: {Path(str(e.filename)).name} is missing") from e
    try:
        manifest = Manifest.model_validate(raw_manifest)
    except ValidationError as e:
        problems = "; ".join(f"{'.'.join(map(str, err['loc']))}: {err['msg']}" for err in e.errors())
        raise SkillPackageError(f"{directory}: manifest.yaml: {problems}") from e

    errors: list[str] = []
    name, description = front.get("name"), front.get("description")
    if extra := sorted(set(front) - _FRONTMATTER_KEYS):
        errors.append(f"SKILL.md frontmatter: unexpected keys {extra}")
    if not isinstance(name, str) or not re.fullmatch(NAME, name):
        errors.append(f"SKILL.md frontmatter: name {name!r} must use only a-z, 0-9 and single hyphens")
    if not isinstance(description, str) or not description.strip():
        errors.append("SKILL.md frontmatter: description is missing")
    id_match = _SKILL_ID.fullmatch(manifest.skill_id)
    assert id_match is not None  # guaranteed by the manifest pattern
    if not (name == id_match["name"] == directory.name):
        errors.append(
            f"names disagree: frontmatter {name!r}, skill_id {manifest.skill_id!r}, directory {directory.name!r}"
        )
    if id_match["namespace"] != directory.parent.name:
        errors.append(f"namespace {id_match['namespace']!r} does not match the directory {directory.parent.name!r}")
    if manifest.procedure.entrypoint != "SKILL.md":
        errors.append(f"procedure.entrypoint must be SKILL.md, not {manifest.procedure.entrypoint!r}")
    identifiers = manifest.tools.allowed + manifest.tools.prohibited + manifest.permissions.requested
    if unknown := sorted(set(identifiers) - VOCABULARY):
        errors.append(f"tool or permission identifiers not in the platform vocabulary: {', '.join(unknown)}")
    if overlap := sorted(set(manifest.tools.allowed) & set(manifest.tools.prohibited)):
        errors.append(f"tools both allowed and prohibited: {', '.join(overlap)}")
    if (directory / "scripts").exists():
        errors.append("scripts/ is not allowed until the sandbox exists (Appendix C.5)")
    input_schema = _json_schema(directory, manifest.inputs.schema_path, errors)
    output_schema = _json_schema(directory, manifest.outputs.schema_path, errors)
    if errors or not isinstance(name, str) or not isinstance(description, str):
        raise SkillPackageError(f"{directory}: " + "; ".join(errors))

    return SkillPackage(
        directory=directory,
        name=name,
        description=" ".join(description.split()),
        manifest=manifest,
        instructions=body.strip(),
        input_schema=input_schema,
        output_schema=output_schema,
        package_hash=package_hash(directory),
    )
