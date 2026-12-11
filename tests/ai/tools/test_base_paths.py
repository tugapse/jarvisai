"""
resolve_path keeps every tool path inside PROJECT_ROOT.
"""

import os

import pytest

import ai.tools.base as base
from optional_deps import skip_unless_symlinks


@pytest.fixture
def root(tmp_path, monkeypatch):
    ws = tmp_path / "ws"
    ws.mkdir()
    monkeypatch.setattr(base, "PROJECT_ROOT", str(ws))
    return ws


@pytest.mark.parametrize("path", ["a.txt", "@ROOT/a.txt", "sub/../a.txt", "@ROOT", "."])
def test_paths_inside_are_allowed(root, path):
    assert os.path.realpath(base.resolve_path({"path": path})).startswith(os.path.realpath(root))


@pytest.mark.parametrize("path", ["../x", "/etc/passwd", "@ROOT/../x"])
def test_paths_outside_are_denied(root, path):
    with pytest.raises(PermissionError):
        base.resolve_path({"path": path})


def test_sibling_folder_sharing_the_prefix_is_denied(root, tmp_path):
    # Before: a plain startswith let /tmp/.../ws2 pass as inside /tmp/.../ws.
    (tmp_path / "ws2").mkdir()
    with pytest.raises(PermissionError):
        base.resolve_path({"path": "../ws2/x"})


def test_symlink_pointing_outside_is_denied(root, tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    skip_unless_symlinks()
    os.symlink(outside, root / "link")
    with pytest.raises(PermissionError):
        base.resolve_path({"path": "link/secret.txt"})


# --- output paths: what agents see ---

def test_output_paths_are_relative_to_the_root(root):
    assert base.sanitize_output_path(str(root / "sub" / "a.txt")) == "@ROOT/sub/a.txt"
    assert base.sanitize_output_path(str(root)) == "@ROOT"
    assert base.sanitize_output_path(base.resolve_path({"path": "@ROOT/sub/a.txt"})) == "@ROOT/sub/a.txt"


def test_output_path_of_a_sibling_sharing_the_prefix_is_external(root, tmp_path):
    # Before: a plain startswith turned /tmp/.../ws2/x into '@ROOT/../ws2/x'.
    assert base.sanitize_output_path(str(tmp_path / "ws2" / "x")) == "EXTERNAL_PATH"


@pytest.mark.skipif(os.name != "nt", reason="Windows paths ignore case")
def test_output_paths_ignore_case_on_windows(root):
    assert base.sanitize_output_path(str(root).swapcase() + "\\a.txt") == "@ROOT/a.txt"


def test_output_paths_under_a_linked_root(root, tmp_path, monkeypatch):
    # resolve_path works under the root's real path: those paths are still '@ROOT/...'.
    skip_unless_symlinks()
    link = tmp_path / "link"
    os.symlink(root, link, target_is_directory=True)
    monkeypatch.setattr(base, "PROJECT_ROOT", str(link))
    assert base.sanitize_output_path(base.resolve_path({"path": "a.txt"})) == "@ROOT/a.txt"


def _windows_short_name(path) -> str:
    import ctypes
    buffer = ctypes.create_unicode_buffer(32768)
    size = ctypes.windll.kernel32.GetShortPathNameW(str(path), buffer, len(buffer))
    return buffer.value if size else str(path)


@pytest.mark.skipif(os.name != "nt", reason="8.3 short names are a Windows thing")
def test_output_paths_under_a_short_name_root(root, monkeypatch):
    # A root like C:\Users\FABIOA~1\... (tempfile, some launchers): realpath gives the long name.
    short = _windows_short_name(root)
    if short == str(root):
        pytest.skip("this volume has no 8.3 short names")
    monkeypatch.setattr(base, "PROJECT_ROOT", short)
    assert base.sanitize_output_path(base.resolve_path({"path": "a.txt"})) == "@ROOT/a.txt"
