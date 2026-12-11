"""A GGUF load is tested in a child process first on Vulkan, where a failed load breaks the GPU for the process."""

import os

import pytest

from ai.core.llms import gguf_probe
from optional_deps import needs
from ai.core.llms.gguf_probe import FAILED, FITS, NO_FIT, UNKNOWN, check_fit, needs_probe


class Snap:
    def __init__(self, free_mb):
        self.free_mb = free_mb


class Child(list):
    """A fake child process: answers ``reply`` (with ``free_mb`` while loaded) and records each request."""

    def __init__(self, reply, free_loaded=None):
        super().__init__()
        self.reply = reply
        self.free_loaded = free_loaded

    def __call__(self, request, timeout, read_free_mb):
        self.append(request)
        answer = dict(self.reply)
        if answer.get("status") == "loaded":
            answer["free_mb"] = self.free_loaded
        return answer


@pytest.fixture
def model(tmp_path):
    path = tmp_path / "m.gguf"
    path.write_bytes(b"GGUF")
    return str(path)


def is_oom(text):
    return "erroroutofdevicememory" in text.lower()


def probe(model, child, free_mb=3800, cache=None, headroom=384, **kwargs):
    kwargs.setdefault("n_gpu_layers", -1)
    return check_fit(model, 65536, kwargs, headroom, snapshot=lambda: Snap(free_mb), is_oom=is_oom,
                     cache_path=cache, run=child)


# --- when to test ----------------------------------------------------------------------------

def test_vulkan_build_with_gpu_layers_is_tested(model, monkeypatch):
    monkeypatch.delenv(gguf_probe.PROBE_ENV, raising=False)
    monkeypatch.setattr(gguf_probe, "is_vulkan_build", lambda: True)
    assert needs_probe(model, {"n_gpu_layers": -1})
    assert needs_probe(model, {"n_gpu_layers": 0})  # the KV cache still goes to the GPU


def test_cpu_only_missing_file_and_other_backends_are_not_tested(model, monkeypatch):
    monkeypatch.delenv(gguf_probe.PROBE_ENV, raising=False)
    monkeypatch.setattr(gguf_probe, "is_vulkan_build", lambda: True)
    assert not needs_probe(model, {"n_gpu_layers": 0, "offload_kqv": False, "op_offload": False})
    assert not needs_probe(os.path.join(os.path.dirname(model), "missing.gguf"), {"n_gpu_layers": -1})
    monkeypatch.setattr(gguf_probe, "is_vulkan_build", lambda: False)
    assert not needs_probe(model, {"n_gpu_layers": -1})


def test_the_environment_turns_the_test_on_or_off(model, monkeypatch):
    monkeypatch.setattr(gguf_probe, "is_vulkan_build", lambda: False)
    monkeypatch.setenv(gguf_probe.PROBE_ENV, "1")
    assert needs_probe(model, {"n_gpu_layers": -1})
    monkeypatch.setattr(gguf_probe, "is_vulkan_build", lambda: True)
    monkeypatch.setenv(gguf_probe.PROBE_ENV, "0")
    assert not needs_probe(model, {"n_gpu_layers": -1})


# --- what the test finds ---------------------------------------------------------------------

def test_a_load_that_fits_with_room_to_generate(model):
    child = Child({"status": "loaded"}, free_loaded=900)
    assert probe(model, child).status == FITS
    assert child[0]["kwargs"]["n_gpu_layers"] == -1 and child[0]["n_ctx"] == 65536


def test_a_load_without_room_to_generate_does_not_fit(model):
    result = probe(model, Child({"status": "loaded"}, free_loaded=100))
    assert result.status == NO_FIT and "only 100 MB" in result.reason


def test_out_of_device_memory_does_not_fit(model):
    child = Child({"status": "failed", "error": "ValueError: Failed to create llama_context",
                   "log": "failed to initialize the context: vk::Queue::submit: ErrorOutOfDeviceMemory\n"})
    result = probe(model, child)
    assert result.status == NO_FIT and "ErrorOutOfDeviceMemory" in result.log_tail


