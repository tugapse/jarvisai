"""
BrainHub with several models loaded at once (SERVER_MAX_LOADED_MODELS): the pool, eviction of the
least recently used idle model, GPU-full retries, per-model leases and idle unload.

The real ModelOrchestrator runs; only the engine and the config folders are faked (see conftest).
"""

from optional_deps import require

require("fastapi")

import json
import threading
import time
from unittest.mock import MagicMock

import pytest

from ai.core.llms.load_errors import GpuMemoryError
from ai.modules.server.brain_hub import BrainHub
from ai.modules.server.exceptions import ModelBusyError
from ai.services.engine_manager import EngineManager
from ai.services.process_manager import ProcessManager


@pytest.fixture
def third(folders, write_config, loads):
    write_config(folders[1], "third")
    return "third"


def limit(hub, monkeypatch, value):
    monkeypatch.setattr(hub, "max_loaded_models", lambda: value)


class TestPool:
    def test_two_models_stay_loaded_by_default(self, hub, loads):
        small = hub.get_brain("small", "")
        big = hub.get_brain("big", "")
        assert small.unloaded == 0 and big.unloaded == 0
        assert hub.loaded_models() == ["big", "small"]
        assert hub.current_model_id == "big" and hub.orchestrator.llm is big

    def test_a_loaded_model_is_reused_and_becomes_the_most_recent(self, hub, loads):
        small = hub.get_brain("small", "")
        hub.get_brain("big", "")
        assert hub.get_brain("small", "") is small and len(loads) == 2
        assert hub.current_model_id == "small" and hub.orchestrator.llm is small

    def test_limit_evicts_the_least_recently_used_idle_model(self, hub, loads, third):
        small = hub.get_brain("small", "")
        big = hub.get_brain("big", "")
        hub.get_brain("small", "")  # small is now the most recent: big goes
        hub.get_brain(third, "")
        assert big.unloaded == 1 and small.unloaded == 0
        assert hub.loaded_models() == ["third", "small"]

    def test_a_busy_model_is_kept_and_an_idle_one_goes(self, hub, loads, third):
        lease = hub.acquire("small", "")  # least recently used, but in use
        big = hub.get_brain("big", "")
        hub.get_brain(third, "")
        assert big.unloaded == 1 and loads[0].unloaded == 0
        assert set(hub.loaded_models()) == {"small", "third"}
        lease.release()

    def test_higher_limit_keeps_more(self, hub, loads, third, monkeypatch):
        limit(hub, monkeypatch, 3)
        for key in ("small", "big", third):
            hub.get_brain(key, "")
        assert len(hub.loaded_models()) == 3 and not any(llm.unloaded for llm in loads)

    def test_zero_has_no_fixed_limit(self, hub, loads, third, monkeypatch):
        limit(hub, monkeypatch, 0)
        for key in ("small", "big", third):
            hub.get_brain(key, "")
        assert len(hub.loaded_models()) == 3

    def test_every_model_busy_with_fail_is_refused(self, hub, loads, third):
        with hub.acquire("small", ""), hub.acquire("big", ""):
            with pytest.raises(ModelBusyError, match="in use by 1 chat"):
                hub.get_brain(third, "", on_busy="fail")
        assert hub.loaded_models() == ["big", "small"]

    def test_every_model_busy_with_wait_takes_the_first_freed(self, hub, loads, third):
        small_lease = hub.acquire("small", "")
        big_lease = hub.acquire("big", "")
        result = {}
        waiter = threading.Thread(target=lambda: result.setdefault("llm", hub.get_brain(third, "")))
        waiter.start()
        time.sleep(0.1)
        assert waiter.is_alive()
        small_lease.release()  # small is the least recently used: the waiter frees it
        waiter.join(2)
        assert not waiter.is_alive() and result["llm"].model_name == "Display third"
        assert loads[0].unloaded == 1 and hub.loaded_models() == ["third", "big"]
        big_lease.release()

    def test_activity_lists_every_loaded_model(self, hub, loads):
        ProcessManager._state = {}
        hub.get_brain("small", "")
        hub.get_brain("big", "")
        assert ProcessManager._state["activity"] == "idle (big, small)"
        assert ProcessManager._state["model"] == "big, small"

    def test_loaded_models_info(self, hub, loads):
        hub.get_brain("small", "")
        with hub.acquire("big", "", client="web"):
            info = {m["key"]: m for m in hub.loaded_models_info()}
            assert info["big"]["busy"] and info["big"]["generations"] == 1 and info["big"]["clients"] == ["web"]
            assert not info["small"]["busy"] and info["small"]["agent_runs"] == 0


