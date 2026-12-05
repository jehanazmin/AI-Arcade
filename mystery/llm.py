import itertools
import time
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from arcade import is_fake, llm_settings
import providers
import guard
from fake_model import fake_reply
from recorder import record
import tracing

GAME = "mystery"
TIMEOUT_SECONDS = guard.MODEL_TIMEOUT_SECONDS
MAX_OUTPUT_TOKENS = 300

_model = None


def get_llm():
    global _model
    if _model is None:
        if is_fake():
            _model = GenericFakeChatModel(messages=itertools.cycle([AIMessage(content=fake_reply(GAME))]))
        else:
            _model = build_model()
    return _model


def build_model():
    """Any provider in shared/providers.py, through LangChain's own class for it."""
    kind, args = providers.langchain_kind()
    try:
        if kind == "anthropic":
            from langchain_anthropic import ChatAnthropic
            return ChatAnthropic(**args, timeout=TIMEOUT_SECONDS, max_retries=1, max_tokens=MAX_OUTPUT_TOKENS)
        if kind == "gemini":
            from langchain_google_genai import ChatGoogleGenerativeAI
            return ChatGoogleGenerativeAI(**args, timeout=TIMEOUT_SECONDS, max_retries=1,
                                          max_output_tokens=MAX_OUTPUT_TOKENS)
        from langchain_openai import ChatOpenAI
        return ChatOpenAI(**args, timeout=TIMEOUT_SECONDS, max_retries=1, max_tokens=MAX_OUTPUT_TOKENS)
    except ImportError as exc:
        raise providers.ProviderError(f"{exc.name} is not installed. Run: python -m pip install -r requirements.txt") from exc


def model_name():
    return llm_settings()["LLM_MODEL"]


def estimate_tokens(text):
    return max(1, len(text) // 4)


def ask(step, system, user):
    started = time.time()
    try:
        reply = get_llm().invoke([SystemMessage(content=system), HumanMessage(content=user)])
    except Exception as exc:
        record(GAME, step, started, 0, 0, model_name(), outcome="error")
        tracing.trace(GAME, step, system + "\n\n" + user, f"ERROR {type(exc).__name__}", 0, 0, model_name(),
                      started, time.time(), outcome="error")
        raise
    text = reply.content if isinstance(reply.content, str) else str(reply.content)
    if is_fake():
        input_tokens, output_tokens = estimate_tokens(system + user), estimate_tokens(text)
    else:
        usage = getattr(reply, "usage_metadata", None) or {}
        input_tokens = usage.get("input_tokens") or estimate_tokens(system + user)
        output_tokens = usage.get("output_tokens") or estimate_tokens(text)
    record(GAME, step, started, input_tokens, output_tokens, model_name())
    tracing.trace(GAME, step, system + "\n\n" + user, text, input_tokens, output_tokens, model_name(), started, time.time())
    return text.strip(), input_tokens + output_tokens
