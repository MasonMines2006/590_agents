"""Pick a model provider from a model spec such as `anthropic/claude-haiku-5-5`.

| Spec prefix   | API                          | Key (environment variable)  |
|---------------|------------------------------|-----------------------------|
| (none) / openai/ | UNC Azure OpenAI Responses | OPENAI_API_KEY (provider.py)|
| anthropic/    | Anthropic Messages           | ANTHROPIC_API_KEY           |
| openrouter/   | OpenAI-compatible Chat       | OPENROUTER_API_KEY          |
| groq/         | OpenAI-compatible Chat       | GROQ_API_KEY                |
| together/     | OpenAI-compatible Chat       | TOGETHER_API_KEY            |
| ollama/       | OpenAI-compatible Chat       | none (local server)         |
| local/        | OpenAI-compatible Chat       | LOCAL_OPENAI_API_KEY (opt.) |

Anything without a known prefix keeps the old behaviour: a UNC deployment name, so
`gpt-5.6-luna` and `openai/gpt-5.6-luna` work exactly as before.

Keys are only ever read from the environment (uv --env-file / the CLI's --env-file /
Harbor's env_file), kept out of repr(), and sent only to the fixed host of their
provider. Base URLs are fixed in code except for the two local servers.
"""

import os
from dataclasses import dataclass, field
from urllib.parse import urlsplit

from anthropic import AsyncAnthropic
from openai import AsyncOpenAI

from agents590.provider import UNCOpenAISettings

ANTHROPIC_BASE_URL = "https://api.anthropic.com"

# The UNC client keeps its 30 s timeout (provider.py) so earlier runs stay comparable.
# Hosted open models and Claude with thinking can take longer than 30 s for one reply,
# and a timeout is scored as a failure, so the new providers get more room.
MODEL_CALL_TIMEOUT_SECONDS = 120.0

# Like the UNC client: no automatic retries. A 429 shows up as an error in the run, and
# the runners (run_matrix.sh, run_final.py) decide what to do with it.
MAX_RETRIES = 0

# Plain http is allowed only to this machine or, from inside a Harbor container,
# to the Docker host. Everything else must be https.
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1", "host.docker.internal"}


@dataclass(frozen=True)
class ChatEndpoint:
    """Where one OpenAI-compatible Chat Completions provider lives."""

    base_url: str
    # Environment variable with the API key; None means the server needs no key.
    key_env: str | None
    key_required: bool = True
    # Environment variable that may replace base_url (local servers only).
    base_url_env: str | None = None
    # Whether the server accepts `parallel_tool_calls` (Ollama does not).
    send_parallel_tool_calls: bool = True


CHAT_ENDPOINTS: dict[str, ChatEndpoint] = {
    "openrouter": ChatEndpoint("https://openrouter.ai/api/v1", "OPENROUTER_API_KEY"),
    "groq": ChatEndpoint("https://api.groq.com/openai/v1", "GROQ_API_KEY"),
    "together": ChatEndpoint("https://api.together.xyz/v1", "TOGETHER_API_KEY"),
    "ollama": ChatEndpoint(
        "http://localhost:11434/v1",
        None,
        key_required=False,
        base_url_env="OLLAMA_BASE_URL",
        send_parallel_tool_calls=False,
    ),
    # Any other OpenAI-compatible server you run yourself (vLLM, LM Studio, llama.cpp).
    "local": ChatEndpoint(
        "", "LOCAL_OPENAI_API_KEY", key_required=False, base_url_env="LOCAL_OPENAI_BASE_URL"
    ),
}


@dataclass(frozen=True)
class AnthropicSettings:
    """Claude through the Anthropic Messages API. The key never appears in repr()."""

    api_key: str = field(repr=False)
    model: str
    provider: str = "anthropic"

    def create_async_client(self) -> AsyncAnthropic:
        # base_url is passed explicitly so a stray ANTHROPIC_BASE_URL in the
        # environment can never send the key somewhere else.
        return AsyncAnthropic(
            api_key=self.api_key,
            base_url=ANTHROPIC_BASE_URL,
            timeout=MODEL_CALL_TIMEOUT_SECONDS,
            max_retries=MAX_RETRIES,
        )


