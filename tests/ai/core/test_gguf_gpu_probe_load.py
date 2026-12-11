"""GGUFImageLLM never makes a GPU load in its own process that the child-process test says will fail."""

import pytest

from optional_deps import require

require("llama_cpp", "huggingface_hub")
from ai.core.llms import gguf_model, gguf_probe  # noqa: E402
from ai.core.llms.gguf_probe import FAILED, FITS, NO_FIT, UNKNOWN, ProbeResult  # noqa: E402


def load(monkeypatch, status, **props):
    """Loads a GGUFImageLLM on a fake Llama with the test load answering ``status``."""
    from ai.services import gpu_advisor
    built, asked = [], []

    class FakeLlama:
        def __init__(self, **kwargs):
            built.append(kwargs)

    def check_fit(model_path, n_ctx, load_kwargs, headroom_mb, **kw):
        asked.append((model_path, n_ctx, dict(load_kwargs), headroom_mb))
        return ProbeResult(status, "why", "log tail")

    monkeypatch.setattr(gguf_model, "Llama", FakeLlama)
    monkeypatch.setattr(gguf_model, "hf_hub_download", lambda **kw: "/models/x.gguf")
    monkeypatch.setattr(gpu_advisor, "gpu_snapshot", lambda: None)
    monkeypatch.setattr(gguf_probe, "needs_probe", lambda path, kwargs: True)
    monkeypatch.setattr(gguf_probe, "check_fit", check_fit)
    llm = gguf_model.GGUFImageLLM("m", "x.gguf", model_repo_id="r", n_ctx=8192, **props)
    return llm, built, asked


def test_a_load_that_fits_in_the_test_is_made_here(monkeypatch):
    llm, built, asked = load(monkeypatch, FITS, n_gpu_layers=30)
    assert llm.llama_model is not None and len(built) == 1
    path, n_ctx, kwargs, headroom = asked[0]
    assert (path, n_ctx, kwargs["n_gpu_layers"], headroom) == ("/models/x.gguf", 8192, 30, 384)


def test_a_load_that_does_not_fit_is_never_tried_here(monkeypatch):
    with pytest.raises(gguf_model.GpuMemoryError) as info:
        load(monkeypatch, NO_FIT, n_gpu_layers=-1)
    assert info.value.model_path == "/models/x.gguf" and info.value.n_gpu_layers == -1
    assert info.value.log_tail == "log tail"


def test_a_failed_test_is_a_load_error_not_a_full_gpu(monkeypatch):
    with pytest.raises(RuntimeError, match="Failed to load GGUF") as info:
        load(monkeypatch, FAILED, n_gpu_layers=-1)
    assert not isinstance(info.value, gguf_model.GpuMemoryError)


def test_no_answer_from_the_test_loads_here_as_before(monkeypatch):
    llm, built, _ = load(monkeypatch, UNKNOWN, n_gpu_layers=-1)
    assert llm.llama_model is not None and len(built) == 1


def test_cpu_only_loads_skip_the_headroom_in_the_test(monkeypatch):
    _, _, asked = load(monkeypatch, FITS, n_gpu_layers=0)
    assert asked[0][3] == 0
