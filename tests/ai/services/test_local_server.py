"""LocalServerFinder: a local model runs on a JARVIS server already running here when it can."""

import os

import pytest

from ai.config import ProgramConfig, ProgramSetting
from ai.services import local_server
from ai.services.local_server import (LocalServerFinder, activity_state, client_config, server_mode)
from ai.services.model_orchestrator import ModelOrchestrator

GGUF = {"model_name": "gemma4", "model_type": "gguf",
        "model_properties": {"gguf_filename": "gemma-4.gguf", "model_repo_id": "unsloth/gemma-4",
                             "n_ctx": 8192, "temperature": 0.6}}
ENDPOINT = "http://127.0.0.1:9999"


def server(activity="idle (no model)", pid="4242", mode="server", endpoint=ENDPOINT):
    return {"pid": pid, "mode": mode, "activity": activity, "endpoint": endpoint}


class Fake:
    """A server's answers to /api/health and /api/v1/model-configs; ``down`` raises like httpx."""

    def __init__(self, model=None, available=("default", "qwen"), relay=None, down=False, listing=None):
        self.health = {"status": "online", "model": model or "JARVIS", "loaded": bool(model),
                       "available": list(available), "relay": relay}
        self.listing = listing if listing is not None else [
            {"key": k, "loadable": True, "vision": k == "default", "n_ctx": 32768, "max_new_tokens": 4096}
            for k in available]
        self.down = down
        self.calls = []

    def __call__(self, endpoint, path):
        self.calls.append((endpoint, path))
        if self.down:
            raise ConnectionError("refused")
        return self.health if path == "/api/health" else self.listing


CONFIGS = {"agents/gemma4-gguf": GGUF,
           "qwen": {"model_name": "qwen", "model_type": "gguf", "model_properties": {"gguf_filename": "qwen.gguf"}}}


def finder(fake, servers=(server(),)):
    return LocalServerFinder(instances=lambda: list(servers), fetch=fake, find_config=CONFIGS.get)


# --- policy ---------------------------------------------------------------------------------

def test_same_model_loaded_and_idle_uses_it():
    route = finder(Fake(model="default"), [server("idle (default)")]).route("default.json", GGUF)
    assert route.server_model == "default" and route.on_busy is None and not route.switch
    assert route.entry["n_ctx"] == 32768


def test_same_model_file_under_another_key_uses_the_servers_key():
    route = finder(Fake(model="agents/gemma4-gguf", available=["agents/gemma4-gguf"]),
                   [server("idle (agents/gemma4-gguf)")]).route("default", GGUF)
    assert route.server_model == "agents/gemma4-gguf" and not route.switch


def test_same_model_answering_chats_is_still_used():
    route = finder(Fake(model="default"), [server("busy: 1 chat")]).route("default", GGUF)
    assert route is not None and route.server_model == "default"


def test_same_model_during_an_agent_run_loads_here():
    # The server refuses chat requests while a web agent runs (409).
    assert finder(Fake(model="default"), [server("[2/9] coder: Write tests")]).route("default", GGUF) is None
    assert finder(Fake(model="default"), [server("busy: an agent run and 1 chat")]).route("default", GGUF) is None


def test_idle_server_without_a_model_loads_ours():
    route = finder(Fake()).route("default", GGUF)
    assert route.server_model == "default" and route.on_busy == "wait" and route.switch


def test_idle_server_with_another_model_switches():
    route = finder(Fake(model="qwen"), [server("idle (qwen)")]).route("default", GGUF)
    assert route.server_model == "default" and route.on_busy == "wait" and route.switch


def test_busy_server_with_another_model_loads_here():
    assert finder(Fake(model="qwen"), [server("busy: 1 chat")]).route("default", GGUF) is None


def test_config_the_server_does_not_know_loads_here():
    assert finder(Fake(available=["qwen"])).route("default", GGUF) is None


@pytest.mark.parametrize("model_type", ["gemini", "openai", "ollama", "jarvis"])
def test_only_local_engines_are_sent(model_type):
    fake = Fake()
    assert finder(fake).route("default", {"model_name": "x", "model_type": model_type}) is None
    assert fake.calls == []


def test_server_not_answering_loads_here():
    assert finder(Fake(down=True)).route("default", GGUF) is None


def test_relay_server_is_skipped():
    assert finder(Fake(relay="http://gpu-box:9999")).route("default", GGUF) is None


def test_starting_server_is_busy():
    assert activity_state("starting") == "busy"
    assert activity_state("idle (x), swap to y pending") == "idle"
    assert activity_state("busy: 2 chats") == "chats"


