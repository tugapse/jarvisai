"""
Relay fallback: while the Brain Server cannot be reached, a relay answers with a local model.

The probe, the local configs and the local model are faked; JarvisAiModel is real, with its
remote call replaced, so no network and no model are used.
"""

from optional_deps import require

require("fastapi")

import json

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from ai.config import ProgramConfig, ProgramSetting
from ai.core.llms.api_retry import LLMAPIError
from ai.core.llms.base_llm import BaseModel
from ai.core.llms.jarvis import JarvisAiModel
from ai.modules.server.relay_fallback import FallbackError, RelayFallback, connect_failure


class LocalLLM:
    def __init__(self, key):
        self.key = key
        self.listeners = {}
        self.calls = []
        self.unloaded = 0
        self.supports_vision = False
        self.system_prompt = ""
        self.stop_generation_event = None

    def chat(self, messages, images=None, stream=True, options=None):
        self.calls.append(messages)
        if stream:
            return iter(["local ", "answer"])
        return "local answer"

    def unload(self):
        self.unloaded += 1


class Probe:
    def __init__(self):
        self.reason = None
        self.calls = 0

    def __call__(self):
        self.calls += 1
        return self.reason


@pytest.fixture
def config(tmp_path):
    (tmp_path / "config.json").write_text(json.dumps({"SERVER_PORT": 9999}))
    return ProgramConfig({"ROOT_DIRECTORY": str(tmp_path), "SERVER_PORT": 9999})


@pytest.fixture
def probe():
    return Probe()


@pytest.fixture
def loaded():
    return []


@pytest.fixture
def fallback(config, probe, loaded):
    def load(key):
        llm = LocalLLM(key)
        loaded.append(llm)
        return llm
    configs = [{"key": "agents/Gemma", "loadable": True}, {"key": "server-x", "loadable": False}]
    fb = RelayFallback(config, "http://brain:9999", list_configs=lambda: configs, load_model=load, probe=probe)
    yield fb
    fb.stop()


def connect_error():
    request = httpx.Request("POST", "http://brain:9999/api/v1/chat/completions")
    try:
        raise httpx.ConnectError("No route to host", request=request)
    except httpx.ConnectError as cause:
        try:
            raise LLMAPIError("Connection failed", provider="Jarvis") from cause
        except LLMAPIError as e:
            return e


class TestSettings:
    def test_off_by_default(self, fallback, probe):
        probe.reason = "down"
        assert fallback.enabled is False and fallback.relay_down() is None and probe.calls == 0

    def test_on_saves_config_json_and_matches_the_key(self, fallback, config, tmp_path):
        status = fallback.configure(enabled=True, model="AGENTS/gemma.json")
        assert status["enabled"] is True and status["model"] == "agents/Gemma"
        saved = json.loads((tmp_path / "config.json").read_text())
        assert saved == {"SERVER_PORT": 9999, "RELAY_FALLBACK_ENABLED": True, "RELAY_FALLBACK_MODEL": "agents/Gemma"}
        assert config.get(ProgramSetting.RELAY_FALLBACK_ENABLED) is True

    def test_only_local_loadable_models(self, fallback):
        with pytest.raises(FallbackError, match="Available: agents/Gemma"):
            fallback.configure(model="server-x")
        assert fallback.status()["models"] == ["agents/Gemma"]

    def test_on_needs_a_model(self, fallback):
        with pytest.raises(FallbackError, match="Choose the local model"):
            fallback.configure(enabled=True)

    def test_off_unloads_the_local_model(self, fallback, loaded):
        fallback.configure(enabled=True, model="agents/Gemma")
        fallback.local_model()
        fallback.configure(enabled=False)
        assert loaded[0].unloaded == 1 and fallback.status()["loaded"] is None


class TestLocalModel:
    def test_loaded_once_and_unloaded_when_idle(self, fallback, loaded, monkeypatch):
        clock = [0.0]
        monkeypatch.setattr(fallback, "_clock", lambda: clock[0])
        fallback.configure(enabled=True, model="agents/Gemma")
        assert fallback.local_model() is fallback.local_model() and len(loaded) == 1
        clock[0] += 30
        assert fallback.unload_if_idle(60) is None
        clock[0] += 31
        assert fallback.unload_if_idle(60) == "agents/Gemma" and loaded[0].unloaded == 1


