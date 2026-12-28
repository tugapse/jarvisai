"""
SdCppImageEngine with the real worker process; only stable-diffusion-cpp-python is faked
(fake_sd/stable_diffusion_cpp.py, put on the child's PYTHONPATH), so no model is loaded.
"""

from optional_deps import require

require("PIL")

import base64
import io
import json
import os
import sys

import pytest
from PIL import Image

from ai.modules.images.image_config import ImageModelConfig
from ai.modules.images.sd_cpp_engine import ImageEngineError, SdCppImageEngine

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
        from ai.modules.images import sd_worker
        monkeypatch.setattr(sd_worker, "free_vram_mb", lambda: free)
        assert sd_worker.use_vae_tiling({"vae_tiling": setting, "vae_tiling_min_free_mb": 7500}) is expected


def test_worker_python_from_the_environment(tmp_path, monkeypatch):
    import sys
    from ai.modules.images import sd_cpp_engine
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


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="PR_SET_PDEATHSIG is Linux only")
def test_worker_dies_with_a_killed_parent(tmp_path, monkeypatch):
    """A SIGKILLed server (no clean unload) must not leave its worker, and its VRAM, behind."""
    import signal
    import subprocess
    import time
    src = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "..", "src"))
    monkeypatch.setenv("PYTHONPATH", f"{FAKE_SD}{os.pathsep}{src}")
    monkeypatch.setenv("FAKE_SD_SLOW", "30")
    model = tmp_path / "m.gguf"
    model.write_bytes(b"x")
    load = json.dumps({"op": "load", "config": {"files": {"diffusion_model_path": str(model)}}})
    generate = json.dumps({"op": "generate", "job": job()})
    # The parent starts a worker busy with a slow generation (so it is not reading stdin), prints
    # its pid, then sleeps holding the pipes open until it is killed.
    parent = subprocess.Popen([sys.executable, "-c", (
        "import subprocess, sys, time\n"
        "w = subprocess.Popen([sys.executable, '-m', 'ai.modules.images.sd_worker'], stdin=subprocess.PIPE,"
        " stdout=subprocess.PIPE, text=True)\n"
        f"w.stdin.write({load!r} + '\\n' + {generate!r} + '\\n'); w.stdin.flush()\n"
        "line = 'x'\n"
        "while line and 'ready' not in line: line = w.stdout.readline()\n"
        "print(w.pid, flush=True)\n"
        "time.sleep(60)\n")], stdout=subprocess.PIPE, text=True)
    worker_pid = int(parent.stdout.readline() or 0)
    assert worker_pid, "the worker did not start"
    time.sleep(0.5)  # let the worker reach prctl
    os.kill(worker_pid, 0)  # it really runs (a worker that failed to start would pass the check below)
    parent.send_signal(signal.SIGKILL)
    parent.wait(5)
    for _ in range(50):
        try:
            os.kill(worker_pid, 0)
        except ProcessLookupError:
            return
        time.sleep(0.1)
    os.kill(worker_pid, signal.SIGKILL)
    pytest.fail("the worker outlived its killed parent")


def test_loras_become_prompt_tags_and_refs_are_images(tmp_path, monkeypatch):
    monkeypatch.setenv("PYTHONPATH", FAKE_SD)
    record = tmp_path / "record.json"
    monkeypatch.setenv("FAKE_SD_RECORD", str(record))
    model, lora = tmp_path / "m.gguf", tmp_path / "pixel.safetensors"
    model.write_bytes(b"x"), lora.write_bytes(b"x")
    config = ImageModelConfig.from_dict({"model_type": "sd_cpp", "model_properties": {
        "files": {"diffusion_model_path": str(model)}, "loras": [{"path": str(lora), "strength": 0.8}]}}, "k")
    ref = io.BytesIO()
    Image.new("RGB", (40, 20), (1, 2, 3)).save(ref, format="PNG")
    engine = SdCppImageEngine("k", config)
    try:
        engine.load()
        engine.generate(job(ref_images=[base64.b64encode(ref.getvalue()).decode()]))
    finally:
        engine.unload()
    seen = json.loads(record.read_text())
    assert seen["prompt"] == f"a fox <lora:{lora}:0.8>" and seen["ref_sizes"] == [[40, 20]]


class TestParentGone:
    """The worker exits at start-up only when its server is not the parent it was started by."""

    def test_server_as_pid_1_is_alive(self):
        from ai.modules.images.sd_worker import parent_gone
        assert parent_gone(1, "1") is False

    def test_reparented_worker_is_orphaned(self):
        from ai.modules.images.sd_worker import parent_gone
        assert parent_gone(1, "4242") is True

    def test_no_recorded_parent_skips_the_check(self):
        from ai.modules.images.sd_worker import parent_gone
        assert parent_gone(1, None) is False
        assert parent_gone(1, "x") is False


class TestWorkerErrorFormatting:
    def test_translates_cuda_oom_into_clear_message(self, engine):
        engine._stderr_tail.append("ggml_backend_cuda_buffer_type_alloc_buffer: cudaMalloc failed: out of memory")
        msg = engine._format_worker_error("ValueError: NULL pointer access")
        assert "GPU" in msg and "out of memory" in msg
        assert "NULL pointer access" not in msg

    def test_appends_stderr_tail_on_generic_null_pointer(self, engine):
        engine._stderr_tail.append("stable-diffusion.cpp: sampling failed")
        msg = engine._format_worker_error("ValueError: NULL pointer access")
        assert "NULL pointer access" in msg and "sampling failed" in msg

    def test_keeps_plain_errors_unchanged(self, engine):
        engine._stderr_tail.append("some debug line")
        assert engine._format_worker_error("bad prompt") == "bad prompt"
