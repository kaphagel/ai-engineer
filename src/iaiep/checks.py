"""Results of deterministic engineering checks (v4 §11.1, §11.3)."""

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict


class CheckStatus(StrEnum):
    """The outcome of a check (ADR-0028). Whether its criterion is approved is a separate field of the result."""

    PASS = "pass"
    FAIL = "fail"
    # Performed, but an input is missing, not from its bound source or out of date, or a precondition is not met.
    INCONCLUSIVE = "inconclusive"
    # The check does not apply to this design (for example no wall stiffeners to check).
    NOT_APPLICABLE = "not_applicable"
    # Not performed, for example the drawing checks of a build without drawings; never counted as passed.
    NOT_RUN = "not_run"


class CheckResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    status: CheckStatus
    detail: str
    source: str  # what performed the check, for example "worker", "calculation", "pdf"
    # Whether the criterion (limit, rule, method, policy) is approved: None when the check has no criterion that
    # needs approval (for example "the model matches the plan"), False for a placeholder or not yet approved one.
    criterion_approved: bool | None = None
    # A failed warning never fails the design, but is always listed in the summary (ADR-0028).
    severity: Literal["error", "warning"] = "error"

    @property
    def failed(self) -> bool:
        return self.status is CheckStatus.FAIL and self.severity == "error"

    @property
    def warned(self) -> bool:
        return self.status is CheckStatus.FAIL and self.severity == "warning"

    @property
    def unapproved(self) -> bool:
        """Passed, but against a criterion that is not approved: never a plain pass."""
        return self.status is CheckStatus.PASS and self.criterion_approved is False
