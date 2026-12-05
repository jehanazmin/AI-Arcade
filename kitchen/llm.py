import os

for name, value in {"CREWAI_DISABLE_TELEMETRY": "true", "OTEL_SDK_DISABLED": "true",
                    "CREWAI_TRACING_ENABLED": "false", "CREWAI_DISABLE_TRACKING": "true"}.items():
    os.environ.setdefault(name, value)

from crewai import LLM, BaseLLM
from arcade import is_fake, llm_settings
import providers
from fake_model import fake_reply

GAME = "kitchen"
TIMEOUT_SECONDS = 60


class PracticeLLM(BaseLLM):
    def __init__(self):
        super().__init__(model="fake")

    def call(self, messages, *args, **kwargs):
        return "Thought: I now know the final answer\nFinal Answer: " + fake_reply(GAME)

    def supports_function_calling(self):
        return False

    def supports_stop_words(self):
        return False

    def get_context_window_size(self):
        return 8192


def get_llm():
    if is_fake():
        return PracticeLLM()
    model, extra = providers.crewai_settings()
    return LLM(model=model, timeout=TIMEOUT_SECONDS, **extra)


def model_name():
    return llm_settings()["LLM_MODEL"]
