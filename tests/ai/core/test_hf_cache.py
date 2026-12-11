import json
import os
import socket
import sys
import types

import pytest

from ai.core import hf_cache
from optional_deps import needs, skip_unless_symlinks
from ai.core.hf_cache import (
    ModelNotCachedError,
    find_local_snapshot,
    load_pretrained,
    offline_forced,
    resolve_model,
)

HF_ENV_VARS = ("HF_HOME", "HF_HUB_CACHE", "HUGGINGFACE_HUB_CACHE", "XDG_CACHE_HOME",
               "HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE")


@pytest.fixture
def hf_home(tmp_path, monkeypatch):
    """Isolated HF_HOME (and HOME) so the real user cache is never consulted."""
    for var in HF_ENV_VARS:
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    home = tmp_path / "hf"
    monkeypatch.setenv("HF_HOME", str(home))
    return home


@pytest.fixture
def no_network(monkeypatch):
    """Any DNS lookup or socket connect fails the test."""
    def blocked(*args, **kwargs):
        raise AssertionError(f"network access attempted: {args!r}")
    monkeypatch.setattr(socket, "getaddrinfo", blocked)
    monkeypatch.setattr(socket.socket, "connect", blocked)


def make_snapshot(hub, repo_id, revision="abc123", files=None, ref=True):
    """Builds a hub-cache layout with snapshot files symlinked to blobs, like huggingface_hub."""
    skip_unless_symlinks()
    repo_dir = hub / ("models--" + repo_id.replace("/", "--"))
    snapshot = repo_dir / "snapshots" / revision
    blobs = repo_dir / "blobs"
    snapshot.mkdir(parents=True)
    blobs.mkdir(exist_ok=True)
    if files is None:
        files = {"config.json": "{}", "model.safetensors": "weights"}
    for name, content in files.items():
        target = snapshot / name
        target.parent.mkdir(parents=True, exist_ok=True)
        if content is None:
            target.symlink_to(blobs / f"missing-{name.replace('/', '_')}")
            continue
        blob = blobs / f"{revision}-{name.replace('/', '_')}"
        blob.write_text(content)
        target.symlink_to(blob)
    if ref:
        (repo_dir / "refs").mkdir(exist_ok=True)
        (repo_dir / "refs" / "main").write_text(revision)
    return snapshot


@pytest.mark.parametrize("value,expected", [("1", True), ("true", True), ("YES", True),
                                            ("0", False), ("", False), ("no", False)])
def test_offline_forced_reads_both_env_vars(monkeypatch, value, expected):
    for var in ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE"):
        monkeypatch.delenv("HF_HUB_OFFLINE", raising=False)
        monkeypatch.delenv("TRANSFORMERS_OFFLINE", raising=False)
        monkeypatch.setenv(var, value)
        assert offline_forced() is expected


def test_existing_directory_is_used_as_is(hf_home, tmp_path):
    model_dir = tmp_path / "my-model"
    model_dir.mkdir()
    resolved = resolve_model(str(model_dir))
    assert resolved.name_or_path == str(model_dir.resolve())
    assert resolved.local_files_only is True
    assert resolved.source == hf_cache.SOURCE_PATH


def test_cached_snapshot_is_resolved_to_absolute_path(hf_home):
    snapshot = make_snapshot(hf_home / "hub", "org/model")
    resolved = resolve_model("org/model")
    assert resolved.name_or_path == str(snapshot.resolve())
    assert os.path.isabs(resolved.name_or_path)
    assert resolved.local_files_only is True
    assert resolved.source == hf_cache.SOURCE_CACHE


def test_hf_hub_cache_env_var_is_searched(hf_home, tmp_path, monkeypatch):
    custom = tmp_path / "custom-hub"
    snapshot = make_snapshot(custom, "org/model")
    monkeypatch.setenv("HF_HUB_CACHE", str(custom))
    assert find_local_snapshot("org/model") == snapshot.resolve()


def test_short_name_uses_default_org(hf_home):
    snapshot = make_snapshot(hf_home / "hub", "sentence-transformers/all-MiniLM-L6-v2")
    assert find_local_snapshot("all-MiniLM-L6-v2") is None
    assert find_local_snapshot("all-MiniLM-L6-v2", default_org="sentence-transformers") == snapshot.resolve()


def test_refs_main_snapshot_is_preferred(hf_home):
    hub = hf_home / "hub"
    main = make_snapshot(hub, "org/model", revision="main111")
    other = make_snapshot(hub, "org/model", revision="newer222", ref=False)
    os.utime(other, (main.stat().st_mtime + 100,) * 2)
    assert find_local_snapshot("org/model") == main.resolve()


@pytest.mark.parametrize("files", [
    {},
    {"config.json": "{}"},
    {"config.json": "{}", "model.safetensors": None},
    {"config.json": "{}", "model.safetensors": ""},
    {"model.safetensors": "weights"},
    {"config.json": "{}",
     "model.safetensors.index.json": json.dumps({"weight_map": {"a": "model-00001.safetensors",
                                                                 "b": "model-00002.safetensors"}}),
     "model-00001.safetensors": "w1"},
], ids=["empty", "no-weights", "dangling-symlink", "zero-byte-weights", "no-config", "missing-shard"])
def test_incomplete_snapshots_are_ignored(hf_home, files):
    make_snapshot(hf_home / "hub", "org/model", files=files)
    assert find_local_snapshot("org/model") is None


