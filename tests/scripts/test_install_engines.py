"""scripts/install_engines.py: which llama.cpp build the GGUF engine gets, and how pip installs it."""

import importlib.util
import json
import os
from types import SimpleNamespace

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


@pytest.fixture
def ie(monkeypatch, tmp_path):
    monkeypatch.setenv("AI_ENGINE_STATUS_FILE", str(tmp_path / "installed_engines.json"))
    spec = importlib.util.spec_from_file_location("install_engines", os.path.join(ROOT, "scripts", "install_engines.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


AMD = {"vendor": "amd", "name": "AMD Radeon PRO Graphics"}
NVIDIA = {"vendor": "nvidia", "name": "NVIDIA GeForce RTX 4070"}
INTEGRATED = [{"name": "AMD Radeon PRO Graphics", "type": "integrated"}]


@pytest.mark.parametrize("gpus, vulkan, expected", [
    ([NVIDIA], [], "cuda"),
    ([AMD, NVIDIA], INTEGRATED, "cuda"),          # laptop: Ryzen iGPU + NVIDIA
    ([AMD], INTEGRATED, "vulkan"),
    ([AMD], None, "vulkan"),                       # no vulkaninfo: the loader alone decides
    ([AMD], [], "cpu"),                            # no Vulkan loader / Vulkan sees no GPU
    ([{"vendor": "intel", "name": "Arc"}], INTEGRATED, "vulkan"),
    ([], INTEGRATED, "cpu"),
])
def test_recommended_backend(ie, gpus, vulkan, expected):
    assert ie.recommended_gguf_backend(gpus, vulkan) == expected


def test_windows_gpus_from_pnp_ids(ie, monkeypatch):
    monkeypatch.setattr(ie.os, "name", "nt")
    out = ("PCI\\VEN_1002&DEV_1638&SUBSYS_509B17AA&REV_D1\\4&1B0|AMD Radeon PRO Graphics\n"
           "PCI\\VEN_10DE&DEV_2786&SUBSYS_00000000\\4&2|NVIDIA GeForce RTX 4070\n"
           "ROOT\\BasicRender\\0000|\n")
    monkeypatch.setattr(ie.SystemDiagnostics, "_run", staticmethod(lambda args, timeout=30: out))
    assert ie.SystemDiagnostics.detect_gpus() == [AMD, NVIDIA]


def test_vulkan_devices_skip_software_renderers(ie, monkeypatch):
    summary = """
GPU0:
        deviceType         = PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU
        deviceName         = AMD Radeon PRO Graphics
GPU1:
        deviceType         = PHYSICAL_DEVICE_TYPE_CPU
        deviceName         = llvmpipe (LLVM 17.0.6, 256 bits)
"""
    monkeypatch.setattr(ie.shutil, "which", lambda name: "/usr/bin/" + name)
    monkeypatch.setattr(ie.SystemDiagnostics, "_run", staticmethod(lambda args, timeout=30: summary))
    assert ie.SystemDiagnostics.vulkan_devices() == INTEGRATED


def test_vulkan_devices_unknown_without_vulkaninfo(ie, monkeypatch):
    monkeypatch.setattr(ie.shutil, "which", lambda name: None)
    assert ie.SystemDiagnostics.vulkan_devices() is None


def test_rocm_targets_from_rocminfo(ie, monkeypatch):
    monkeypatch.setattr(ie.shutil, "which", lambda name: "/opt/rocm/bin/rocminfo" if name == "rocminfo" else None)
    out = "  Name:                    gfx1030\n  Name:  amdgcn-amd-amdhsa--gfx1030\n  Name:   gfx1100\n"
    monkeypatch.setattr(ie.SystemDiagnostics, "_run", staticmethod(lambda args, timeout=30: out))
    assert ie.SystemDiagnostics.rocm_gpu_targets() == ["gfx1030", "gfx1100"]


def test_vulkan_plan_uses_the_prebuilt_wheel_only(ie, monkeypatch):
    monkeypatch.setattr(ie.SystemDiagnostics, "has_vulkan_loader", staticmethod(lambda: True))
    env = {}
    args, backend, build = ie.gguf_install_plan("vulkan", env)
    assert (backend, build) == ("vulkan", "wheel")
    assert args[:2] == ["--extra-index-url", f"{ie.LLAMA_CPP_WHEELS}/vulkan"]
    # never a silent CPU-only build from the PyPI source, and switching index reinstalls it
    assert "--only-binary=llama-cpp-python" in args and "--force-reinstall" in args
    assert env == {}


def test_vulkan_without_loader_asks_first(ie, monkeypatch, capsys):
    monkeypatch.setattr(ie.SystemDiagnostics, "has_vulkan_loader", staticmethod(lambda: False))
    monkeypatch.setattr("builtins.input", lambda prompt="": "n")
    assert ie.gguf_install_plan("vulkan", {}) is None
    assert "Vulkan loader is not installed" in capsys.readouterr().out


def test_cpu_plan_reinstalls_from_the_cpu_index(ie):
    args, backend, build = ie.gguf_install_plan("cpu", {})
    assert (backend, build) == ("cpu", "wheel")
    assert f"{ie.LLAMA_CPP_WHEELS}/cpu" in args and "--force-reinstall" in args


def test_cuda_plan_keeps_the_cuda_version_menu(ie, monkeypatch):
    monkeypatch.setattr(ie.SystemDiagnostics, "detect_cuda_version", staticmethod(lambda: "13.0"))
    monkeypatch.setattr("builtins.input", lambda prompt="": "")
    args, backend, build = ie.gguf_install_plan("cuda", {})
    assert (backend, build) == ("cuda", "wheel") and f"{ie.LLAMA_CPP_WHEELS}/cu130" in args


def test_vulkan_source_build_sets_cmake_flags(ie, monkeypatch):
    monkeypatch.setattr(ie, "_source_toolchain_ok", lambda: True)
    monkeypatch.setenv("VULKAN_SDK", "C:/VulkanSDK/1.4")
    answers = iter(["2"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
    env = {}
    args, backend, build = ie.gguf_install_plan("source", env)
    assert (backend, build) == ("vulkan", "source")
    assert env == {"CMAKE_ARGS": "-DGGML_VULKAN=on", "FORCE_CMAKE": "1"}
    assert "--no-binary=llama-cpp-python" in args


def test_rocm_without_rocm_points_to_vulkan(ie, monkeypatch, capsys):
    monkeypatch.setattr(ie.SystemDiagnostics, "has_rocm", staticmethod(lambda: False))
    assert ie.gguf_install_plan("rocm", {}) is None
    assert "Vulkan" in capsys.readouterr().out


def test_rocm_build_targets_the_gpu(ie, monkeypatch):
    monkeypatch.setattr(ie.os, "name", "posix")
    monkeypatch.setattr(ie.SystemDiagnostics, "has_rocm", staticmethod(lambda: True))
    monkeypatch.setattr(ie, "_source_toolchain_ok", lambda: True)
    monkeypatch.setattr(ie.SystemDiagnostics, "rocm_gpu_targets", staticmethod(lambda: ["gfx1030", "gfx1100"]))
    monkeypatch.setattr(ie.shutil, "which", lambda name: None)
    monkeypatch.setattr("builtins.input", lambda prompt="": "")
    env = {}
    _, backend, build = ie.gguf_install_plan("rocm", env)
    assert (backend, build) == ("rocm", "source")
    assert "-DGGML_HIP=on" in env["CMAKE_ARGS"] and "-DGPU_TARGETS=gfx1030;gfx1100" in env["CMAKE_ARGS"]


def test_install_records_the_backend(ie):
    config = {}
    ie.update_engine_status(config, "gguf", True, backend="vulkan", build="wheel")
    ie.update_engine_status(config, "ollama", True)
    with open(ie.CONFIG_FILE) as f:
        saved = json.load(f)
    assert saved["gguf"] == {"installed": True, "backend": "vulkan", "build": "wheel"}
    assert saved["ollama"] == {"installed": True}
    ie.update_engine_status(config, "gguf", False, backend="vulkan")
    assert config["gguf"] == {"installed": False}


def checked(ie, monkeypatch, capsys, returncode=0, stdout="GPU_OFFLOAD True\n", stderr="", backend="vulkan"):
    monkeypatch.setattr(ie.subprocess, "run",
                        lambda *a, **k: SimpleNamespace(returncode=returncode, stdout=stdout, stderr=stderr))
    ie.verify_gguf_engine("python", backend)
    return capsys.readouterr().out


VULKAN_INIT = ("ggml_vulkan: Found 1 Vulkan devices:\n"
               "ggml_vulkan: 0 = AMD Radeon PRO Graphics (AMD proprietary driver) | uma: 1 | fp16: 1\n")


def test_verify_shows_the_gpu_and_the_integrated_gpu_note(ie, monkeypatch, capsys):
    out = checked(ie, monkeypatch, capsys, stderr=VULKAN_INIT)
    assert "AMD Radeon PRO Graphics" in out and "GPU offload: on" in out and "Integrated GPU" in out


def test_verify_warns_when_the_build_has_no_gpu(ie, monkeypatch, capsys):
    out = checked(ie, monkeypatch, capsys, stdout="GPU_OFFLOAD False\n")
    assert "cannot use the GPU" in out


def test_verify_reports_a_build_that_does_not_load(ie, monkeypatch, capsys):
    out = checked(ie, monkeypatch, capsys, returncode=3221225501, stderr="Illegal instruction\n")
    assert "does not load: Illegal instruction" in out


VENDORED_ARGSORT = """#include "argsort.cuh"

#ifdef GGML_CUDA_USE_CUB
#    include <cub/cub.cuh>
#    if (CCCL_MAJOR_VERSION >= 3 && CCCL_MINOR_VERSION >= 1)
#        define STRIDED_ITERATOR_AVAILABLE
#    endif
using namespace cub;
#endif  // GGML_CUDA_USE_CUB
"""
VENDORED_TOPK = """#ifdef GGML_CUDA_USE_CUB
#    include <cub/cub.cuh>
#    if (CCCL_MAJOR_VERSION >= 3 && CCCL_MINOR_VERSION >= 2)
#        define CUB_TOP_K_AVAILABLE
using namespace cub;
#    endif  // CCCL_MAJOR_VERSION >= 3 && CCCL_MINOR_VERSION >= 2
#endif      // GGML_CUDA_USE_CUB
"""


class TestSdCppPatch:
    def tree(self, tmp_path):
        cuda = tmp_path / "vendor" / "stable-diffusion.cpp" / "ggml" / "src" / "ggml-cuda"
        cuda.mkdir(parents=True)
        (cuda / "argsort.cu").write_text(VENDORED_ARGSORT)
        (cuda / "top-k.cu").write_text(VENDORED_TOPK)
        (cuda / "other.cu").write_text("// untouched\n")
        return cuda

    def test_patches_both_guards_and_adds_the_include(self, ie, tmp_path):
        cuda = self.tree(tmp_path)
        patched = ie.patch_ggml_cccl(str(tmp_path))
        assert sorted(os.path.basename(p) for p in patched) == ["argsort.cu", "top-k.cu"]
        argsort = (cuda / "argsort.cu").read_text()
        assert ("#    if (CCCL_MAJOR_VERSION > 3 || (CCCL_MAJOR_VERSION == 3 && CCCL_MINOR_VERSION >= 1))\n"
                "#        define STRIDED_ITERATOR_AVAILABLE\n#        include <cuda/iterator>\n#    endif") in argsort
        topk = (cuda / "top-k.cu").read_text()
        assert "CCCL_MINOR_VERSION >= 2))\n#        define CUB_TOP_K_AVAILABLE\n#        include <cuda/iterator>\nusing" in topk

    def test_idempotent(self, ie, tmp_path):
        self.tree(tmp_path)
        ie.patch_ggml_cccl(str(tmp_path))
        assert ie.patch_ggml_cccl(str(tmp_path)) == []

    def test_cuda_architecture(self, ie, monkeypatch):
        monkeypatch.setattr(ie.SystemDiagnostics, "_run", staticmethod(lambda *a, **k: "8.9\n"))
        assert ie.cuda_architecture() == "89"
        monkeypatch.setattr(ie.SystemDiagnostics, "_run", staticmethod(lambda *a, **k: ""))
        assert ie.cuda_architecture() is None

    def test_cuda_plan_targets_this_gpu(self, ie, monkeypatch):
        monkeypatch.setattr(ie.SystemDiagnostics, "detect_gpus", staticmethod(lambda: [NVIDIA]))
        monkeypatch.setattr(ie.shutil, "which", lambda name: "/usr/bin/nvcc" if name == "nvcc" else None)
        monkeypatch.setattr(ie, "cuda_architecture", lambda: "89")
        env = {}
        args, backend = ie.sd_cpp_install_plan(env)
        assert backend == "cuda" and env["CMAKE_ARGS"] == "-DSD_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=89"