@pytest.fixture
def model(fallback):
    llm = JarvisAiModel("m", "sys", base_url="http://brain:9999", server_model="m")
    llm.fallback = fallback
    llm.remote_calls = []

    def remote(messages, images=[], stream=True, options={}):
        llm.remote_calls.append(messages)
        if llm.remote_error is not None:
            if stream:
                def failing():
                    yield from llm.remote_prefix
                    raise llm.remote_error
                return failing()
            raise llm.remote_error
        return iter(["remote"]) if stream else "remote"

    llm.remote_error = None
    llm.remote_prefix = []
    llm._chat_remote = remote
    return llm


class TestJarvisModel:
    def test_no_fallback_always_relays(self, model, probe):
        model.fallback = None
        assert "".join(model.chat([{"role": "user", "content": "hi"}])) == "remote" and probe.calls == 0

    def test_off_relays_even_when_down(self, model, probe):
        probe.reason = "ConnectError"
        assert model.chat([{"role": "user", "content": "hi"}], stream=False) == "remote"

    def test_down_answers_locally(self, model, fallback, probe, loaded):
        fallback.configure(enabled=True, model="agents/Gemma")
        probe.reason = "ConnectError: No route to host"
        tokens = []
        model.add_event("token", tokens.append)
        assert "".join(model.chat([{"role": "user", "content": "hi"}])) == "local answer"
        assert model.remote_calls == [] and loaded[0].listeners is model.listeners
        status = fallback.status()
        assert status["calls"] == 1 and status["last"]["reason"] == "ConnectError: No route to host"

    def test_back_up_relays_again(self, model, fallback, probe):
        fallback.configure(enabled=True, model="agents/Gemma")
        probe.reason = "down"
        assert model.chat([{"role": "user", "content": "a"}], stream=False) == "local answer"
        probe.reason = None
        assert model.chat([{"role": "user", "content": "b"}], stream=False) == "remote"

    def test_connect_error_before_output_answers_locally(self, model, fallback, loaded):
        fallback.configure(enabled=True, model="agents/Gemma")
        model.remote_error = connect_error()
        assert model.chat([{"role": "user", "content": "hi"}], stream=False) == "local answer"
        assert "".join(model.chat([{"role": "user", "content": "hi"}])) == "local answer"
        assert all(m[0]["role"] == "user" for m in loaded[0].calls)  # the messages as sent, no system added

    def test_error_after_output_is_not_replayed(self, model, fallback):
        fallback.configure(enabled=True, model="agents/Gemma")
        error = connect_error()
        error.partial = True
        model.remote_error, model.remote_prefix = error, ["half"]
        with pytest.raises(LLMAPIError):
            "".join(model.chat([{"role": "user", "content": "hi"}]))

    def test_slow_server_is_not_down(self, model, fallback):
        fallback.configure(enabled=True, model="agents/Gemma")
        try:
            raise httpx.ReadTimeout("slow")
        except httpx.ReadTimeout as cause:
            model.remote_error = LLMAPIError("timeout")
            model.remote_error.__cause__ = cause
        with pytest.raises(LLMAPIError):
            model.chat([{"role": "user", "content": "hi"}], stream=False)

    def test_images_need_a_vision_model(self, model, fallback, probe):
        fallback.configure(enabled=True, model="agents/Gemma")
        probe.reason = "down"
        with pytest.raises(LLMAPIError, match="cannot read images"):
            model.chat([{"role": "user", "content": "hi"}], images=["data:image/png;base64,x"], stream=False)

    def test_load_failure_is_an_api_error(self, model, fallback, probe, monkeypatch):
        fallback.configure(enabled=True, model="agents/Gemma")
        probe.reason = "down"
        monkeypatch.setattr(fallback, "_load_model", lambda key: (_ for _ in ()).throw(RuntimeError("no memory")))
        with pytest.raises(LLMAPIError, match="failed to load: no memory"):
            model.chat([{"role": "user", "content": "hi"}], stream=False)


