"""
chat(stream=False) must return the text itself, not an empty generator.

A chat() that has ``yield`` in its streaming branch is a generator function as a
whole, so ``return text`` in the other branch is lost; the server's non-streaming
endpoint then joined an empty generator and answered with "content": "".
"""

import importlib
import sys
import threading
import types
from unittest.mock import MagicMock

import pytest

from optional_deps import needs

# llama_cpp and ollama are faked below; the modules' other imports must be installed.
needs_gguf = needs("huggingface_hub")
needs_ollama = needs("tqdm")


@pytest.fixture
def gguf_module(monkeypatch):
    fake = types.ModuleType("llama_cpp")
    fake.Llama = MagicMock()
    fake.llama_log_set = lambda *a, **k: None
    monkeypatch.setitem(sys.modules, "llama_cpp", fake)
    monkeypatch.delitem(sys.modules, "ai.core.llms.gguf_model", raising=False)
    return importlib.import_module("ai.core.llms.gguf_model")


@pytest.fixture
def ollama_module(monkeypatch):
    fake = types.ModuleType("ollama")
    fake.Client = MagicMock()
    monkeypatch.setitem(sys.modules, "ollama", fake)
    monkeypatch.delitem(sys.modules, "ai.core.llms.ollama_model", raising=False)
    return importlib.import_module("ai.core.llms.ollama_model")


def bare(cls, **attrs):
    """An instance without running __init__ (which would load a real model)."""
    obj = cls.__new__(cls)
    obj.stop_generation_event = threading.Event()
    obj.options = {}
    obj.check_system_prompt = lambda messages: messages
    obj.trigger = lambda *a, **k: None
    for key, value in attrs.items():
        setattr(obj, key, value)
    return obj


MESSAGES = [{"role": "user", "content": "hi"}]


@needs_gguf
class TestGGUF:
    def make(self, gguf_module, llama):
        model = bare(gguf_module.GGUFImageLLM, llama_model=llama)
        model._update_token_metrics = lambda *a, **k: None
        return model

    def test_non_stream_returns_text(self, gguf_module):
        llama = MagicMock()
        llama.tokenize.return_value = [1, 2]
        llama.create_chat_completion.return_value = {"choices": [{"message": {"content": "olá mundo"}}], "usage": {}}
        result = self.make(gguf_module, llama).chat(MESSAGES, stream=False)
        assert result == "olá mundo"

    def test_stream_returns_a_token_generator(self, gguf_module):
        model = self.make(gguf_module, MagicMock(tokenize=MagicMock(return_value=[1])))

        def fake_thread(messages, options, q):
            for token in ("a", "b"):
                q.put(token)
            q.put(None)

        model._generate_in_thread = fake_thread
        assert list(model.chat(MESSAGES, stream=True)) == ["a", "b"]

    def test_model_not_loaded(self, gguf_module):
        model = self.make(gguf_module, None)
        assert model.chat(MESSAGES, stream=False) == "Model not loaded."
        assert list(model.chat(MESSAGES, stream=True)) == ["Model not loaded."]


@needs_ollama
class TestOllama:
    def test_non_stream_returns_text(self, ollama_module):
        client = MagicMock()
        client.chat.return_value = {"message": {"content": "olá"}}
        model = bare(ollama_module.OllamaModel, model=client, model_name="m", keep_alive=False)
        assert model.chat(MESSAGES, stream=False) == "olá"

    def test_stream_returns_a_token_generator(self, ollama_module):
        client = MagicMock()
        client.chat.return_value = iter([{"message": {"content": "a"}}, {"message": {"content": "b"}}])
        model = bare(ollama_module.OllamaModel, model=client, model_name="m", keep_alive=False)
        assert list(model.chat(MESSAGES, stream=True)) == ["a", "b"]


@needs_gguf
class TestGGUFUnload:
    """unload() must work whether or not the model ever streamed, and more than once."""

    def make(self, gguf_module):
        llama = MagicMock()
        model = bare(gguf_module.GGUFImageLLM, llama_model=llama, model_name="m", _generation_thread=None)
        return model, llama

    def test_unload_before_any_generation(self, gguf_module):
        # Was: AttributeError 'NoneType' object has no attribute 'is_alive', model kept in memory.
        model, llama = self.make(gguf_module)
        model.unload()
        assert model.llama_model is None
        llama.close.assert_called_once()

    def test_unload_twice_and_chat_after(self, gguf_module):
        model, llama = self.make(gguf_module)
        model.unload()
        model.unload()
        llama.close.assert_called_once()
        assert model.chat(MESSAGES, stream=False) == "Model not loaded."

    def test_unload_stops_a_running_stream(self, gguf_module):
        model, llama = self.make(gguf_module)
        started, released = threading.Event(), threading.Event()

        def generate():
            started.set()
            model.stop_generation_event.wait(5)
            released.set()

        model._generation_thread = threading.Thread(target=generate)
        model._generation_thread.start()
        started.wait(5)
        model.unload()
        assert released.is_set() and model._generation_thread is None and model.llama_model is None
        assert not model.stop_generation_event.is_set()
