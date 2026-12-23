"""generate_image and make_sprite: files inside the project, the server they pick, refs, errors."""

from optional_deps import require

require("PIL")

import base64
import io
import json
import os

import pytest
from PIL import Image

from ai.tools import base
from ai.tools.images import tools as image_tools


def png_b64(size=512) -> str:
    image = Image.new("RGB", (size, size), (250, 250, 250))
    image.paste((200, 30, 30), (size // 2 - 30, 72, size // 2 + 30, size - 40))
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return base64.b64encode(buffer.getvalue()).decode()


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.setattr(base, "PROJECT_ROOT", str(tmp_path))
    monkeypatch.setattr(image_tools, "_setting", lambda name: "http://brain:9999" if name == "IMAGES_SERVER" else None)
    return tmp_path


@pytest.fixture
def server(monkeypatch):
    calls = []

    def call(method, url, body=None, timeout=30.0):
        calls.append((url, body))
        return {"model": body.get("model") or "images/z-image-turbo", "width": 512, "height": 512,
                "data": [{"b64_json": png_b64(), "seed": 11} for _ in range(body.get("n") or 1)]}
    monkeypatch.setattr("ai.cli.image._call", call)
    return calls


def test_generate_image_saves_in_the_project(project, server):
    result = image_tools.generate_image(prompt="A red fox!", size="512x512")
    assert result["status"] == "SUCCESS" and result["files"] == ["@ROOT/images/a-red-fox.png"]
    assert (project / "images" / "a-red-fox.png").read_bytes().startswith(b"\x89PNG")
    url, body = server[0]
    assert url == "http://brain:9999/api/v1/images/generations" and body["client"] == "agent"


def test_generate_image_count_and_refs(project, server):
    (project / "hero.png").write_bytes(base64.b64decode(png_b64(64)))
    result = image_tools.generate_image(prompt="hero", path="out/hero.png", count=2, ref_images=["hero.png"])
    assert result["files"] == ["@ROOT/out/hero-1.png", "@ROOT/out/hero-2.png"]
    assert server[0][1]["ref_images"][0] == png_b64(64)


def test_generate_image_refuses_paths_outside(project, server):
    assert image_tools.generate_image(prompt="x", path="/etc/x.png")["status"] == "FAILED"
    assert image_tools.generate_image(prompt="x", ref_images=["missing.png"])["status"] == "FAILED"
    assert image_tools.generate_image(prompt="")["status"] == "FAILED"
    assert not server


def test_make_sprite_walk(project, server):
    result = image_tools.make_sprite(description="a knight", path="@ROOT/assets/knight")
    assert result["status"] == "SUCCESS", result
    assert "@ROOT/assets/knight.png" in result["files"] and result["frames"] == 16
    data = json.loads((project / "assets" / "knight.json").read_text())
    assert len(data["frames"]) == 16 and os.path.isfile(project / "assets" / "knight.gif")


def test_make_sprite_table_writes_raw_folder(project, server):
    result = image_tools.make_sprite(description="hero", mode="table", actions="idle", mirror=True)
    assert result["status"] == "SUCCESS", result
    assert "@ROOT/sprites/hero-raw/" in result["files"] and result["animations"] == ["idle", "idle_left"]
    assert len(server) == 5


def test_make_sprite_bad_mode(project, server):
    assert image_tools.make_sprite(description="x", mode="dance")["status"] == "FAILED"


def test_brain_server_run_is_refused(tmp_path, monkeypatch):
    monkeypatch.setattr(image_tools, "_setting", lambda name: None)
    with base.project_root(str(tmp_path)):
        result = image_tools.generate_image(prompt="x")
    assert result["status"] == "FAILED" and "Brain Server itself" in result["error"]


def test_relay_draws_on_its_brain(monkeypatch):
    monkeypatch.setattr(image_tools, "_setting", lambda name: "http://brain:9999/" if name == "SERVER_RELAY_URL" else None)
    assert image_tools.image_server() == "http://brain:9999"


def test_chat_command_parsing(tmp_path, monkeypatch):
    from ai.agents.chat_ui import image_commands
    monkeypatch.chdir(tmp_path)
    (tmp_path / "hero.png").write_bytes(b"\x89PNG")
    assert image_commands.split_refs("the same hero @hero.png in a forest @notes.md") == (
        "the same hero in a forest @notes.md", ["hero.png"])
    assert image_commands.parse_sprite("table idle,run mirror a knight @hero.png") == {
        "mode": "table", "actions": "idle,run", "mirror": True, "description": "a knight", "ref_image": "hero.png"}
    assert image_commands.parse_sprite("a slime") == {"description": "a slime"}


def test_tool_line_shows_files():
    from ai.agents.chat_ui.renderer import summarize_params, summarize_result
    assert summarize_params("make_sprite", {"description": "a knight", "mode": "table"}) == "table: a knight"
    assert summarize_result({"status": "SUCCESS", "files": ["@ROOT/a.png", "@ROOT/a.json"]}) == (True, "a.png, a.json")