def test_connect_failure_classification():
    assert connect_failure(connect_error())
    assert not connect_failure(LLMAPIError("x", status=503))
    assert connect_failure(LLMAPIError("x", status=502))


def test_hub_lists_the_fallback_model_while_the_brain_is_down(config, monkeypatch):
    from ai.modules.server.brain_hub import BrainHub
    hub = BrainHub(config, relay_url="http://brain:9999")
    monkeypatch.setattr(hub, "_relay_get", lambda *a, **k: (_ for _ in ()).throw(httpx.ConnectError("down")))
    assert hub.list_available_models() == []
    config.set(ProgramSetting.RELAY_FALLBACK_ENABLED, True)
    config.set(ProgramSetting.RELAY_FALLBACK_MODEL, "agents/Gemma")
    hub._relay_cache = None
    assert hub.list_available_models() == ["agents/gemma"]


class TestRouter:
    @pytest.fixture
    def client(self, fallback):
        from types import SimpleNamespace
        from ai.modules.server.routers.auth import require_device
        from ai.modules.server.routers.brain import router
        app = FastAPI()
        app.include_router(router)
        app.state.brain_hub = SimpleNamespace(fallback=fallback, relay_url="http://brain:9999")
        app.dependency_overrides[require_device] = lambda: {"device_id": "test"}
        return TestClient(app)

    def test_get_and_put(self, client):
        assert client.get("/api/v1/brain/fallback").json()["enabled"] is False
        body = client.put("/api/v1/brain/fallback", json={"enabled": True, "model": "agents/gemma"}).json()
        assert body["enabled"] is True and body["model"] == "agents/Gemma"
        assert client.put("/api/v1/brain/fallback", json={"enabled": False}).json()["enabled"] is False

    def test_bad_model_is_400(self, client):
        response = client.put("/api/v1/brain/fallback", json={"model": "nope"})
        assert response.status_code == 400 and "nope" in response.json()["detail"]

    def test_not_a_relay_is_409(self, client):
        client.app.state.brain_hub.fallback = None
        assert client.get("/api/v1/brain/fallback").status_code == 409


# --- notices, context, CLI configs, embeddings -------------------------------------------

from ai.modules.server.relay_fallback import fallback_notices, fit_messages, notice_text


class TestFitMessages:
    def test_fits_already(self):
        msgs = [{"role": "system", "content": "s"}, {"role": "user", "content": "hi"}]
        assert fit_messages(msgs, 100, lambda m: len(m)) == (msgs, 0)

    def test_drops_the_oldest_and_keeps_system_and_last(self):
        msgs = [{"role": "system", "content": "s"}] + [{"role": "user", "content": str(i)} for i in range(5)]
        kept, dropped = fit_messages(msgs, 3, lambda m: len(m))
        assert dropped == 3 and [m["content"] for m in kept] == ["s", "3", "4"]

    def test_a_long_last_message_keeps_its_end(self):
        msgs = [{"role": "user", "content": "a" * 400 + "END"}]
        kept, _ = fit_messages(msgs, 10)
        assert kept[0]["content"].endswith("END") and len(kept[0]["content"]) < 403


class ContextLLM(LocalLLM):
    def __init__(self, key):
        super().__init__(key)
        from ai.core.llms.base_llm import TokenCountInfo
        self.token_info_count = TokenCountInfo()
        self.token_info_count.max_context_window = 10
        self.options = {"max_new_tokens": 4}

    def get_message_tokens(self, messages):
        return len(messages)


def test_notice_reaches_the_listener_and_history_fits(model, fallback, probe, monkeypatch):
    monkeypatch.setattr(fallback, "_load_model", lambda key: ContextLLM(key))
    fallback.configure(enabled=True, model="agents/Gemma")
    probe.reason = "ConnectError"
    heard = []
    msgs = [{"role": "system", "content": "s"}] + [{"role": "user", "content": str(i)} for i in range(10)]
    with fallback_notices(heard.append):
        assert model.chat(msgs, stream=False) == "local answer"
    assert fallback.llm.calls[0] == msgs[:1] + msgs[-5:]  # 10-token window - 4 for the answer = 6 messages
    assert heard[0]["model"] == "agents/Gemma" and heard[0]["trimmed"] == 5
    assert "unreachable" in notice_text(heard[0]) and "oldest 5" in notice_text(heard[0])


