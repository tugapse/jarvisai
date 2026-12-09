"""
What a test needs that may be missing: a package from an optional engine, or an OS capability.

A test that needs something missing is skipped with the reason (pytest runs with ``-rfEsx``, so the
reasons are listed at the end of the run) instead of failing at import, erroring or hanging. A test
whose packages are installed always runs.

    from optional_deps import require, needs

    require("fastapi")          # first lines of a module, before the imports that need it:
                                # skips the whole module
    @needs("PIL")               # a test or class whose code imports the package lazily
    def test_sprite(): ...

The reason names the ``ai install`` engine that brings the package (scripts/install_engines.py),
e.g. "missing llama_cpp: install the 'gguf' engine (ai install)".
"""

import functools
import importlib.util
import os
import shutil
import stat
import sys
import tempfile
from typing import List

import pytest

# Import name -> the engines of scripts/install_engines.py that install it.
ENGINE_OF = {
    "llama_cpp": ("gguf",),
    "huggingface_hub": ("gguf", "transformers", "sd_cpp"),
    "torch": ("transformers",),
    "transformers": ("transformers",),
    "chromadb": ("vector_memory",),
    "sentence_transformers": ("vector_memory",),
    "fastapi": ("server_hub",),
    "uvicorn": ("server_hub",),
    "google.genai": ("gemini",),
    "PIL": ("sd_cpp", "gemini"),
    "stable_diffusion_cpp": ("sd_cpp",),
    "ollama": ("ollama",),
    "tqdm": ("ollama",),
    "openai": ("openai",),
}
# Packages no engine installs, and where they come from.
SOURCE_OF = {
    "pytest_mock": "pip install -r requirements_dev.txt",
}


@functools.lru_cache(maxsize=None)
def available(module: str) -> bool:
    """True when ``module`` can be imported (checked without importing it; dotted names too)."""
    if module in sys.modules:
        return sys.modules[module] is not None
    try:
        return importlib.util.find_spec(module) is not None
    except (ImportError, ValueError):  # the parent of a dotted name is missing ("google.genai")
        return False


def missing(*modules: str) -> List[str]:
    """The modules of ``modules`` that cannot be imported."""
    return [m for m in modules if not available(m)]


def reason(modules: List[str]) -> str:
    """Why a test is skipped, naming how to get each missing module."""
    parts = []
    for module in modules:
        if module in SOURCE_OF:
            parts.append(f"missing {module}: {SOURCE_OF[module]}")
        elif module in ENGINE_OF:
            engines = " or ".join(f"'{e}'" for e in ENGINE_OF[module])
            parts.append(f"missing {module}: install the {engines} engine (ai install)")
        else:
            parts.append(f"missing {module}")
    return "; ".join(parts)


def require(*modules: str) -> None:
    """Skips the whole calling module (or the running test/fixture) when a module is missing."""
    __tracebackhide__ = True  # the skip is reported at the caller's line, not here
    lost = missing(*modules)
    if lost:
        pytest.skip(reason(lost), allow_module_level=True)


def needs(*modules: str):
    """A skipif mark for a test or class that needs ``modules``."""
    lost = missing(*modules)
    return pytest.mark.skipif(bool(lost), reason=reason(lost) or "all installed")


# --- OS capabilities -------------------------------------------------------------------------

SYMLINKS_REASON = "cannot create symlinks here (Windows: turn on Developer Mode or run as administrator)"


@functools.lru_cache(maxsize=1)
def can_symlink() -> bool:
    """Whether this process may create symlinks (on Windows it needs a privilege)."""
    folder = tempfile.mkdtemp(prefix="symlink-probe-")
    try:
        target = os.path.join(folder, "target")
        open(target, "w").close()
        os.symlink(target, os.path.join(folder, "link"))
        return True
    except (OSError, NotImplementedError):
        return False
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def skip_unless_symlinks() -> None:
    """Skips the running test or fixture when symlinks cannot be created."""
    __tracebackhide__ = True
    if not can_symlink():
        pytest.skip(SYMLINKS_REASON)


needs_proc = pytest.mark.skipif(not os.path.isdir("/proc/self"), reason="needs /proc (Linux)")
POSIX_FILE_MODES = os.name != "nt"


def assert_private_mode(path) -> None:
    """
    Asserts the file is readable by its owner only (0o600). Windows has no POSIX file modes: the
    test is then skipped here, so keep this the last check (everything before it has run).
    """
    __tracebackhide__ = True
    if not POSIX_FILE_MODES:
        pytest.skip("no POSIX file modes on Windows: the 0o600 check cannot run")
    assert stat.S_IMODE(os.stat(path).st_mode) == 0o600
