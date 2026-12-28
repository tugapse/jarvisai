"""The Studio: the asset store, background image jobs and the /api/v1/studio routes (fake hub)."""

from optional_deps import require

require("fastapi")
require("PIL")

import base64
import io
import time

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

from ai.modules.server.routers import images as images_router
from ai.modules.server.routers import studio as studio_router
from ai.modules.server.services.studio_store import AssetNotFound, StudioError, StudioStore


def png_b64(size=512, box=(226, 72, 286, 472)) -> str:
    image = Image.new("RGB", (size, size), (250, 250, 250))
    image.paste((200, 30, 30), box)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return base64.b64encode(buffer.getvalue()).decode()


class FakeHub:
    relay_url = None

    def __init__(self):
        self.calls = []

    def generate_image(self, model, request, on_busy, client):
        self.calls.append((model, dict(request), on_busy, client))
        return {"model": model or "images/z-image-turbo", "images": [{"png_b64": png_b64(), "seed": 7}],
                "width": 512, "height": 512, "steps": 4, "load_s": 0.0, "generate_s": 1.0}


def client_for(hub, tmp_path):
    app = FastAPI()
    app.include_router(images_router.router)
    app.include_router(studio_router.router)
    app.state.brain_hub = hub
    app.state.studio_store = StudioStore(str(tmp_path / "studio"))
    return TestClient(app)


def wait_for(client, job_id, timeout=20.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        job = client.get(f"/api/v1/studio/jobs/{job_id}").json()
        if job["status"] in ("done", "failed", "cancelled"):
            return job
        time.sleep(0.05)
    raise AssertionError("job did not finish")


# --- store ---------------------------------------------------------------------------------------

class TestStore:
    def test_create_list_read_delete(self, tmp_path):
        store = StudioStore(str(tmp_path))
        record = store.create("image", {"a.png": base64.b64decode(png_b64(64))}, main="a.png", prompt="fox")
        assert store.list()[0]["id"] == record["id"] and record["files"] == ["a.png"]
        assert store.resolve_refs([f"asset:{record['id']}", "QUJD"])[1] == "QUJD"
        assert store.read_b64(f"asset:{record['id']}/a.png") == store.read_b64(f"asset:{record['id']}")
        store.delete(record["id"])
        with pytest.raises(AssetNotFound):
            store.get(record["id"])

    def test_refuses_paths_out_of_the_asset(self, tmp_path):
        store = StudioStore(str(tmp_path))
        record = store.create("image", {"a.png": b"\x89PNG"}, main="a.png")
        for name in ("../x", "meta.json", "/etc/passwd"):
            with pytest.raises((StudioError, AssetNotFound)):
                store.file_path(record["id"], name)
        with pytest.raises(StudioError):
            store.get("../../etc")
        with pytest.raises(StudioError):
            store.create("image", {"../evil.png": b"x"}, main="../evil.png")

    def test_upload(self, tmp_path):
        store = StudioStore(str(tmp_path))
        record = store.upload("data:image/png;base64," + png_b64(64), "My Hero.png")
        assert record["kind"] == "upload" and record["main"] == "My-Hero.png"
        with pytest.raises(StudioError):
            store.upload(base64.b64encode(b"not an image").decode())


# --- routes --------------------------------------------------------------------------------------

class TestRoutes:
    @pytest.fixture(autouse=True)
    def _enable_images(self, monkeypatch):
        monkeypatch.setattr("ai.modules.images.images_module.is_images_installed", lambda: True)

    def test_image_job_saves_an_asset(self, tmp_path):
        hub = FakeHub()
        client = client_for(hub, tmp_path)
        response = client.post("/api/v1/studio/jobs", json={"kind": "image", "prompt": "a red fox", "size": "512x512"})
        assert response.status_code == 202
        job = wait_for(client, response.json()["id"])
        assert job["status"] == "done", job
        asset = client.get(f"/api/v1/studio/assets/{job['asset_id']}").json()
        assert asset["kind"] == "image" and asset["main"] == "a-red-fox.png" and asset["seed"] == 7
        file = client.get(f"/api/v1/studio/assets/{asset['id']}/files/{asset['main']}")
        assert file.status_code == 200 and file.content.startswith(b"\x89PNG")
        assert hub.calls[0][3] == "testclient: studio"
        assert client.get(f"/api/v1/studio/assets/{asset['id']}/image").content == file.content

    def test_image_job_with_an_asset_as_reference(self, tmp_path):
        hub = FakeHub()
        client = client_for(hub, tmp_path)
        upload = client.post("/api/v1/studio/assets", json={"image": png_b64(64), "name": "hero.png"}).json()
        response = client.post("/api/v1/studio/jobs", json={"kind": "image", "prompt": "hero in forest",
                                                            "ref_images": [f"asset:{upload['id']}"]})
        job = wait_for(client, response.json()["id"])
        assert job["status"] == "done", job
        assert hub.calls[0][1]["ref_images"][0] == base64.b64encode(
            open(tmp_path / "studio" / upload["id"] / "hero.png", "rb").read()).decode()
        asset = client.get(f"/api/v1/studio/assets/{job['asset_id']}").json()
        assert asset["refs"] == [f"asset:{upload['id']}"]
        assert [a["id"] for a in client.get("/api/v1/studio/assets?kind=upload").json()] == [upload["id"]]

    def test_bad_jobs_are_refused(self, tmp_path):
        client = client_for(FakeHub(), tmp_path)
        assert client.post("/api/v1/studio/jobs", json={"kind": "video", "prompt": "x"}).status_code == 400
        assert client.post("/api/v1/studio/jobs", json={"kind": "sprite", "prompt": "x"}).status_code == 400
        assert client.get("/api/v1/studio/jobs/job-0-0").status_code == 404
        assert client.delete("/api/v1/studio/assets/20260101-000000-abcdef").status_code == 404

    def test_image_api_reads_asset_references(self, tmp_path):
        hub = FakeHub()
        client = client_for(hub, tmp_path)
        upload = client.post("/api/v1/studio/assets", json={"image": png_b64(64)}).json()
        response = client.post("/api/v1/images/generations", json={"prompt": "x", "ref_images": [f"asset:{upload['id']}"]})
        assert response.status_code == 200
        assert hub.calls[0][1]["ref_images"][0].startswith("iVBOR")

    def test_relay_forwards(self, tmp_path, monkeypatch):
        hub = FakeHub()
        hub.relay_url = "http://brain:9999"
        sent = []
        monkeypatch.setattr(studio_router, "_relay", lambda h, r, method, path, body=None: sent.append((method, path, body)) or {"ok": 1})
        client = client_for(hub, tmp_path)
        client.post("/api/v1/studio/jobs", json={"kind": "image", "prompt": "x"})
        client.get("/api/v1/studio/assets?kind=image")
        assert sent[0][:2] == ("POST", "/api/v1/studio/jobs") and sent[0][2]["client"] == "testclient"
        assert sent[1][:2] == ("GET", "/api/v1/studio/assets?kind=image")
