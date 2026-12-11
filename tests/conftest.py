# tests/conftest.py

"""
This file is used to configure pytest.

We are adding an import for the 'torch' library here to address a specific
issue related to the 'transformers' library. The 'transformers' library checks
for the availability of 'torch' in a way that can conflict with pytest's test
discovery process, leading to a "ValueError: torch.__spec__ is not set" error.

By importing 'torch' here, we ensure that it is fully loaded and initialized
before pytest begins collecting tests, thus preventing the error. torch comes
with an optional engine: without it there is nothing to work around, and the
tests that need it skip themselves (see optional_deps.py).

Additionally, we use the pytest_configure hook to load the ProgramConfig
before any tests are collected. This is necessary because some modules
access the configuration at import time, which occurs before fixtures are run.
Using pytest_configure ensures the configuration is available when modules
are imported, resolving the "RuntimeError: ProgramConfig not initialized."
"""

import os
import tempfile

try:
    import torch  # noqa: F401
except ImportError:
    pass
from ai.config import ProgramConfig

def pytest_configure(config):
    """
    Loads the program configuration before test collection begins, in a throw-away root
    directory: tests must never read or write the user's real AI_ASSISTANT_DIRECTORY
    (config.json migrations, sessions, logs, knowledge registry).
    """
    os.environ["AI_ASSISTANT_DIRECTORY"] = tempfile.mkdtemp(prefix="ai-tests-")
    # Tests check English texts: never pick up the machine's language.
    os.environ["JARVIS_LOCALE"] = "en-EN"
    ProgramConfig.load()