def test_cli_config_with_fallback_model(monkeypatch):
    llm = JarvisAiModel("m", base_url="http://server-x:9999", fallback_model="agents/gemma")
    assert llm.fallback is not None and llm.fallback.enabled and llm.fallback.model == "agents/gemma"
    assert JarvisAiModel("m", base_url="http://server-x:9999").fallback is None


def test_server_notice_in_the_stream_is_passed_on(monkeypatch):
    llm = JarvisAiModel("m", base_url="http://server-x:9999")
    lines = ['data: {"notice": {"model": "small", "relay": "http://brain:9999"}}',
             'data: {"choices": [{"delta": {"content": "hi"}}]}', "data: [DONE]"]

    class Response:
        status_code = 200
        def iter_lines(self):
            return iter(lines)
        def __enter__(self):
            return self
        def __exit__(self, *a):
            return False

    monkeypatch.setattr(httpx, "stream", lambda *a, **k: Response())
    monkeypatch.setattr(JarvisAiModel, "_raise_for_status", staticmethod(lambda r: None))
    heard = []
    with fallback_notices(heard.append):
        assert list(llm._open_stream({})) == ["hi"]
    assert heard == [{"model": "small", "relay": "http://brain:9999"}]


def test_chat_stream_sends_a_notice_event(model, fallback, probe):
    import asyncio
    from types import SimpleNamespace
    from ai.modules.server.services.chat import ChatResponseHandler
    fallback.configure(enabled=True, model="agents/Gemma")
    probe.reason = "ConnectError"
    hub = SimpleNamespace(orchestrator=SimpleNamespace(llm=model), add_history_message=lambda *a: None,
                          save_history_to_json=lambda *a: None, history_file="")
    handler = ChatResponseHandler.__new__(ChatResponseHandler)
    handler.brain_hub = hub

    async def collect():
        response = await handler.stream_response([{"role": "user", "content": "hi"}])
        return [chunk async for chunk in response.body_iterator]
    events = asyncio.run(collect())
    notices = [json.loads(e[6:])["notice"] for e in events if '"notice"' in e]
    assert len(notices) == 1 and notices[0]["model"] == "agents/Gemma" and "unreachable" in notices[0]["text"]
    assert any("local " in e for e in events)


def test_agent_run_reports_the_fallback_once_a_minute(monkeypatch):
    from ai.modules.server.services import agent_runs
    events = []
    run = type("Run", (), {"put": lambda self, e: events.append(e)})()
    report = agent_runs._fallback_reporter(run)
    clock = [0.0]
    monkeypatch.setattr(agent_runs.time, "monotonic", lambda: clock[0])
    notice = {"relay": "http://brain:9999", "model": "small"}
    report(notice)
    report(notice)
    clock[0] += 61
    report(notice)
    assert len(events) == 2 and events[0]["type"] == "info" and events[0]["data"]["relay_fallback"] == notice


class TestEmbeddings:
    @pytest.fixture
    def provider(self, monkeypatch):
        from ai.modules.vector_memory import vector_memory as vm
        current = ProgramConfig({})
        monkeypatch.setattr(ProgramConfig, "_current", current)
        monkeypatch.setattr(vm, "_EMBEDDERS", {})

        class Local(vm.EmbeddingProvider):
            def embed(self, text):
                return [1.0]
        monkeypatch.setattr(vm, "SentenceTransformerEmbeddingProvider", lambda name: Local())

        def down(*a, **k):
            raise httpx.ConnectError("No route to host")
        monkeypatch.setattr(httpx, "post", down)
        return current, vm.RemoteEmbeddingProvider("http://brain:9999")

    def test_down_without_fallback_fails(self, provider):
        _, remote = provider
        with pytest.raises(RuntimeError, match="unreachable"):
            remote.embed("x")

    def test_down_with_fallback_embeds_here(self, provider):
        current, remote = provider
        current.set(ProgramSetting.RELAY_FALLBACK_ENABLED, True)
        assert remote.embed_many(["a", "b"]) == [[1.0], [1.0]]
