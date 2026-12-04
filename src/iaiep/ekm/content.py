"""The content a record is built with: rule packages, library items, designation policies, patterns and design-basis
files, each loaded from directories (ADR-0007, ADR-0019). A domain package keeps its content in data directories and
registers them as an entry point of the group ``iaiep.content`` named after the domain (the record's ``domain``): a
mapping of ``rules``, ``library``, ``policies``, ``patterns`` and ``design_basis`` to lists of directories. The
platform's own design-basis defaults always come first. Extra directories (for example confidential company library
items or the company's design basis) are added on top."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from importlib.metadata import entry_points
from pathlib import Path
from typing import Any

from iaiep.designation import Policy, find_policies
from iaiep.ekm import design_basis
from iaiep.ekm.design_basis import DesignBasis, find_bases
from iaiep.ekm.library import LibraryItem, find_items
from iaiep.ekm.model import EkmRecord, Pattern, find_patterns
from iaiep.rules.model import RulePackage, find_packages

GROUP = "iaiep.content"
KINDS = ("rules", "library", "policies", "patterns", "design_basis")
PLATFORM_BASIS = Path(__file__).parent.parent / "data" / "design-basis"


def domain_directories(domain: str) -> dict[str, list[Path]]:
    """The content directories a domain package registered (empty if none)."""
    found = [ep for ep in entry_points(group=GROUP) if ep.name == domain]
    dirs: Mapping[str, Iterable[Path]] = found[0].load() if found else {}
    return {kind: [Path(d) for d in dirs.get(kind, [])] for kind in KINDS}


@dataclass(frozen=True)
class Content:
    packages: dict[str, RulePackage]
    library: dict[str, LibraryItem]
    policies: dict[str, Policy]
    patterns: dict[str, Pattern]
    bases: dict[str, DesignBasis]

    @classmethod
    def load(
        cls,
        rules: Iterable[Path] = (),
        library: Iterable[Path] = (),
        policies: Iterable[Path] = (),
        patterns: Iterable[Path] = (),
        bases: Iterable[Path] = (),
    ) -> "Content":
        """Later directories add to earlier ones; an ID found again replaces the earlier entry. The platform's
        design-basis defaults are always loaded first."""
        packages: dict[str, RulePackage] = {}
        for d in rules:
            packages |= find_packages(d)
        items: dict[str, LibraryItem] = {}
        for d in library:
            items |= find_items(d)
        found_policies: dict[str, Policy] = {}
        for d in policies:
            found_policies |= find_policies(d)
        found_patterns: dict[str, Pattern] = {}
        for d in patterns:
            found_patterns |= find_patterns(d)
        found_bases: dict[str, DesignBasis] = {}
        for d in [PLATFORM_BASIS, *bases]:
            found_bases |= find_bases(d)
        return cls(packages, items, found_policies, found_patterns, found_bases)

    @classmethod
    def for_domain(cls, domain: str, extra: Mapping[str, Iterable[Path]] | None = None) -> "Content":
        """The content the domain package registered, with ``extra`` directories (by kind) added on top."""
        dirs = domain_directories(domain)
        for kind, more in (extra or {}).items():
            dirs[kind] = [*dirs[kind], *more]
        return cls.load(dirs["rules"], dirs["library"], dirs["policies"], dirs["patterns"], dirs["design_basis"])

    def compose(self, data: Mapping[str, Any]) -> EkmRecord:
        """The record of ``data``, composed with its pattern and given the design-basis values it uses."""
        return self.with_design_basis(EkmRecord.compose(data, self.patterns))

    def with_design_basis(self, ekm: EkmRecord) -> EkmRecord:
        return design_basis.apply(ekm, self.bases, self.packages)
