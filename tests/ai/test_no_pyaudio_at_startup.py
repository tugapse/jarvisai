"""PyAudio belongs to the voice engine: the program must start without it."""

import subprocess
import sys
from pathlib import Path

SRC = str(Path(__file__).resolve().parents[2] / "src")


def test_program_imports_without_pyaudio():
    # sys.modules["pyaudio"] = None makes any "import pyaudio" fail, as if it were not installed.
    code = ("import sys; sys.modules['pyaudio'] = None; sys.path.insert(0, %r); "
            "import ai.main, ai.program, ai.modules.voice.base_module, ai.modules.voice.microphone" % SRC)
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120)
    assert result.returncode == 0, result.stderr
