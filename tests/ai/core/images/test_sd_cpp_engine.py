"""
SdCppImageEngine with the real worker process; only stable-diffusion-cpp-python is faked
(fake_sd/stable_diffusion_cpp.py, put on the child's PYTHONPATH), so no model is loaded.
"""

import base64
import io
import os

import pytest
from PIL import Image

from ai.core.images.image_config import ImageModelConfig
from ai.core.images.sd_cpp_engine import ImageEngineError, SdCppImageEngine

FAKE_SD = os.path.join(os.path.dirname(__file__), "fake_sd")


@pytest.fixture
def engine(tmp_path, monkeypatch):
    monkeypatch.setenv("PYTHONPATH", FAKE_SD)
    model = tmp_path / "m.gguf"
    model.write_bytes(b"x")
    config = ImageModelConfig.from_dict({"model_name": "fake", "model_type": "sd_cpp", "model_properties": {
        "files": {"diffusion_model_path": str(model)}, "engine_options": {"diffusion_flash_attn": True}}}, "images/fake")
    engine = SdCppImageEngine("images/fake", config)
    yield engine
    engine.unload()


def job(**kw):
    return {"prompt": "a fox", "negative_prompt": "", "n": 1, "width": 64, "height": 32, "steps": 3,
            "cfg_scale": 1.0, "seed": 5, "vae_tiling": False, **kw}


def test_load_generate_unload(engine):
    events = []
    assert engine.load(events.append) >= 0 and engine.alive
    assert any(e["event"] == "loading" for e in events)
    result = engine.generate(job(n=2), events.append)
    images = result["images"]
    assert [i["seed"] for i in images] == [5, 6]
    picture = Image.open(io.BytesIO(base64.b64decode(images[0]["png_b64"])))
    assert picture.size == (64, 32) and picture.getpixel((0, 0)) == (5, 0, 0)
    assert [e["step"] for e in events if e["event"] == "progress"][:3] == [1, 2, 3]
    process = engine._process
    engine.unload()
    assert not engine.alive and process.poll() is not None


def test_random_seed_when_negative(engine):
    engine.load()
    assert engine.generate(job(seed=-1))["images"][0]["seed"] >= 0


def test_load_failure_is_reported_and_the_worker_stopped(engine, monkeypatch):
    monkeypatch.setenv("FAKE_SD_FAIL_LOAD", "1")
    with pytest.raises(ImageEngineError, match="fake load failure"):
        engine.load()
    assert not engine.alive


def test_crash_during_generation(engine, monkeypatch):
    monkeypatch.setenv("FAKE_SD_CRASH", "1")
    engine.load()
    with pytest.raises(ImageEngineError, match="stopped"):
        engine.generate(job())
    assert not engine.alive


def test_generate_without_load(engine):
    with pytest.raises(ImageEngineError, match="not loaded"):
        engine.generate(job())


def test_vae_tiling_is_passed_on(engine):
    engine.load()
    result = engine.generate(job(vae_tiling=True))
    picture = Image.open(io.BytesIO(base64.b64decode(result["images"][0]["png_b64"])))
    assert result["vae_tiling"] is True and picture.getpixel((0, 0)) == (5, 255, 0)


class TestAutoTiling:
    @pytest.mark.parametrize("setting, free, expected", [
        (True, 9000, True), (False, 100, False),
        ("auto", 7900, False),   # idle RTX 4060: decode fits
        ("auto", 5600, True),    # speech-to-text model on the GPU: tiles
        ("auto", None, False),   # no nvidia-smi: as asked by default
    ])
    def test_decision(self, setting, free, expected, monkeypatch):
        from ai.core.images import sd_worker
        monkeypatch.setattr(sd_worker, "free_vram_mb", lambda: free)
        assert sd_worker.use_vae_tiling({"vae_tiling": setting, "vae_tiling_min_free_mb": 7500}) is expected


def test_worker_python_from_the_environment(tmp_path, monkeypatch):
    import sys
    from ai.core.images import sd_cpp_engine
    started = []

    def fake_popen(cmd, **kwargs):
        started.append(cmd)
        raise OSError("not really")

    monkeypatch.setenv(sd_cpp_engine.WORKER_PYTHON_ENV, "/opt/sd-venv/bin/python")
    config = ImageModelConfig.from_dict({"model_type": "sd_cpp", "model_properties": {
        "files": {"diffusion_model_path": "/m.gguf"}}}, "k")
    with pytest.raises(OSError):
        SdCppImageEngine("k", config, popen=fake_popen).load()
    assert started[0][0] == "/opt/sd-venv/bin/python"
