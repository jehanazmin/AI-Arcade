"""The provider table: any model by changing .env only, with clear errors when a setting is missing."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import providers  # noqa: E402


def settings(provider, model="some-model", key="k-123", base=""):
    return {"LLM_PROVIDER": provider, "LLM_MODEL": model, "LLM_API_KEY": key, "LLM_BASE_URL": base}


@pytest.mark.parametrize("provider,expected", [
    ("openai", "openai/some-model"), ("anthropic", "anthropic/some-model"), ("gemini", "gemini/some-model"),
    ("mistral", "mistral/some-model"), ("groq", "groq/some-model"), ("deepseek", "deepseek/some-model"),
    ("openrouter", "openrouter/some-model"), ("ollama", "ollama_chat/some-model"),
])
def test_litellm_model_string_for_every_provider(provider, expected):
    model, _ = providers.litellm_settings(settings(provider))
    assert model == expected


def test_crewai_uses_its_own_ollama_prefix_and_local_address():
    model, extra = providers.crewai_settings(settings("ollama", "llama3.3", key=""))
    assert model == "ollama/llama3.3"
    assert extra == {"base_url": "http://localhost:11434"}


def test_crewai_openrouter_gets_its_base_url():
    _, extra = providers.crewai_settings(settings("openrouter"))
    assert extra["base_url"] == "https://openrouter.ai/api/v1"


def test_langchain_picks_the_native_class():
    assert providers.langchain_kind(settings("anthropic"))[0] == "anthropic"
    assert providers.langchain_kind(settings("gemini"))[0] == "gemini"
    kind, args = providers.langchain_kind(settings("groq"))
    assert kind == "openai" and args["base_url"] == "https://api.groq.com/openai/v1"


def test_mistral_does_not_ask_for_stream_usage():
    assert providers.langchain_kind(settings("mistral"))[1]["stream_usage"] is False
    assert providers.langchain_kind(settings("openai"))[1]["stream_usage"] is True


def test_openai_compatible_server_uses_the_given_address():
    s = settings("openai_compatible", "qwen3", key="", base="http://localhost:1234/v1/")
    model, extra = providers.litellm_settings(s)
    assert model == "openai/qwen3" and extra == {"api_base": "http://localhost:1234/v1"}
    assert providers.chat_completions_url(s)[0] == "http://localhost:1234/v1/chat/completions"


def test_every_provider_has_a_chat_completions_url_for_the_grader():
    for name in providers.PROVIDERS:
        base = "http://localhost:1234/v1" if name == "openai_compatible" else ""
        url, _, _ = providers.chat_completions_url(settings(name, base=base))
        assert url.startswith("http") and url.endswith("/chat/completions")


@pytest.mark.parametrize("bad,message", [
    (settings("skynet"), "not supported"),
    (settings(""), "not supported"),
    (settings("openai", model=""), "LLM_MODEL"),
    (settings("anthropic", key=""), "LLM_API_KEY"),
    (settings("openai_compatible", key=""), "LLM_BASE_URL"),
])
def test_wrong_settings_give_a_plain_error(bad, message):
    with pytest.raises(providers.ProviderError, match=message):
        providers.resolve(bad)


def test_ollama_needs_no_key():
    assert providers.resolve(settings("ollama", key=""))["api_key"] == ""


def test_describe_never_shows_the_key():
    text = providers.describe(settings("openai", "gpt-6-luna", key="sk-secret-value"))
    assert text == "openai/gpt-6-luna" and "secret" not in text
