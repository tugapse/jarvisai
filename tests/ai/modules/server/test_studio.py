"""The Studio: sprite_jobs, the asset store, the jobs and the /api/v1/studio routes (fake hub)."""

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

from ai.core.images.sprite_jobs import SpriteCancelled, SpriteSpec, make_sprite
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


# --- sprite_jobs ---------------------------------------------------------------------------------

class TestSpriteJobs:
    def test_spec_checks(self):
        with pytest.raises(ValueError):
            SpriteSpec(prompt="x", mode="dance").check()
        with pytest.raises(ValueError):
            SpriteSpec(prompt="x", mode="table", actions=["fly"]).check()
        with pytest.raises(ValueError):
            SpriteSpec(prompt=" ").check()
        assert SpriteSpec(prompt="x", mode="table", actions=["idle"]).total_images() == 5
        assert SpriteSpec(prompt="x", mode="table", actions=["idle"], ref_b64="AA").total_images() == 4

    def test_defaults_per_mode(self):
        table = SpriteSpec(prompt="x", mode="table").resolved()
        assert (table.palette, table.tolerance, table.model) == (32, 40.0, "images/pixel-art")
        walk = SpriteSpec(prompt="x").resolved()
        assert (walk.palette, walk.tolerance, walk.model) == (24, 48.0, "images/sprite-walk")

    def test_walk_files_and_progress(self):
        events = []
        result = make_sprite(SpriteSpec(prompt="a knight"),
                             lambda body: {"model": "images/sprite-walk", "data": [{"b64_json": png_b64(), "seed": 3}]},
                             events.append)
        files = result.files("knight")
        assert set(files) == {"knight.png", "knight.json", "knight@4x.png", "knight.gif", "knight-raw.png"}
        assert [e["stage"] for e in events] == ["draw", "assemble"]
        assert result.summary()["frames"] == 16 and result.seed == 3

    def test_table_progress_and_cancel(self):
        events = []

        def progress(event):
            events.append(event)
            if event.get("done") == 2:
                raise SpriteCancelled()
        with pytest.raises(SpriteCancelled):
            make_sprite(SpriteSpec(prompt="hero", mode="table", actions=["idle"]),
                        lambda body: {"data": [{"b64_json": png_b64()}]}, progress)
        assert [e["stage"] for e in events] == ["base", "frame", "frame"]
        assert events[1]["total"] == 5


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

    def test_sprite_job_with_an_asset_as_reference(self, tmp_path):
        hub = FakeHub()
        client = client_for(hub, tmp_path)
        upload = client.post("/api/v1/studio/assets", json={"image": png_b64(64), "name": "hero.png"}).json()
        response = client.post("/api/v1/studio/jobs", json={"kind": "sprite", "prompt": "hero", "mode": "table",
                                                            "actions": "idle", "ref": f"asset:{upload['id']}"})
        job = wait_for(client, response.json()["id"])
        assert job["status"] == "done", job
        assert len(hub.calls) == 4  # the reference is the base: no base drawn
        assert hub.calls[0][1]["ref_images"][0] == base64.b64encode(
            open(tmp_path / "studio" / upload["id"] / "hero.png", "rb").read()).decode()
        asset = client.get(f"/api/v1/studio/assets/{job['asset_id']}").json()
        assert asset["refs"] == [f"asset:{upload['id']}"] and asset["preview"] == "hero.gif"
        assert "hero-raw/base.png" not in asset["files"] and "hero-raw/idle-0.png" in asset["files"]
        assert [a["id"] for a in client.get("/api/v1/studio/assets?kind=upload").json()] == [upload["id"]]

    def test_bad_jobs_are_refused(self, tmp_path):
        client = client_for(FakeHub(), tmp_path)
        assert client.post("/api/v1/studio/jobs", json={"kind": "video", "prompt": "x"}).status_code == 400
        assert client.post("/api/v1/studio/jobs", json={"kind": "sprite", "prompt": "x", "mode": "table",
                                                        "actions": ["fly"]}).status_code == 400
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
        client.get("/api/v1/studio/assets?kind=sprite")
        assert sent[0][:2] == ("POST", "/api/v1/studio/jobs") and sent[0][2]["client"] == "testclient"
        assert sent[1][:2] == ("GET", "/api/v1/studio/assets?kind=sprite")
        client.get("/api/v1/studio/rig-actions")
        assert sent[2][:2] == ("GET", "/api/v1/studio/rig-actions")

    def test_rig_actions(self, tmp_path):
        client = client_for(FakeHub(), tmp_path)
        data = client.get("/api/v1/studio/rig-actions").json()
        names = [a["name"] for a in data["actions"]]
        assert names[:2] == ["idle", "walk"] and "attack" in data["defaults"] and data["errors"] == []
        attack = next(a for a in data["actions"] if a["name"] == "attack")
        assert attack["weapons"] == ["bow", "staff", "sword"] and attack["source"] == "system"
        assert attack["weapon_frames"]["bow"] == 6

    def test_rig_action_editing(self, tmp_path, monkeypatch):
        from ai.core.images.rig import actions
        monkeypatch.setattr(actions, "user_dir", lambda: str(tmp_path / "actions"))
        client = client_for(FakeHub(), tmp_path)
        idle = client.get("/api/v1/studio/rig-actions/idle").json()
        assert idle["source"] == "system" and len(idle["frames"]) == 4
        assert client.get("/api/v1/studio/rig-actions/nope").status_code == 404
        draft = {"description": "Waves", "frames": [{"weapon_hand": [6, -8]}, {"tilt": 10}]}
        saved = client.put("/api/v1/studio/rig-actions/wave", json=draft).json()
        assert saved["source"] == "user" and saved["name"] == "wave"
        assert "wave" in [a["name"] for a in client.get("/api/v1/studio/rig-actions").json()["actions"]]
        bad = client.put("/api/v1/studio/rig-actions/wave", json={"frames": [{"effect": "boom"}]})
        assert bad.status_code == 400 and "effect" in bad.json()["detail"]
        preview = client.post("/api/v1/studio/rig-actions/preview", json={"action": draft, "weapon": "bow"}).json()
        assert len(preview["frames"]) == 2
        assert client.delete("/api/v1/studio/rig-actions/wave").json() == {"deleted": "wave"}
        assert client.delete("/api/v1/studio/rig-actions/idle").status_code == 404
