"""Model specs: which provider a `--model` string selects, and where its key comes from.

No test here contacts a model service.
"""

import os

import pytest

from agents590.model_providers import (
    ANTHROPIC_BASE_URL,
    AnthropicSettings,
    ChatCompletionsSettings,
    provider_for_model,
)
from agents590.provider import UNCOpenAISettings

KEY_VARS = (
    "OPENAI_",
    "AZURE_OPENAI_",
    "ANTHROPIC_",
    "OPENROUTER_",
    "GROQ_",
    "TOGETHER_",
    "OLLAMA_",
    "LOCAL_OPENAI_",
)


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in list(os.environ):
        if name.startswith(KEY_VARS):
            monkeypatch.delenv(name)


def test_bare_and_openai_prefixed_names_still_mean_unc(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "synthetic-unc-key")
    for spec in ("gpt-5.6-luna", "openai/gpt-5.6-luna"):
        settings = provider_for_model(spec)
        assert isinstance(settings, UNCOpenAISettings)
        assert settings.model == "gpt-5.6-luna"


def test_no_model_falls_back_to_unc_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "synthetic-unc-key")
    monkeypatch.setenv("OPENAI_MODEL", "gpt-5.6-terra")
    settings = provider_for_model(None)
    assert isinstance(settings, UNCOpenAISettings)
    assert settings.model == "gpt-5.6-terra"


def test_anthropic_spec(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "synthetic-anthropic-key")
    settings = provider_for_model("anthropic/claude-haiku-5-5")
    assert isinstance(settings, AnthropicSettings)
    assert settings.model == "claude-haiku-5-5"
    assert settings.provider == "anthropic"
    assert "synthetic-anthropic-key" not in repr(settings)


def test_anthropic_client_ignores_base_url_from_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # A stray ANTHROPIC_BASE_URL must never send the key to another host.
    monkeypatch.setenv("ANTHROPIC_API_KEY", "synthetic-anthropic-key")
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "https://example.invalid")
    client = provider_for_model("anthropic/claude-haiku-5-5").create_async_client()
    assert str(client.base_url).rstrip("/") == ANTHROPIC_BASE_URL
    assert client.max_retries == 0


@pytest.mark.parametrize(
    ("spec", "key_var", "model", "base_url"),
    [
        (
            "openrouter/qwen/qwen3-32b",
            "OPENROUTER_API_KEY",
            "qwen/qwen3-32b",
            "https://openrouter.ai/api/v1",
        ),
        (
            "groq/llama-3.3-70b-versatile",
            "GROQ_API_KEY",
            "llama-3.3-70b-versatile",
            "https://api.groq.com/openai/v1",
        ),
        (
            "together/openai/gpt-oss-20b",
            "TOGETHER_API_KEY",
            "openai/gpt-oss-20b",
            "https://api.together.xyz/v1",
        ),
    ],
)
def test_hosted_chat_specs(
    monkeypatch: pytest.MonkeyPatch, spec: str, key_var: str, model: str, base_url: str
) -> None:
    monkeypatch.setenv(key_var, "synthetic-hosted-key")
    settings = provider_for_model(spec)
    assert isinstance(settings, ChatCompletionsSettings)
    assert settings.model == model
    assert settings.base_url == base_url
    assert "synthetic-hosted-key" not in repr(settings)
    client = settings.create_async_client()
    assert str(client.base_url).rstrip("/") == base_url
    assert client.max_retries == 0


@pytest.mark.parametrize("spec", ["anthropic/claude-haiku-5-5", "groq/llama-3.1-8b-instant"])
def test_missing_key_names_the_variable_without_a_value(spec: str) -> None:
    with pytest.raises(ValueError, match="_API_KEY"):
        provider_for_model(spec)


def test_ollama_needs_no_key_and_defaults_to_localhost() -> None:
    settings = provider_for_model("ollama/llama3.1:8b")
    assert isinstance(settings, ChatCompletionsSettings)
    assert settings.model == "llama3.1:8b"
    assert settings.base_url == "http://localhost:11434/v1"
    # Ollama does not accept parallel_tool_calls, so it is not sent.
    assert settings.send_parallel_tool_calls is False


def test_ollama_base_url_can_point_at_the_docker_host(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://host.docker.internal:11434/v1")
    settings = provider_for_model("ollama/qwen3:8b")
    assert isinstance(settings, ChatCompletionsSettings)
    assert settings.base_url == "http://host.docker.internal:11434/v1"


def test_local_server_requires_a_base_url(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(ValueError, match="LOCAL_OPENAI_BASE_URL"):
        provider_for_model("local/my-model")
    monkeypatch.setenv("LOCAL_OPENAI_BASE_URL", "http://127.0.0.1:8000/v1")
    settings = provider_for_model("local/my-model")
    assert isinstance(settings, ChatCompletionsSettings)
    assert settings.base_url == "http://127.0.0.1:8000/v1"


@pytest.mark.parametrize(
    "url",
    [
        "ftp://localhost:11434/v1",
        "http://example.com/v1",  # plain http only to this machine or the Docker host
        "https://user:pw@example.com/v1",
        "not a url",
    ],
)
def test_unsafe_base_urls_are_refused(monkeypatch: pytest.MonkeyPatch, url: str) -> None:
    monkeypatch.setenv("OLLAMA_BASE_URL", url)
    with pytest.raises(ValueError, match="OLLAMA_BASE_URL"):
        provider_for_model("ollama/llama3.1:8b")


@pytest.mark.parametrize(
    "spec", ["anthropic/", "groq/", "ollama/ bad name", "openrouter/a b", "anthropic/x\ny"]
)
def test_blank_or_spaced_model_names_are_refused(
    monkeypatch: pytest.MonkeyPatch, spec: str
) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "synthetic")
    monkeypatch.setenv("GROQ_API_KEY", "synthetic")
    monkeypatch.setenv("OPENROUTER_API_KEY", "synthetic")
    with pytest.raises(ValueError, match="model name"):
        provider_for_model(spec)


def test_unknown_prefix_is_still_refused_like_before(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "synthetic-unc-key")
    with pytest.raises(ValueError, match="UNC deployment name"):
        provider_for_model("mistral/mistral-small")
