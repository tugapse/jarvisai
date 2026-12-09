"""GGUF: sampling penalties and stop strings reach create_chat_completion, but only when the config sets them."""

from types import SimpleNamespace

from optional_deps import require

require("llama_cpp", "huggingface_hub")
from ai.core.llms.gguf_model import GGUFImageLLM  # noqa: E402


class FakeLlama:
    chat_handler = None

    def __init__(self):
        self.calls = []

    def tokenize(self, data):
        return list(data)

    def create_chat_completion(self, **kwargs):
        self.calls.append(kwargs)
        if kwargs.get("stream"):
            return iter([{"choices": [{"delta": {"content": "hi"}}]}])
        return {"choices": [{"message": {"content": "hi"}}], "usage": {}}


def engine(penalties):
    llm = GGUFImageLLM.__new__(GGUFImageLLM)
    llm.model_name = "qwen"
    llm.llama_model = FakeLlama()
    llm.options = {"max_new_tokens": 64, "temperature": 0.7, "presence_penalty": 1.0, "frequency_penalty": 1.0}
    llm.penalties = penalties
    llm.check_system_prompt = lambda messages: messages
    llm._update_token_metrics = lambda *a: None
    llm.trigger = lambda *a, **k: None
    import threading
    llm.stop_generation_event = threading.Event()
    llm.intercept_tools = False
    llm.token_info_count = SimpleNamespace(max_output_tokens=0, printed_tokens_count=0)
    return llm


def test_config_penalties_are_taken_out_of_the_llama_arguments():
    kwargs = {"presence_penalty": 1.5, "frequency_penalty": 0, "n_gpu_layers": -1, "repeat_penalty": None}
    assert GGUFImageLLM.config_penalties(kwargs) == {"presence_penalty": 1.5, "frequency_penalty": 0.0}
    assert kwargs == {"n_gpu_layers": -1, "repeat_penalty": None}


def test_sync_chat_passes_the_config_penalties():
    llm = engine({"presence_penalty": 1.5})
    assert llm.chat([{"role": "user", "content": "x"}], stream=False) == "hi"
    call = llm.llama_model.calls[0]
    assert call["presence_penalty"] == 1.5 and "frequency_penalty" not in call


def test_without_penalties_in_the_config_llama_defaults_apply():
    llm = engine({})
    llm.chat([{"role": "user", "content": "x"}], stream=False)
    call = llm.llama_model.calls[0]
    # ModelParams' 1.0 defaults in options must not leak into the request.
    assert not any(k in call for k in GGUFImageLLM.PENALTY_KEYS)


def test_request_options_override_the_config():
    llm = engine({"presence_penalty": 1.5, "frequency_penalty": 0.2})
    llm.chat([{"role": "user", "content": "x"}], stream=False, options={"presence_penalty": 0})
    call = llm.llama_model.calls[0]
    assert call["presence_penalty"] == 0.0 and call["frequency_penalty"] == 0.2


def test_streaming_passes_the_penalties_too():
    llm = engine({"presence_penalty": 1.5})
    assert "".join(llm.chat([{"role": "user", "content": "x"}], stream=True)) == "hi"
    assert llm.llama_model.calls[0]["presence_penalty"] == 1.5


def test_no_stop_strings_unless_the_config_sets_them():
    llm = engine({})
    assert "".join(llm.chat([{"role": "user", "content": "x"}], stream=True)) == "hi"
    llm.chat([{"role": "user", "content": "x"}], stream=False)
    assert all(call["stop"] is None for call in llm.llama_model.calls)
    llm.stop = ["###"]
    llm.chat([{"role": "user", "content": "x"}], stream=False)
    assert llm.llama_model.calls[-1]["stop"] == ["###"]
