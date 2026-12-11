"""
POST /api/v1/embeddings and the remote embedding provider: a machine without a GPU asks the
Brain Server for vectors instead of loading the model.
"""

from optional_deps import require

require("fastapi")

import httpx
import pytest
from fastapi.testclient import TestClient

from ai.modules.server.app import create_app
from ai.modules.vector_memory import vector_memory as vm


class FakeEmbedder(vm.EmbeddingProvider):
    def embed(self, text):
        return [float(len(text)), 1.0]

    def embed_many(self, texts):
        return [self.embed(t) for t in texts]


@pytest.fixture
def client(hub, tmp_path, monkeypatch):
    monkeypatch.setattr("ai.functions.get_root_directory", lambda: str(tmp_path))
    return TestClient(create_app(hub, {}), client=("192.168.1.50", 50000))


class TestEndpoint:
    def test_embeds_a_list_in_order(self, client, monkeypatch):
        monkeypatch.setattr(vm, "get_embedder", lambda *a, **k: FakeEmbedder())
        r = client.post("/api/v1/embeddings", json={"input": ["a", "abc"]})
        assert r.status_code == 200
        assert [d["embedding"] for d in r.json()["data"]] == [[1.0, 1.0], [3.0, 1.0]]
        assert [d["index"] for d in r.json()["data"]] == [0, 1]

    def test_single_string(self, client, monkeypatch):
        monkeypatch.setattr(vm, "get_embedder", lambda *a, **k: FakeEmbedder())
        assert len(client.post("/api/v1/embeddings", json={"input": "hi"}).json()["data"]) == 1

    def test_only_the_built_in_model(self, client, monkeypatch):
        monkeypatch.setattr(vm, "get_embedder", lambda *a, **k: FakeEmbedder())
        r = client.post("/api/v1/embeddings", json={"input": "x", "model": "someone/huge-model"})
        assert r.status_code == 400

    def test_too_many_texts(self, client, monkeypatch):
        monkeypatch.setattr(vm, "get_embedder", lambda *a, **k: FakeEmbedder())
        assert client.post("/api/v1/embeddings", json={"input": ["x"] * 513}).status_code == 413

    def test_untrusted_network_is_refused(self, hub, tmp_path, monkeypatch):
        monkeypatch.setattr("ai.functions.get_root_directory", lambda: str(tmp_path))
        outside = TestClient(create_app(hub, {}), client=("8.8.8.8", 50000))
        assert outside.post("/api/v1/embeddings", json={"input": "x"}).status_code == 403

    def test_relay_forwards_and_marks_the_request(self, client, monkeypatch):
        sent = {}

        def fake_post(url, json, timeout, headers=None):
            sent.update(url=url, headers=headers)
            return httpx.Response(200, json={"data": [{"index": 0, "embedding": [0.5]}]})

        monkeypatch.setattr(vm, "get_embedder", lambda *a, **k: vm.RemoteEmbeddingProvider("http://brain:9999"))
        monkeypatch.setattr(httpx, "post", fake_post)
        r = client.post("/api/v1/embeddings", json={"input": "x"})
        assert r.json()["data"][0]["embedding"] == [0.5]
        assert sent["url"] == "http://brain:9999/api/v1/embeddings"
        assert sent["headers"] == {"X-Jarvis-Relayed": "1"}

    def test_a_relayed_request_is_not_relayed_again(self, client, monkeypatch):
        monkeypatch.setattr(vm, "get_embedder", lambda *a, **k: vm.RemoteEmbeddingProvider("http://brain:9999"))
        r = client.post("/api/v1/embeddings", json={"input": "x"}, headers={"X-Jarvis-Relayed": "1"})
        assert r.status_code == 508


class TestRemoteProvider:
    def test_batches_and_keeps_order(self, monkeypatch):
        calls = []

        def fake_post(url, json, timeout, headers=None):
            calls.append(len(json["input"]))
            data = [{"index": i, "embedding": [float(len(t))]} for i, t in enumerate(json["input"])]
            return httpx.Response(200, json={"data": list(reversed(data))})

        monkeypatch.setattr(httpx, "post", fake_post)
        provider = vm.RemoteEmbeddingProvider("http://brain:9999/")
        texts = ["x" * (i % 7) for i in range(300)]
        assert provider.embed_many(texts) == [[float(len(t))] for t in texts]
        assert calls == [128, 128, 44]

    def test_server_error_is_a_clear_runtime_error(self, monkeypatch):
        monkeypatch.setattr(httpx, "post", lambda *a, **k: httpx.Response(503, json={"detail": "no model"}))
        with pytest.raises(RuntimeError, match="503.*no model"):
            vm.RemoteEmbeddingProvider("http://brain:9999").embed("x")


class TestChoice:
    @pytest.fixture
    def settings(self, monkeypatch):
        from ai.config import ProgramConfig
        config = ProgramConfig({})
        monkeypatch.setattr(ProgramConfig, "_current", config)
        monkeypatch.setattr(vm, "_EMBEDDERS", {})
        return config

    def test_relay_machine_uses_its_brain_server(self, settings):
        from ai.config import ProgramSetting
        settings.set(ProgramSetting.SERVER_RELAY_URL, "http://server-x:9999")
        embedder = vm.get_embedder()
        assert isinstance(embedder, vm.RemoteEmbeddingProvider) and embedder.base_url == "http://server-x:9999"

    def test_explicit_url_wins_and_local_forces_this_machine(self, settings, monkeypatch):
        from ai.config import ProgramSetting
        settings.set(ProgramSetting.SERVER_RELAY_URL, "http://server-x:9999")
        settings.set(ProgramSetting.VECTOR_EMBEDDING_URL, "http://other:9999")
        assert vm.embedding_url() == "http://other:9999"
        settings.set(ProgramSetting.VECTOR_EMBEDDING_URL, "local")
        assert vm.embedding_url() is None

    def test_brain_server_embeds_locally(self, settings, monkeypatch):
        monkeypatch.setattr(vm, "SentenceTransformerEmbeddingProvider", lambda name: FakeEmbedder())
        assert isinstance(vm.get_embedder(), FakeEmbedder)
