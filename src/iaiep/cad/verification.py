"""Domain verification for ``iaiep-build`` (v4 §11.1; ADR-0007).

The general checks know no equipment. A domain package may add checks for the records composed from one of its
patterns, for example key values calculated independently of the rule files, values measured on the model for the
rule constraints, and a comparison with an issued reference design. It registers a verifier as an entry point of
the group ``iaiep.verification`` named after the pattern ID; ``iaiep-build`` runs it after the CAD worker.
"""

from dataclasses import dataclass, field
from importlib.metadata import entry_points
from pathlib import Path
from typing import Any, Protocol

from iaiep.checks import CheckResult
from iaiep.ekm.model import EkmRecord

GROUP = "iaiep.verification"


@dataclass
class DomainVerification:
    measured: dict[str, float] = field(default_factory=dict)  # values measured on the model, for the rule checks
    checks: list[CheckResult] = field(default_factory=list)
    report: dict[str, Any] = field(default_factory=dict)  # added to report.json under "domain"
    markdown: list[str] = field(default_factory=list)  # added to report.md


class Verifier(Protocol):
    def __call__(self, ekm: EkmRecord, result: dict[str, Any], reference: Path | None) -> DomainVerification:
        """``result`` is the CAD worker's result (it may report failure); ``reference`` an issued design to
        compare with, if given."""
        ...


def verifier_for(ekm: EkmRecord) -> Verifier | None:
    """The verifier registered for the pattern the record was composed from, if any."""
    if ekm.based_on is None:
        return None
    pattern = ekm.based_on.split("@")[0]
    found = [ep for ep in entry_points(group=GROUP) if ep.name == pattern]
    return found[0].load() if found else None