class TestLeases:
    def test_lease_names_its_model_and_engine(self, hub, loads):
        lease = hub.acquire("small", "")
        assert lease.model_id == "small" and lease.llm is loads[0] and lease.kind == "chat"
        lease.release()

    def test_chats_on_two_models_run_together(self, hub, loads):
        with hub.acquire("small", "") as a, hub.acquire("big", "", on_busy="fail") as b:
            assert a.llm is not b.llm and hub.model_busy("small") and hub.model_busy("big")
        assert not hub.busy

    def test_agent_lease_holds_only_its_model(self, hub, loads):
        lease = hub.acquire_agent("small", client="web: agent")
        assert hub.agent_running and lease.kind == "agent"
        with hub.acquire("big", "", on_busy="fail") as chat:
            assert chat.llm is loads[1]
        lease.release()
        assert not hub.agent_running

    def test_stop_signals_only_the_lease_model(self, hub, loads):
        a, b = hub.acquire("small", ""), hub.acquire("big", "")
        for llm in loads:
            llm.stop_generation_event = threading.Event()
        assert hub.stop_generation_for(a) is True
        assert loads[0].stop_generation_event.is_set() and not loads[1].stop_generation_event.is_set()
        a.release(), b.release()

    def test_force_cancels_only_the_freed_model(self, hub, loads, third):
        cancelled = []
        hub.add_cancel_hook(lambda models: cancelled.append(models))
        small = hub.acquire_agent("small")
        big = hub.acquire("big", "")
        threading.Timer(0.05, small.release).start()  # the cancelled run ends
        hub.get_brain(third, "", on_busy="force")
        assert cancelled == [["small"]] and hub.loaded_models() == ["third", "big"]
        big.release()


class TestLoading:
    def test_loading_a_model_does_not_block_a_loaded_one(self, hub, loads, monkeypatch):
        hub.get_brain("small", "")
        gate, started = threading.Event(), threading.Event()
        real = EngineManager.load_model_instance

        def slow(model_config, system_prompt, tool_registry):
            started.set()
            gate.wait(2)
            return real(model_config, system_prompt, tool_registry)

        monkeypatch.setattr(EngineManager, "load_model_instance", staticmethod(slow))
        loader = threading.Thread(target=lambda: hub.get_brain("big", ""))
        loader.start()
        assert started.wait(2)
        t0 = time.monotonic()
        with hub.acquire("small", "", on_busy="fail") as lease:
            assert lease.llm is loads[0]
        assert time.monotonic() - t0 < 0.5
        gate.set()
        loader.join(2)
        assert hub.loaded_models() == ["big", "small"]

    def test_two_requests_for_a_new_model_load_it_once(self, hub, loads, monkeypatch):
        gate = threading.Event()
        real = EngineManager.load_model_instance

        def slow(model_config, system_prompt, tool_registry):
            gate.wait(2)
            return real(model_config, system_prompt, tool_registry)

        monkeypatch.setattr(EngineManager, "load_model_instance", staticmethod(slow))
        results = []
        threads = [threading.Thread(target=lambda: results.append(hub.get_brain("small", ""))) for _ in range(2)]
        for t in threads:
            t.start()
        time.sleep(0.1)
        gate.set()
        for t in threads:
            t.join(2)
        assert len(loads) == 1 and results[0] is results[1]


class TestGpuFull:
    """A model that does not fit is given room by unloading idle models first."""

    @pytest.fixture
    def vram(self, loads, monkeypatch, fake_llm):
        """The fake GPU holds ``slots`` full models; a model past that raises GpuMemoryError."""
        monkeypatch.setattr("ai.services.gpu_advisor.gpu_snapshot", lambda: None)
        state = {"slots": 1, "tried": []}

        def load(model_config, system_prompt, tool_registry):
            layers = model_config["model_properties"].get("n_gpu_layers", -1)
            state["tried"].append((model_config["model_name"], layers))
            on_gpu = sum(1 for llm in loads if not llm.unloaded and llm.layers < 0)
            if layers < 0 and on_gpu >= state["slots"]:
                raise GpuMemoryError("full")
            llm = fake_llm(model_config["model_name"], system_prompt)
            llm.layers = layers
            loads.append(llm)
            return llm

        monkeypatch.setattr(EngineManager, "load_model_instance", staticmethod(load))
        return state

    def test_idle_model_is_unloaded_and_the_load_retried(self, hub, vram):
        small = hub.get_brain("small", "")
        big = hub.get_brain("big", "")
        assert small.unloaded == 1 and big.layers == -1
        assert hub.loaded_models() == ["big"]

    def test_busy_model_with_fail_is_refused(self, hub, vram):
        with hub.acquire("small", ""):
            with pytest.raises(ModelBusyError):
                hub.get_brain("big", "", on_busy="fail")
            assert hub.loaded_models() == ["small"]

    def test_busy_model_with_wait_is_unloaded_once_free(self, hub, vram):
        lease = hub.acquire("small", "")
        threading.Timer(0.1, lease.release).start()
        big = hub.get_brain("big", "")
        assert big.layers == -1 and hub.loaded_models() == ["big"]

    def test_nothing_left_to_unload_loads_partly_on_the_gpu(self, hub, vram, monkeypatch):
        vram["slots"] = 0
        llm = hub.get_brain("small", "")
        assert llm.layers >= 0 and hub.loaded_models() == ["small"]


