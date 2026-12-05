import time
from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_response import LlmResponse
from google.genai import types
from arcade import is_fake, llm_settings
import providers
import guard
from fake_model import fake_reply
from recorder import record
import tracing

GAME = "quiz"
TIMEOUT_SECONDS = guard.MODEL_TIMEOUT_SECONDS
TOKEN_KEY = "tokens_used_by_"
SEEN = []
MAX_SEEN = 500
_started = {}


def request_text(llm_request):
    pieces = []
    config = getattr(llm_request, "config", None)
    system = getattr(config, "system_instruction", None) if config else None
    if isinstance(system, str):
        pieces.append(system)
    elif system is not None:
        pieces.extend(part.text or "" for part in getattr(system, "parts", []) or [])
    for content in llm_request.contents or []:
        pieces.extend(part.text or "" for part in content.parts or [])
    return "\n".join(pieces)


class PracticeLlm(BaseLlm):
    model: str = "fake"

    async def generate_content_async(self, llm_request, stream=False):
        text = fake_reply(GAME)
        prompt = request_text(llm_request)
        yield LlmResponse(
            content=types.Content(role="model", parts=[types.Part(text=text)]),
            usage_metadata=types.GenerateContentResponseUsageMetadata(
                prompt_token_count=max(1, len(prompt) // 4),
                candidates_token_count=max(1, len(text) // 4),
                total_token_count=max(1, len(prompt) // 4) + max(1, len(text) // 4)),
        )


def get_model():
    if is_fake():
        return PracticeLlm()
    import litellm
    from google.adk.models.lite_llm import LiteLlm
    litellm.drop_params = True
    model, extra = providers.litellm_settings()
    return LiteLlm(model=model, timeout=TIMEOUT_SECONDS, **extra)


def model_name():
    return llm_settings()["LLM_MODEL"]


def before_model(callback_context, llm_request):
    _started[(callback_context.invocation_id, callback_context.agent_name)] = (time.time(), request_text(llm_request))
    if is_fake():
        SEEN.append({"agent": callback_context.agent_name, "text": request_text(llm_request)})
        del SEEN[:-MAX_SEEN]
    return None


def after_model(callback_context, llm_response):
    started, prompt = _started.pop((callback_context.invocation_id, callback_context.agent_name), (time.time(), ""))
    usage = llm_response.usage_metadata
    input_tokens = getattr(usage, "prompt_token_count", 0) or 0
    output_tokens = getattr(usage, "candidates_token_count", 0) or 0
    record(GAME, callback_context.agent_name, started, input_tokens, output_tokens,
           model_name(), outcome="error" if llm_response.error_code else "ok")
    callback_context.state[TOKEN_KEY + callback_context.agent_name] = input_tokens + output_tokens
    parts = llm_response.content.parts if llm_response.content else []
    tracing.trace(GAME, callback_context.agent_name, prompt, "".join(part.text or "" for part in parts or []),
                  input_tokens, output_tokens, model_name(), started, time.time(),
                  outcome="error" if llm_response.error_code else "ok")
    return None