def test_another_load_error_is_reported_as_failed(model):
    result = probe(model, Child({"status": "failed", "error": "ValueError: unknown model architecture"}))
    assert result.status == FAILED and "unknown model architecture" in result.reason


def test_a_first_evaluation_that_fails_does_not_fit(model):
    # Vulkan on an integrated GPU: 33 layers loaded, then the first batch ran out of memory.
    child = Child({"status": "eval_failed", "error": "OSError: [WinError -529697949] Windows Error 0xe06d7363"})
    result = probe(model, child)
    assert result.status == NO_FIT and "first evaluation failed" in result.reason


def test_a_crashed_test_does_not_fit(model):
    result = probe(model, Child({"status": "crashed", "code": 3221225477}))
    assert result.status == NO_FIT and "crashed" in result.reason


def test_no_answer_falls_back_to_loading_here(model):
    assert probe(model, Child({"status": "timeout"})).status == UNKNOWN
    assert probe(model, Child({"status": "unavailable", "error": "no python"})).status == UNKNOWN


def test_values_that_are_not_json_stay_out_of_the_test(model):
    child = Child({"status": "loaded"}, free_loaded=900)
    probe(model, child, chat_handler=object(), flash_attn=True)
    assert "chat_handler" not in child[0]["kwargs"] and child[0]["kwargs"]["flash_attn"] is True


# --- cache -----------------------------------------------------------------------------------

def test_a_fit_is_reused_while_as_much_memory_is_free(model, tmp_path):
    cache = str(tmp_path / "fit.json")
    child = Child({"status": "loaded"}, free_loaded=900)
    assert probe(model, child, free_mb=3800, cache=cache).status == FITS
    again = probe(model, child, free_mb=3900, cache=cache)
    assert again.status == FITS and again.cached and len(child) == 1
    probe(model, child, free_mb=3000, cache=cache)  # less free than when it fitted: tested again
    assert len(child) == 2


def test_a_miss_is_reused_while_no_more_memory_is_free(model, tmp_path):
    cache = str(tmp_path / "fit.json")
    child = Child({"status": "failed", "log": "ErrorOutOfDeviceMemory"})
    assert probe(model, child, free_mb=3800, cache=cache).status == NO_FIT
    again = probe(model, child, free_mb=3700, cache=cache)
    assert again.status == NO_FIT and again.cached and len(child) == 1
    probe(model, child, free_mb=6000, cache=cache)  # more free memory: tested again
    assert len(child) == 2


def test_other_settings_are_another_cache_entry(model, tmp_path):
    cache = str(tmp_path / "fit.json")
    child = Child({"status": "loaded"}, free_loaded=900)
    probe(model, child, cache=cache, n_gpu_layers=30)
    probe(model, child, cache=cache, n_gpu_layers=31)
    assert len(child) == 2


def test_failures_and_unreadable_gpu_memory_are_not_cached(model, tmp_path):
    cache = str(tmp_path / "fit.json")
    child = Child({"status": "failed", "error": "unknown model architecture"})
    probe(model, child, cache=cache)
    probe(model, child, cache=cache)
    assert len(child) == 2
    fits = Child({"status": "loaded"})
    check_fit(model, 512, {"n_gpu_layers": -1}, 384, snapshot=lambda: None, is_oom=is_oom, cache_path=cache, run=fits)
    check_fit(model, 512, {"n_gpu_layers": -1}, 384, snapshot=lambda: None, is_oom=is_oom, cache_path=cache, run=fits)
    assert len(fits) == 2


# --- the real child process --------------------------------------------------------------------

@needs("llama_cpp")
def test_the_child_reports_a_load_error(tmp_path):
    request = {"model_path": str(tmp_path / "missing.gguf"), "n_ctx": 512, "kwargs": {"n_gpu_layers": 0}}
    answer = gguf_probe._run_child(request, 120, lambda: 1)
    assert answer["status"] == "failed", answer
    assert "free_mb" not in answer
