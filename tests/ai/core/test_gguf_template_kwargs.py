"""GGUF: chat_template_kwargs / enable_thinking reach the chat template on every request."""

from types import SimpleNamespace

from optional_deps import require

require("llama_cpp", "huggingface_hub")
from ai.core.llms.gguf_model import GGUFImageLLM  # noqa: E402


def engine(chat_handler=None, handlers=None):
    llm = GGUFImageLLM.__new__(GGUFImageLLM)
    llm.model_name = "qwen"
    llm.llama_model = SimpleNamespace(chat_handler=chat_handler, _chat_handlers=handlers or {})
    return llm


class Recorder:
    def __init__(self):
        self.calls = []

    def __call__(self, **kwargs):
        self.calls.append(kwargs)
        return "ok"


def test_template_kwargs_are_taken_out_of_the_llama_arguments():
    kwargs = {"enable_thinking": False, "chat_template_kwargs": {"foo": 1}, "n_gpu_layers": -1}
    assert GGUFImageLLM.template_kwargs(kwargs) == {"foo": 1, "enable_thinking": False}
    assert kwargs == {"n_gpu_layers": -1}


def test_chat_template_kwargs_win_over_enable_thinking():
    kwargs = {"enable_thinking": True, "chat_template_kwargs": {"enable_thinking": False}}
    assert GGUFImageLLM.template_kwargs(kwargs) == {"enable_thinking": False}


def test_no_template_settings_means_nothing_changes():
    template = Recorder()
    llm = engine(handlers={"chat_template.default": template})
    llm._apply_template_kwargs(GGUFImageLLM.template_kwargs({"n_ctx": 4096}))
    assert llm.llama_model.chat_handler is None


def test_the_models_template_handler_gets_the_variables():
    template = Recorder()
    llm = engine(handlers={"chat_template.default": template})
    llm._apply_template_kwargs({"enable_thinking": False})
    llm.llama_model.chat_handler(messages=[], temperature=0.7)
    assert template.calls == [{"enable_thinking": False, "messages": [], "temperature": 0.7}]


def test_a_vision_handler_is_wrapped_instead():
    vision, template = Recorder(), Recorder()
    llm = engine(chat_handler=vision, handlers={"chat_template.default": template})
    llm._apply_template_kwargs({"enable_thinking": True})
    llm.llama_model.chat_handler(messages=[])
    assert vision.calls == [{"enable_thinking": True, "messages": []}] and template.calls == []


def test_without_a_template_it_warns_and_leaves_the_model_alone(monkeypatch):
    lines = []
    monkeypatch.setattr("ai.core.llms.gguf_model.func.out", lambda msg="", *a, **k: lines.append(msg))
    llm = engine()
    llm._apply_template_kwargs({"enable_thinking": False})
    assert llm.llama_model.chat_handler is None and "no chat template" in lines[0]