class TestIdleAndUnload:
    @pytest.fixture
    def clock(self, hub):
        now = [1000.0]
        hub._clock = lambda: now[0]
        return now

    def test_idle_unload_frees_only_the_expired_model(self, hub, loads, clock):
        small = hub.get_brain("small", "")
        clock[0] += 50
        big = hub.get_brain("big", "")
        clock[0] += 20
        assert hub.unload_if_idle(60) == "small"
        assert small.unloaded == 1 and big.unloaded == 0 and hub.loaded_models() == ["big"]

    def test_busy_model_is_kept_while_an_idle_one_goes(self, hub, loads, clock):
        lease = hub.acquire("small", "")
        hub.get_brain("big", "")
        clock[0] += 1000
        assert hub.unload_if_idle(60) == "big" and hub.loaded_models() == ["small"]
        lease.release()

    def test_unload_one_model(self, hub, loads):
        small, big = hub.get_brain("small", ""), hub.get_brain("big", "")
        assert hub.unload_brain("Small") == "small"
        assert small.unloaded == 1 and big.unloaded == 0 and hub.loaded_models() == ["big"]
        assert hub.unload_brain("small") is None

    def test_unload_everything(self, hub, loads):
        hub.get_brain("small", ""), hub.get_brain("big", "")
        assert hub.unload_brain() == "big, small"
        assert hub.loaded_models() == [] and hub.orchestrator.llm is None and hub.current_model_id is None

    def test_stats_per_model(self, hub, loads):
        hub.get_brain("small", ""), hub.get_brain("big", "")
        assert hub.get_stats()["model"] == "big"
        assert hub.get_stats("small")["model"] == "small"
        assert hub.get_stats("third") == {"active": False}


class TestSetting:
    @pytest.mark.parametrize("value, expected", [(None, 2), (1, 1), (0, 0), ("3", 3), ("lots", 2)])
    def test_setting(self, loads, value, expected):
        config = MagicMock()
        config.get.return_value = value
        assert BrainHub(config).max_loaded_models() == expected

    def test_relay_mode_has_no_fixed_limit(self, loads):
        config = MagicMock()
        config.get.return_value = 1
        assert BrainHub(config, relay_url="http://brain:9999").max_loaded_models() == 0

    def test_missing_setting_is_written_to_config_json(self, loads, tmp_path):
        from ai.config import ProgramConfig
        data = {"SERVER_PORT": 9999}
        (tmp_path / "config.json").write_text(json.dumps(data))
        hub = BrainHub(ProgramConfig(dict(data, ROOT_DIRECTORY=str(tmp_path))))
        try:
            hub.start_idle_unloader()
        finally:
            hub.stop_idle_unloader()
        saved = json.loads((tmp_path / "config.json").read_text())
        assert saved["SERVER_MAX_LOADED_MODELS"] == 2

    def test_one_model_swaps_as_before(self, hub, loads, single):
        small = hub.get_brain("small", "")
        hub.get_brain("big", "")
        assert small.unloaded == 1 and hub.loaded_models() == ["big"]


def test_activity_prefix_is_never_translated(hub, loads, monkeypatch):
    """activity_state() reads "idle" / "busy:" from the line, whatever the server's language."""
    from ai.services.local_server import activity_state
    from ai.services.locale_service import LocaleService
    service = LocaleService.get_instance()
    real = service.get
    monkeypatch.setattr(service, "get", lambda name, /, **kw: "ocupado: x" if name.endswith("busy_state") else real(name, **kw))
    ProcessManager._state = {}
    with hub.acquire("small", ""):
        assert ProcessManager._state["activity"].startswith("busy: ")
        assert activity_state(ProcessManager._state["activity"]) == "chats"