@dataclass(frozen=True)
class ChatCompletionsSettings:
    """Any OpenAI-compatible Chat Completions endpoint (OpenRouter, Groq, Ollama, ...)."""

    provider: str
    api_key: str = field(repr=False)
    model: str
    base_url: str
    send_parallel_tool_calls: bool = True

    def create_async_client(self) -> AsyncOpenAI:
        return AsyncOpenAI(
            api_key=self.api_key,
            base_url=self.base_url,
            timeout=MODEL_CALL_TIMEOUT_SECONDS,
            max_retries=MAX_RETRIES,
        )


# Everything the agent can talk to. The agent picks its conversation type from this.
ProviderSettings = UNCOpenAISettings | AnthropicSettings | ChatCompletionsSettings

PROVIDER_PREFIXES = ("anthropic", *CHAT_ENDPOINTS)


def provider_for_model(model: str | None) -> ProviderSettings:
    """The provider settings for one run's model spec (None = the UNC default)."""
    if model is None:
        return UNCOpenAISettings.from_env()
    prefix, slash, name = model.strip().partition("/")
    if not slash or prefix not in PROVIDER_PREFIXES:
        # Unchanged path: a UNC deployment name, optionally prefixed with openai/.
        return UNCOpenAISettings.from_env(model=model)
    _check_model_name(name)
    if prefix == "anthropic":
        return AnthropicSettings(api_key=_required_key("ANTHROPIC_API_KEY"), model=name)
    return _chat_settings(prefix, name)


def _check_model_name(name: str) -> None:
    if not name or any(char.isspace() for char in name):
        raise ValueError(
            "Give a model name after the provider prefix, e.g. anthropic/claude-haiku-5-5."
        )


def _required_key(variable: str) -> str:
    """The key in *variable*. The error names the variable, never a value."""
    key = os.environ.get(variable, "").strip()
    if not key:
        raise ValueError(f"Set {variable} in the environment or .env to use this provider.")
    return key


def _chat_settings(prefix: str, name: str) -> ChatCompletionsSettings:
    endpoint = CHAT_ENDPOINTS[prefix]
    base_url = endpoint.base_url
    if endpoint.base_url_env is not None:
        base_url = os.environ.get(endpoint.base_url_env, "").strip() or base_url
        if not base_url:
            raise ValueError(f"Set {endpoint.base_url_env} to your server's /v1 URL.")
        _check_base_url(base_url, endpoint.base_url_env)
    api_key = ""
    if endpoint.key_env is not None:
        if endpoint.key_required:
            api_key = _required_key(endpoint.key_env)
        else:
            api_key = os.environ.get(endpoint.key_env, "").strip()
    return ChatCompletionsSettings(
        provider=prefix,
        # The OpenAI SDK refuses an empty key, and local servers ignore it.
        api_key=api_key or "not-needed",
        model=name,
        base_url=base_url.rstrip("/"),
        send_parallel_tool_calls=endpoint.send_parallel_tool_calls,
    )


def _check_base_url(url: str, variable: str) -> None:
    """Refuse URLs that could leak a key: credentials, odd schemes, plain http off-machine."""
    try:
        parts = urlsplit(url)
        host = (parts.hostname or "").lower()
    except ValueError:
        raise ValueError(f"{variable} must be an http(s) URL.") from None
    secure = parts.scheme == "https" or (parts.scheme == "http" and host in LOCAL_HOSTS)
    if not host or not secure or parts.username is not None or parts.password is not None:
        raise ValueError(
            f"{variable} must be an https URL, or http to localhost or host.docker.internal, "
            "without credentials."
        )
