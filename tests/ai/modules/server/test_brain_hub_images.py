"""
BrainHub image generation: the image model and the LLM never share the GPU. The real hub and
orchestrator run; the LLM engine and the image engine (SdCppImageEngine) are faked.
"""

import json
import threading
import time

import pytest

from ai.modules.images import sd_cpp_engine
from ai.modules.images.image_config import ImageConfigError
from ai.modules.server.brain_hub import BrainHub
from ai.modules.server.exceptions import ModelBusyError, ModelLoadError, ModelNotFoundError
from ai.services.engine_manager import EngineManager


class FakeImageEngine:
    instances = []

    def __init__(self, key, config):
        self.key, self.config = key, config
        self.load_s = None
        self.loads = self.unloads = self.cancels = 0
        self.jobs = []
        self.gate = None  # a threading.Event the next generate waits for
        self.alive = True
        FakeImageEngine.instances.append(self)

    def load(self, on_progress=None):
        self.loads += 1
        self.load_s = 1.5
        return self.load_s

    def generate(self, job, on_progress=None):
        if self.gate is not None:
            self.gate.wait(5)
        self.jobs.append(job)
        return {"images": [{"png_b64": "AAAA", "seed": 1}], "generate_s": 2.0}

    def unload(self):
        self.unloads += 1
        self.alive = False

    def cancel(self):
        self.cancels += 1


def write_image_config(folder, key):
    path = folder / f"{key}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"model_name": key, "model_type": "sd_cpp", "model_properties": {
        "files": {"diffusion_model_path": "/m.gguf"}, "defaults": {"steps": 8}}}))


@pytest.fixture
def images(folders, loads, monkeypatch):
    FakeImageEngine.instances = []
    write_image_config(folders[1], "images/z-image-turbo")
    write_image_config(folders[1], "images/klein")
    monkeypatch.setattr(sd_cpp_engine, "SdCppImageEngine", FakeImageEngine)
    monkeypatch.setattr(EngineManager, "is_engine_installed", staticmethod(lambda *a, **k: True))
    return FakeImageEngine.instances


class TestGenerate:
    def test_default_model_loads_and_generates(self, hub, images):
        result = hub.generate_image(None, {"prompt": "a fox"})
        assert result["model"] == "images/z-image-turbo" and result["steps"] == 8 and result["load_s"] == 1.5
        assert images[0].jobs[0]["prompt"] == "a fox" and hub.image_engine is images[0]

    def test_second_request_reuses_the_model(self, hub, images):
        hub.generate_image(None, {"prompt": "a"})
        result = hub.generate_image(None, {"prompt": "b"})
        assert len(images) == 1 and result["load_s"] == 0.0

    def test_loaded_llm_is_unloaded_first(self, hub, images, loads):
        llm = hub.get_brain("small", "")
        hub.generate_image(None, {"prompt": "a"})
        assert llm.unloaded == 1 and hub.orchestrator.llm is None and hub.current_model_id is None

    def test_chat_request_unloads_the_image_model(self, hub, images, loads):
        hub.generate_image(None, {"prompt": "a"})
        hub.get_brain("small", "")
        assert images[0].unloads == 1 and hub.image_engine is None and hub.current_model_id == "small"

    def test_other_image_model_swaps(self, hub, images):
        hub.generate_image(None, {"prompt": "a"})
        hub.generate_image("images/klein", {"prompt": "b"})
        assert images[0].unloads == 1 and hub.image_engine is images[1] and images[1].key == "images/klein"

    def test_unload_brain_frees_the_image_model(self, hub, images):
        hub.generate_image(None, {"prompt": "a"})
        assert hub.unload_brain() == "images/z-image-turbo" and images[0].unloads == 1

    def test_idle_unload_frees_the_image_model(self, hub, images):
        hub.generate_image(None, {"prompt": "a"})
        hub._clock = lambda: time.monotonic() + 3600
        assert hub.unload_if_idle(60) == "images/z-image-turbo" and hub.image_engine is None


class TestErrors:
    def test_unknown_image_model(self, hub, images):
        with pytest.raises(ModelNotFoundError, match="Available: images/klein, images/z-image-turbo"):
            hub.generate_image("images/nope", {"prompt": "a"})

    def test_llm_config_is_not_an_image_model(self, hub, images):
        with pytest.raises(ModelLoadError, match="not an image model"):
            hub.generate_image("small", {"prompt": "a"})

    def test_bad_request_loads_nothing(self, hub, images, loads):
        llm = hub.get_brain("small", "")
        with pytest.raises(ImageConfigError):
            hub.generate_image(None, {"prompt": ""})
        assert llm.unloaded == 0 and not images

    def test_engine_not_installed(self, hub, images, monkeypatch):
        monkeypatch.setattr(EngineManager, "is_engine_installed", staticmethod(lambda *a, **k: False))
        with pytest.raises(ModelLoadError, match="not installed"):
            hub.generate_image(None, {"prompt": "a"})

    def test_image_config_is_not_a_chat_model(self, hub, images):
        with pytest.raises(ModelLoadError):
            hub.get_brain("images/klein", "")
        entry = next(c for c in hub.list_model_configs() if c["key"] == "images/klein")
        assert entry["loadable"] is False
        assert [c["key"] for c in hub.list_image_models()] == ["images/klein", "images/z-image-turbo"]


class TestBusy:
    def test_busy_llm_refuses_with_fail(self, hub, images, loads):
        hub.acquire("small", "")
        with pytest.raises(ModelBusyError):
            hub.generate_image(None, {"prompt": "a"}, on_busy="fail")
        assert hub.orchestrator.llm is not None and not images

    def test_chat_waits_for_the_running_image(self, hub, images, loads):
        hub.generate_image(None, {"prompt": "warm up"})
        gate = images[0].gate = threading.Event()
        worker = threading.Thread(target=hub.generate_image, args=(None, {"prompt": "slow"}))
        worker.start()
        time.sleep(0.1)
        assert hub.busy and "image request" in hub._describe_usage()
        with pytest.raises(ModelBusyError):
            hub.get_brain("small", "", on_busy="fail")
        loaded = threading.Thread(target=hub.get_brain, args=("small", ""))
        loaded.start()
        time.sleep(0.1)
        assert hub.orchestrator.llm is None  # still waiting for the image
        gate.set()
        worker.join(5), loaded.join(5)
        assert images[0].unloads == 1 and hub.current_model_id == "small" and not hub.busy

    def test_force_cancels_the_image(self, hub, images, loads):
        hub.generate_image(None, {"prompt": "warm up"})
        gate = images[0].gate = threading.Event()
        worker = threading.Thread(target=hub.generate_image, args=(None, {"prompt": "slow"}))
        worker.start()
        time.sleep(0.1)
        releaser = threading.Timer(0.2, gate.set)  # the fake ends its job once "cancelled"
        releaser.start()
        hub.get_brain("small", "", on_busy="force")
        worker.join(5)
        assert images[0].cancels == 1 and hub.current_model_id == "small"


def test_relay_refuses_local_generation(folders):
    from unittest.mock import MagicMock
    relay = BrainHub(MagicMock(), relay_url="http://brain:9999")
    with pytest.raises(ModelLoadError, match="relay"):
        relay.generate_image(None, {"prompt": "a"})
