import pytest

from iaiep.config import ConfigError, LLMSettings


def test_reads_settings_from_environment() -> None:
    settings = LLMSettings.from_env(
        {"LLM_BASE_URL": "http://llm:11434/v1", "LLM_MODEL": "qwen3:30b-a3b", "LLM_API_KEY": "secret"}
    )
    assert settings == LLMSettings("http://llm:11434/v1", "qwen3:30b-a3b", "secret")


def test_missing_variables_are_named() -> None:
    with pytest.raises(ConfigError, match="LLM_BASE_URL, LLM_MODEL"):
        LLMSettings.from_env({"LLM_MODEL": "  "})


def test_api_key_is_optional_and_never_shown() -> None:
    settings = LLMSettings.from_env({"LLM_BASE_URL": "http://llm/v1", "LLM_MODEL": "m"})
    assert settings.api_key == "not-set"
    assert "secret" not in repr(LLMSettings("u", "m", "secret"))


def test_model_route_classification_and_context() -> None:
    env = {"LLM_BASE_URL": "http://llm/v1", "LLM_MODEL": "m"}
    default = LLMSettings.from_env(env)
    assert (default.permits("public"), default.permits("internal")) == (True, False)
    route = LLMSettings.from_env(env | {"LLM_ROUTE_CLASSIFICATION": "confidential", "LLM_CONTEXT_TOKENS": "16384"})
    assert (route.permits("confidential"), route.permits("restricted"), route.context_tokens) == (True, False, 16384)
    with pytest.raises(ConfigError, match="LLM_ROUTE_CLASSIFICATION"):
        LLMSettings.from_env(env | {"LLM_ROUTE_CLASSIFICATION": "restricted"})


def test_output_limit_is_configurable_and_validated() -> None:
    env = {"LLM_BASE_URL": "http://llm/v1", "LLM_MODEL": "m"}
    assert LLMSettings.from_env(env).max_output_tokens == 8000
    assert LLMSettings.from_env(env | {"LLM_MAX_OUTPUT_TOKENS": "16000"}).max_output_tokens == 16000
    with pytest.raises(ConfigError, match="LLM_MAX_OUTPUT_TOKENS"):
        LLMSettings.from_env(env | {"LLM_MAX_OUTPUT_TOKENS": "lots"})
