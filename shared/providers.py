"""One table of model providers, so every game can use any model by changing .env only.

    LLM_PROVIDER   one of the names in PROVIDERS below, or "fake" for the practice model
    LLM_MODEL      the provider's own model name, e.g. gpt-6-luna, claude-sonnet-4-6, gemini-3-flash, llama3.3
    LLM_API_KEY    the provider's key (not needed for ollama; optional for openai_compatible)
    LLM_BASE_URL   optional; required for openai_compatible (LM Studio, vLLM, a company gateway, ...)

Each game turns this into its own framework's model object:
    Midnight Mansion (LangChain)  -> langchain_kind()  : ChatOpenAI, ChatAnthropic or ChatGoogleGenerativeAI
    Fridge Wars      (CrewAI)     -> crewai_settings() : crewai.LLM(model="provider/model", ...)
    Quiz Showdown    (Google ADK) -> litellm_settings(): LiteLlm(model="provider/model", ...)
    eval rubric grader            -> chat_completions_url(): every provider below also speaks the OpenAI chat format
"""

PROVIDERS = {
    # name:            key needed, OpenAI-format base URL,                         LangChain class, LiteLLM/CrewAI prefix
    "openai":            (True,  "https://api.openai.com/v1",                       "openai",    "openai"),
    "anthropic":         (True,  "https://api.anthropic.com/v1",                    "anthropic", "anthropic"),
    "gemini":            (True,  "https://generativelanguage.googleapis.com/v1beta/openai", "gemini", "gemini"),
    "mistral":           (True,  "https://api.mistral.ai/v1",                       "openai",    "mistral"),
    "groq":              (True,  "https://api.groq.com/openai/v1",                  "openai",    "groq"),
    "deepseek":          (True,  "https://api.deepseek.com/v1",                     "openai",    "deepseek"),
    "openrouter":        (True,  "https://openrouter.ai/api/v1",                    "openai",    "openrouter"),
    "ollama":            (False, "http://localhost:11434/v1",                       "openai",    "ollama_chat"),
    "openai_compatible": (False, "",                                                "openai",    "openai"),
}
OLLAMA_NATIVE_URL = "http://localhost:11434"


class ProviderError(RuntimeError):
    pass


def _current():
    from arcade import llm_settings
    return llm_settings()


def resolve(settings=None):
    """Check the settings and fill in defaults. Raises ProviderError with a plain-English fix."""
    settings = dict(settings or _current())
    provider = settings.get("LLM_PROVIDER", "").strip().lower()
    model = settings.get("LLM_MODEL", "").strip()
    key = settings.get("LLM_API_KEY", "").strip()
    base = settings.get("LLM_BASE_URL", "").strip().rstrip("/")
    if provider not in PROVIDERS:
        raise ProviderError(f"LLM_PROVIDER={provider or '(empty)'} is not supported. "
                            f"Use fake or one of: {', '.join(PROVIDERS)}")
    needs_key, default_base, kind, prefix = PROVIDERS[provider]
    if not model or model == "fake":
        raise ProviderError(f"LLM_MODEL is empty. Set it to the model name from {provider} in .env")
    if needs_key and not key:
        raise ProviderError(f"LLM_PROVIDER={provider} needs LLM_API_KEY in .env")
    if provider == "openai_compatible" and not base:
        raise ProviderError("LLM_PROVIDER=openai_compatible needs LLM_BASE_URL, e.g. http://localhost:1234/v1")
    return {"provider": provider, "model": model, "api_key": key, "base_url": base,
            "openai_base_url": base or default_base, "kind": kind, "prefix": prefix}


def langchain_kind(settings=None):
    """Which LangChain class to build, and its arguments."""
    p = resolve(settings)
    if p["kind"] == "anthropic":
        return "anthropic", {"model": p["model"], "api_key": p["api_key"],
                             **({"base_url": p["base_url"]} if p["base_url"] else {})}
    if p["kind"] == "gemini":
        return "gemini", {"model": p["model"], "google_api_key": p["api_key"]}
    return "openai", {"model": p["model"], "api_key": p["api_key"] or "not-needed",
                      "base_url": p["openai_base_url"],
                      # Token counts while streaming; Mistral's API does not accept the option.
                      "stream_usage": p["provider"] != "mistral"}


def litellm_settings(settings=None):
    """model string and keyword arguments for LiteLLM (used by Google ADK's LiteLlm)."""
    p = resolve(settings)
    extra = {}
    if p["provider"] == "ollama":
        extra["api_base"] = p["base_url"].removesuffix("/v1") if p["base_url"] else OLLAMA_NATIVE_URL
    elif p["base_url"]:
        extra["api_base"] = p["base_url"]
    if p["api_key"]:
        extra["api_key"] = p["api_key"]
    return f"{p['prefix']}/{p['model']}", extra


def crewai_settings(settings=None):
    """model string and keyword arguments for crewai.LLM.

    openai, anthropic and gemini use CrewAI's own SDK integrations; the rest go through LiteLLM.
    """
    p = resolve(settings)
    prefix = "ollama" if p["provider"] == "ollama" else p["prefix"]
    extra = {}
    if p["api_key"]:
        extra["api_key"] = p["api_key"]
    if p["provider"] == "ollama":
        extra["base_url"] = p["base_url"].removesuffix("/v1") if p["base_url"] else OLLAMA_NATIVE_URL
    elif p["provider"] == "openrouter":
        extra["base_url"] = p["openai_base_url"]
    elif p["base_url"]:
        extra["base_url"] = p["base_url"]
    return f"{prefix}/{p['model']}", extra


def chat_completions_url(settings=None):
    p = resolve(settings)
    return f"{p['openai_base_url']}/chat/completions", p["api_key"], p["model"]


def describe(settings=None):
    """Safe to log or show: provider and model, never the key."""
    try:
        p = resolve(settings)
        return f"{p['provider']}/{p['model']}"
    except ProviderError:
        return "not configured"
