"""Results of deterministic engineering checks (v4 §11.1, §11.3)."""

from enum import StrEnum

from pydantic import BaseModel, ConfigDict


class CheckStatus(StrEnum):
    PASS = "pass"
    FAIL = "fail"
    # Passed, but against a criterion that is not yet approved (for example a placeholder value).
    PASS_UNAPPROVED = "pass_unapproved_criterion"
    # Not performed, for example the drawing checks of a build without drawings; never counted as passed.
    NOT_RUN = "not_run"


class CheckResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    status: CheckStatus
    detail: str
    source: str  # what performed the check, for example "worker", "calculation", "pdf"

    @property
    def failed(self) -> bool:
        return self.status is CheckStatus.FAIL