def test_registry_filters_non_servers_and_itself():
    me = str(os.getpid())
    servers = [server(mode="agent", pid="1"), server(mode="agent", pid=me), server(endpoint="", pid="2"), server(pid="3")]
    assert [s["pid"] for s in finder(Fake(), servers).servers()] == ["3"]


def test_a_server_process_never_uses_another_server():
    me = str(os.getpid())
    assert finder(Fake(), [server(pid=me), server(pid="3")]).servers() == []


def test_first_usable_server_wins():
    fakes = {"http://a": Fake(down=True), "http://b": Fake()}
    f = LocalServerFinder(instances=lambda: [server(endpoint="http://a", pid="1"), server(endpoint="http://b", pid="2")],
                          fetch=lambda endpoint, path: fakes[endpoint](endpoint, path), find_config=CONFIGS.get)
    assert f.route("default", GGUF).server["endpoint"] == "http://b"


# --- client config --------------------------------------------------------------------------

def test_client_config_takes_the_servers_window_and_vision():
    entry = {"key": "default", "vision": True, "n_ctx": 32768, "max_new_tokens": 4096}
    config = client_config(server(), "default", GGUF, on_busy="wait", entry=entry)
    props = config["model_properties"]
    assert config["model_type"] == "jarvis" and config["model_name"] == "gemma4"
    assert props["base_url"] == ENDPOINT and props["server_model"] == "default" and props["on_busy"] == "wait"
    assert props["n_ctx"] == 32768 and props["max_new_tokens"] == 4096 and props["vision"] is True
    assert props["temperature"] == 0.6
    assert props["session_folder"] == "cli" and props["session_id"].startswith("cli-")
    assert GGUF["model_properties"]["n_ctx"] == 8192  # the local config is not modified


def test_session_id_is_stable_per_process():
    assert local_server.session_id() == local_server.session_id()


# --- setting --------------------------------------------------------------------------------

@pytest.mark.parametrize("value, mode", [(None, "auto"), ("auto", "auto"), ("never", "never"), (False, "never"),
                                         ("off", "never"), (True, "auto"), ("NEVER", "never")])
def test_server_mode(value, mode):
    config = ProgramConfig({} if value is None else {"USE_LOCAL_SERVER": value})
    assert server_mode(config) == mode


def test_local_flag_sets_never():
    import argparse
    from ai.services.config_helper import CliConfig
    config = ProgramConfig({})
    args = argparse.Namespace(model=None, system=None, system_file=None, local=True)
    CliConfig.apply_cli_args_to_config(config, args)
    assert config.get(ProgramSetting.USE_LOCAL_SERVER) == "never"


# --- ModelOrchestrator ----------------------------------------------------------------------

class StubFinder:
    def __init__(self, route):
        self._route = route

    def route(self, name, config):
        return self._route

    def describe(self, route):
        return "Using the server."


def test_orchestrator_builds_a_jarvis_client(monkeypatch):
    built = []
    monkeypatch.setattr("ai.services.model_orchestrator.EngineManager.load_model_instance",
                        lambda model_config, system_prompt, tool_registry: built.append(model_config) or "llm")
    route = local_server.ServerRoute(server(), "default", "wait", switch=True)
    llm = ModelOrchestrator._load_via_server("default.json", GGUF, "sys", None, finder=StubFinder(route))
    assert llm == "llm" and built[0]["model_type"] == "jarvis"


def test_orchestrator_without_a_route_loads_here(monkeypatch):
    assert ModelOrchestrator._load_via_server("default.json", GGUF, "sys", None, finder=StubFinder(None)) is None


def test_orchestrator_falls_back_when_asking_fails():
    class Broken(StubFinder):
        def route(self, name, config):
            raise RuntimeError("registry exploded")
    assert ModelOrchestrator._load_via_server("default.json", GGUF, "sys", None, finder=Broken(None)) is None


# --- several models loaded (API level 12) ---------------------------------------------------

def test_a_model_loaded_beside_another_is_used():
    fake = Fake(model="qwen")
    fake.health["models"] = ["qwen", "default"]
    route = finder(fake, [server("idle (qwen, default)")]).route("default", GGUF)
    assert route.server_model == "default" and not route.switch


@pytest.mark.parametrize("health, expected", [
    ({"loaded": True, "model": "qwen", "models": ["qwen", "Default"]}, ["qwen", "default"]),
    ({"loaded": True, "model": "qwen"}, ["qwen"]),  # an older server
    ({"loaded": False, "model": "JARVIS", "models": []}, []),
])
def test_loaded_models_from_health(health, expected):
    assert LocalServerFinder.loaded_models(health) == expected
