import shutil
from pathlib import Path

import pytest

from iaiep.skills.package import SkillPackageError, load_skill, package_hash

SKILLS = Path(__file__).parents[2] / "skills"
REQUIREMENT_ANALYSIS = SKILLS / "engineering" / "requirement-analysis"


@pytest.fixture
def package(tmp_path: Path) -> Path:
    target = tmp_path / "engineering" / "requirement-analysis"
    shutil.copytree(REQUIREMENT_ANALYSIS, target)
    return target


def test_every_package_in_the_repository_is_valid() -> None:
    packages = sorted(p.parent for p in SKILLS.glob("*/*/manifest.yaml"))
    assert packages
    for directory in packages:
        skill = load_skill(directory)
        assert skill.skill_id == f"{directory.parent.name}.{directory.name}"
        assert skill.instructions.startswith("#")


def test_package_hash_follows_content_not_line_endings_or_change_notes(package: Path) -> None:
    before = package_hash(package)
    skill_md = package / "SKILL.md"
    skill_md.write_bytes(skill_md.read_bytes().replace(b"\n", b"\r\n"))
    (package / "CHANGELOG.md").write_text("edited\n")
    (package / "__pycache__").mkdir()
    (package / "__pycache__" / "x.pyc").write_bytes(b"\0")
    assert package_hash(package) == before
    skill_md.write_text(skill_md.read_text() + "\nOne more sentence.\n")
    assert package_hash(package) != before


@pytest.mark.parametrize(
    ("edit", "message"),
    [
        (lambda p: _replace(p / "SKILL.md", "name: requirement-analysis", "name: requirement_analysis"), "name"),
        (
            lambda p: _replace(p / "manifest.yaml", "engineering.requirement-analysis", "cad.requirement-analysis"),
            "namespace 'cad'",
        ),
        (
            lambda p: _replace(p / "manifest.yaml", "- source.cite\n", "- internet.search\n"),
            "not in the platform vocabulary: internet.search",
        ),
        (lambda p: _replace(p / "manifest.yaml", "\nversion: ", "\nversion: 1.0\nold_version: "), "version"),
        (lambda p: _replace(p / "manifest.yaml", "status: draft", "status: final"), "status"),
        (lambda p: (p / "schemas" / "output.schema.json").write_text("{"), "output.schema.json is not a valid"),
        (lambda p: (p / "scripts").mkdir(), "scripts/ is not allowed"),
    ],
)
def test_malformed_packages_are_rejected(package: Path, edit: object, message: str) -> None:
    assert callable(edit)
    edit(package)
    with pytest.raises(SkillPackageError, match=message):
        load_skill(package)


def _replace(path: Path, old: str, new: str) -> None:
    text = path.read_text()
    assert old in text
    path.write_text(text.replace(old, new, 1))
