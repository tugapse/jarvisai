import os
import shutil
import subprocess
from types import SimpleNamespace

import pytest

from optional_deps import skip_unless_symlinks
import ai.tools.search.tools as search
from ai.tools.search.tools import _parse_grep_output, _python_grep


def _tree(tmp_path):
    (tmp_path / "src").mkdir(parents=True)
    (tmp_path / "src" / "a.py").write_text("import os\n\ndef load_config():\n    pass\n\n\n\nx = load_config()\n")
    (tmp_path / "src" / "b.txt").write_text("nothing here\nLOAD_CONFIG upper\n")
    (tmp_path / "bin.dat").write_bytes(b"load_config\0\0binary")
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "node_modules" / "c.js").write_text("load_config")
    return tmp_path


def _excluded(path):
    return "/node_modules/" in "/" + path.replace("\\", "/") + "/"


def test_python_grep_output_format(tmp_path):
    root = _tree(tmp_path)
    lines = _python_grep("load_config", str(root), _excluded)
    a, b = str(root / "src" / "a.py"), str(root / "src" / "b.txt")
    assert lines == [
        f"{a}-2-", f"{a}:3:def load_config():", f"{a}-4-    pass",
        "--",
        f"{a}-7-", f"{a}:8:x = load_config()",
        "--",
        f"{b}-1-nothing here", f"{b}:2:LOAD_CONFIG upper",
    ]


@pytest.mark.skipif(not shutil.which("grep"), reason="needs grep")
def test_python_grep_matches_grep(tmp_path):
    root = _tree(tmp_path)
    res = subprocess.run(["grep", "-E", "-n", "-i", "-r", "-H", "-C", "1", "-I",
                          "--exclude-dir=node_modules", "load_config", str(root)],
                         capture_output=True, text=True)
    def groups(lines):
        # Git for Windows' grep joins 'root/src/a.py' with '/' (smart_search turns every '\\' into '/' anyway).
        return sorted("\n".join(lines).replace("\\", "/").split("\n--\n"))
    assert groups(_python_grep("load_config", str(root), _excluded)) == groups(res.stdout.splitlines())


def test_bad_regex_is_searched_as_text(tmp_path):
    (tmp_path / "f.txt").write_text("call foo(\n")
    assert _python_grep("foo(", str(tmp_path), lambda p: False) == [f"{tmp_path / 'f.txt'}:1:call foo("]


def test_smart_search_without_grep(tmp_path, monkeypatch):
    root = _tree(tmp_path)
    monkeypatch.setattr(search.shutil, "which", lambda name: None)
    monkeypatch.setattr(search, "_resolve_path", lambda kwargs: str(root))
    monkeypatch.setattr(search, "get_project_root", lambda: str(root))
    res = search.smart_search(pattern="load_config")
    assert res["status"] == "SUCCESS"
    assert "@ROOT/src/a.py:3:def load_config():" in res["matched_content"]
    assert not any("node_modules" in line or "bin.dat" in line for line in res["matched_content"])


def test_parse_grep_output_keeps_drive_hyphen_and_text_whole():
    out = ("C:\\Users\\me\\my-app/src/a.py\x002-\n"
           "C:\\Users\\me\\my-app/src/a.py\x003:x = d[1:5:2]  # 'C:\\\\tmp\\n'\n"
           "--\n"
           "/srv/my-app/b-1.txt\x0012-a-b: c\n")
    assert _parse_grep_output(out) == [
        ("C:\\Users\\me\\my-app/src/a.py", 2, False, ""),
        ("C:\\Users\\me\\my-app/src/a.py", 3, True, "x = d[1:5:2]  # 'C:\\\\tmp\\n'"),
        None,
        ("/srv/my-app/b-1.txt", 12, False, "a-b: c"),
    ]


def _fake_grep(monkeypatch, root, stdout, returncode=0):
    """smart_search in ``root`` with a grep that prints ``stdout``; returns the recorded calls."""
    calls = []

    def run(cmd, **kwargs):
        calls.append((cmd, kwargs))
        return subprocess.CompletedProcess(cmd, returncode, stdout=stdout, stderr="")

    monkeypatch.setattr(search.shutil, "which", lambda name: "grep")
    monkeypatch.setattr(search, "subprocess", SimpleNamespace(run=run))
    monkeypatch.setattr(search, "_resolve_path", lambda kwargs: str(root))
    monkeypatch.setattr(search, "get_project_root", lambda: str(root))
    return calls


def test_smart_search_rewrites_only_the_path(tmp_path, monkeypatch):
    # Git for Windows' grep joins the folder it was given and the rest with '/' ('C:\...\tmp/my-app/...').
    a, generated = f"{tmp_path}/my-app/src/a.py", f"{tmp_path}/my-app/gen/b.py"
    calls = _fake_grep(monkeypatch, tmp_path, f"{a}\x003:x = 'C:\\\\tmp\\n' + d[1:5:2]\n{a}\x004-pass\n"
                                              f"--\n{generated}\x001:x = 1\n")
    res = search.smart_search(pattern="x", exclude_dirs=["my-app/gen"])  # with a '/': filtered here, not by grep
    assert res["matched_content"] == ["@ROOT/my-app/src/a.py:3:x = 'C:\\\\tmp\\n' + d[1:5:2]",
                                      "@ROOT/my-app/src/a.py-4-pass"]
    cmd, kwargs = calls[0]
    assert "--null" in cmd and kwargs["encoding"] == "utf-8"


def test_smart_search_root_through_a_link(tmp_path, monkeypatch):
    # resolve_path searches the real folder: results are '@ROOT/...' even when the root is a link to it.
    skip_unless_symlinks()
    real = _tree(tmp_path / "real")
    link = tmp_path / "link"
    link.symlink_to(real, target_is_directory=True)
    monkeypatch.setattr(search.shutil, "which", lambda name: None)
    monkeypatch.setattr(search, "_resolve_path", lambda kwargs: os.path.realpath(link))
    monkeypatch.setattr(search, "get_project_root", lambda: str(link))
    assert "@ROOT/src/a.py:3:def load_config():" in search.smart_search(pattern="load_config")["matched_content"]


def test_smart_search_falls_back_to_python_when_grep_fails(tmp_path, monkeypatch):
    root = _tree(tmp_path)
    _fake_grep(monkeypatch, root, "", returncode=2)
    res = search.smart_search(pattern="load_config")
    assert "@ROOT/src/a.py:3:def load_config():" in res["matched_content"]
