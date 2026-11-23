"""Runtime configuration read from environment variables.

Endpoints, models and keys are never hard-coded (spec §27.2); they come from the environment
(the Dev Container sets them from docker-compose.yml and the git-ignored .env).
"""

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Literal

type Classification = Literal["public", "internal", "confidential", "restricted"]
CLASSIFICATIONS: tuple[Classification, ...] = ("public", "internal", "confidential", "restricted")


class ConfigError(RuntimeError):
    """Required configuration is missing or invalid."""


@dataclass(frozen=True)
class LLMSettings:
    """Connection to an OpenAI-compatible model endpoint (ADR-0002, D-16)."""

    base_url: str
    model: str
    # Ollama accepts any non-empty key; cloud providers need a real one.
    api_key: str = field(repr=False)
    # Highest data classification this route is approved for (D-15, D-16). Restricted data is never sent.
    max_classification: Classification = "public"
    # Context window of the served model, if known: prompts that would not fit are refused, not truncated.
    context_tokens: int | None = None

    def permits(self, classification: Classification) -> bool:
        return classification != "restricted" and CLASSIFICATIONS.index(classification) <= CLASSIFICATIONS.index(
            self.max_classification
        )

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "LLMSettings":
        env = os.environ if env is None else env
        required = ("LLM_BASE_URL", "LLM_MODEL")
        missing = [name for name in required if not env.get(name, "").strip()]
        if missing:
            raise ConfigError(f"Missing environment variables: {', '.join(missing)}")
        classification = env.get("LLM_ROUTE_CLASSIFICATION", "").strip() or "public"
        if classification not in CLASSIFICATIONS[:3]:
            raise ConfigError(
                f"LLM_ROUTE_CLASSIFICATION must be one of public, internal, confidential, not {classification!r}"
            )
        context = env.get("LLM_CONTEXT_TOKENS", "").strip()
        if context and (not context.isdigit() or int(context) <= 0):
            raise ConfigError(f"LLM_CONTEXT_TOKENS must be a positive whole number, not {context!r}")
        return cls(
            base_url=env["LLM_BASE_URL"].strip(),
            model=env["LLM_MODEL"].strip(),
            api_key=env.get("LLM_API_KEY", "").strip() or "not-set",
            max_classification=classification,
            context_tokens=int(context) if context else None,
        )