def test_sharded_snapshot_with_all_shards_is_complete(hf_home):
    files = {"config.json": "{}",
             "model.safetensors.index.json": json.dumps({"weight_map": {"a": "model-00001.safetensors",
                                                                         "b": "model-00002.safetensors"}}),
             "model-00001.safetensors": "w1", "model-00002.safetensors": "w2"}
    snapshot = make_snapshot(hf_home / "hub", "org/model", files=files)
    assert find_local_snapshot("org/model") == snapshot.resolve()


def test_incomplete_snapshot_falls_back_to_older_complete_one(hf_home):
    hub = hf_home / "hub"
    complete = make_snapshot(hub, "org/model", revision="old", ref=False)
    make_snapshot(hub, "org/model", revision="new", files={"config.json": "{}"})
    assert find_local_snapshot("org/model") == complete.resolve()


def test_required_files_override_default_validation(hf_home):
    snapshot = make_snapshot(hf_home / "hub", "Qwen/tok", files={"tokenizer_config.json": "{}"})
    assert find_local_snapshot("Qwen/tok") is None
    assert find_local_snapshot("Qwen/tok", required_files=("tokenizer_config.json",)) == snapshot.resolve()


def test_missing_model_goes_remote_when_online(hf_home):
    resolved = resolve_model("org/absent")
    assert resolved.name_or_path == "org/absent"
    assert resolved.local_files_only is False
    assert resolved.source == hf_cache.SOURCE_REMOTE


@pytest.mark.parametrize("var", ["HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE"])
def test_missing_model_fails_clearly_when_offline(hf_home, monkeypatch, var):
    monkeypatch.setenv(var, "1")
    with pytest.raises(ModelNotCachedError, match="org/absent.*not in the local Hugging Face cache"):
        resolve_model("org/absent")


def test_load_pretrained_uses_snapshot_without_network(hf_home, no_network):
    snapshot = make_snapshot(hf_home / "hub", "org/model")
    calls = []

    def loader(name, **kwargs):
        calls.append((name, kwargs))
        return "model"

    assert load_pretrained(loader, "org/model", trust_remote_code=True) == "model"
    assert calls == [(str(snapshot.resolve()), {"local_files_only": True, "trust_remote_code": True})]


def test_load_pretrained_allows_download_when_not_cached(hf_home):
    calls = []
    load_pretrained(lambda name, **kw: calls.append((name, kw)), "org/model")
    assert calls == [("org/model", {"local_files_only": False})]


def test_load_pretrained_retries_remote_when_cached_copy_is_broken(hf_home):
    snapshot = make_snapshot(hf_home / "hub", "org/model")
    calls = []

    def loader(name, **kwargs):
        calls.append((name, kwargs["local_files_only"]))
        if kwargs["local_files_only"]:
            raise OSError("corrupt")
        return "model"

    assert load_pretrained(loader, "org/model") == "model"
    assert calls == [(str(snapshot.resolve()), True), ("org/model", False)]


def test_load_pretrained_does_not_retry_when_offline(hf_home, monkeypatch):
    make_snapshot(hf_home / "hub", "org/model")
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")

    def loader(name, **kwargs):
        raise OSError("corrupt")

    with pytest.raises(OSError, match="corrupt"):
        load_pretrained(loader, "org/model")


def test_explicit_local_files_only_is_honoured(hf_home):
    calls = []
    load_pretrained(lambda name, **kw: calls.append((name, kw)), "org/absent", local_files_only=True)
    assert calls == [("org/absent", {"local_files_only": True})]


@needs("transformers")
def test_transformers_loads_cached_snapshot_with_dns_blocked(hf_home, no_network):
    import transformers
    snapshot = make_snapshot(hf_home / "hub", "org/tiny", files={
        "config.json": json.dumps({"model_type": "bert", "hidden_size": 8}),
        "model.safetensors": "weights",
    })
    config = load_pretrained(transformers.AutoConfig.from_pretrained, "org/tiny")
    assert config.hidden_size == 8
    assert config._name_or_path == str(snapshot.resolve())


def test_embedding_provider_loads_from_cache_without_touching_env(hf_home, monkeypatch, no_network):
    snapshot = make_snapshot(hf_home / "hub", "sentence-transformers/all-MiniLM-L6-v2")
    calls = []

    class FakeSentenceTransformer:
        def __init__(self, name, **kwargs):
            calls.append((name, kwargs))

    monkeypatch.setitem(sys.modules, "sentence_transformers",
                        types.SimpleNamespace(SentenceTransformer=FakeSentenceTransformer))
    from ai.modules.vector_memory.vector_memory import SentenceTransformerEmbeddingProvider

    provider = SentenceTransformerEmbeddingProvider()
    assert provider.model_name == "all-MiniLM-L6-v2"
    assert calls == []                      # nothing loads until the model is used
    provider.model
    provider.model
    assert calls == [(str(snapshot.resolve()), {"local_files_only": True})]
    assert "HF_HUB_OFFLINE" not in os.environ
    assert "TRANSFORMERS_OFFLINE" not in os.environ


@needs("torch")
def test_vibe_text_tokenizer_cache_check(hf_home, tmp_path):
    from ai.modules.voice.vibe_module import VibeVoiceModule

    model_dir = tmp_path / "vibe"
    model_dir.mkdir()
    (model_dir / "preprocessor_config.json").write_text(
        json.dumps({"language_model_pretrained_name": "Qwen/Qwen2.5-0.5B"}))
    source = resolve_model(str(model_dir))

    assert VibeVoiceModule._text_tokenizer_cached(source) is False
    make_snapshot(hf_home / "hub", "Qwen/Qwen2.5-0.5B", files={"tokenizer_config.json": "{}"})
    assert VibeVoiceModule._text_tokenizer_cached(source) is True
