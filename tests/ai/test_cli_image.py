"""``ai image``: argument parsing, the request it sends, output file names and the server it picks."""

import base64
import json
from types import SimpleNamespace

import pytest

from ai.cli import build_parser, image


def parse(*argv):
    args = build_parser().parse_args(["image", *argv])
    for key, value in image.DEFAULTS.items():
        if not hasattr(args, key):
            setattr(args, key, value)
    return args


def test_parse_and_request():
    args = parse("a fox", "-o", "fox.png", "--size", "768x1024", "--seed", "4", "-n", "2", "--force",
                 "--model", "images/klein")
    assert args.image_command and args.image_output == "fox.png"
    assert image.build_request(args) == {"prompt": "a fox", "model": "images/klein", "size": "768x1024",
                                         "seed": 4, "n": 2, "on_busy": "force"}


def test_output_paths():
    assert image.output_paths(None, 1, "T") == ["image-T.png"]
    assert image.output_paths("out/fox.png", 2, "T") == ["out/fox-1.png", "out/fox-2.png"]


def test_url_target_is_used_as_is():
    assert image.server_endpoint("http://server-x:9999/") == "http://server-x:9999"


def test_local_server_is_found(monkeypatch):
    from ai.services import local_server
    monkeypatch.setattr(local_server.LocalServerFinder, "servers",
                        lambda self: [{"endpoint": "http://127.0.0.1:9999", "pid": "1"}])
    assert image.server_endpoint(None) == "http://127.0.0.1:9999"


def test_generate_writes_the_png(tmp_path, monkeypatch):
    png = base64.b64encode(b"\x89PNG fake").decode()
    calls = []

    def fake_request(method, url, json=None, timeout=None, headers=None):
        calls.append((method, url, json))
        return SimpleNamespace(status_code=200, json=lambda: {
            "model": "images/z-image-turbo", "width": 1024, "height": 1024, "steps": 8,
            "data": [{"b64_json": png, "seed": 9}], "timings": {"load_s": 0, "generate_s": 10}})

    import httpx
    monkeypatch.setattr(httpx, "request", fake_request)
    out = tmp_path / "fox.png"
    args = parse("a fox", "-o", str(out), "--server", "http://brain:9999")
    with pytest.raises(SystemExit) as done:
        image.image_command(None, args, None)
    assert done.value.code == 0 and out.read_bytes() == b"\x89PNG fake"
    assert calls[0][1] == "http://brain:9999/api/v1/images/generations" and calls[0][2]["prompt"] == "a fox"


def test_missing_prompt_exits(monkeypatch):
    with pytest.raises(SystemExit) as done:
        image.image_command(None, parse("--server", "http://brain:9999"), None)
    assert done.value.code == 2


class TestSprite:
    def parse(self, *argv):
        from ai.cli import sprite
        args = build_parser().parse_args(["sprite", *argv])
        for key, value in sprite.DEFAULTS.items():
            if not hasattr(args, key):
                setattr(args, key, value)
        return args

    def test_walk_request(self):
        from ai.cli import sprite
        body = sprite.build_request(self.parse("a knight", "--seed", "3"), "QUJD")
        assert body == {"prompt": "a knight", "model": "images/sprite-walk", "seed": 3, "ref_images": ["QUJD"]}

    def test_single_request(self):
        from ai.cli import sprite
        assert sprite.build_request(self.parse("a slime", "--single"), None)["model"] == "images/pixel-art"

    def test_slug(self):
        from ai.cli import sprite
        assert sprite.slug("A Knight, with a RED plume!") == "a-knight-with-a-red-plume"

    def test_end_to_end_writes_sheet_json_preview_raw(self, tmp_path, monkeypatch):
        import io
        from PIL import Image
        from ai.cli import sprite
        raw = Image.new("RGB", (512, 512), (250, 250, 250))
        for r in range(4):
            for c in range(4):
                raw.paste((200, 30, 30), (c * 128 + 40, r * 128 + 32, c * 128 + 88, r * 128 + 96))
        buffer = io.BytesIO()
        raw.save(buffer, format="PNG")
        png = base64.b64encode(buffer.getvalue()).decode()
        import httpx
        monkeypatch.setattr(httpx, "request", lambda *a, **k: SimpleNamespace(status_code=200, json=lambda: {
            "model": "images/sprite-walk", "data": [{"b64_json": png, "seed": 5}]}))
        base = tmp_path / "out" / "knight"
        with pytest.raises(SystemExit) as done:
            sprite.sprite_command(None, self.parse("a knight", "-o", str(base), "--server", "http://b:9999"), None)
        assert done.value.code == 0
        sheet = Image.open(f"{base}.png")
        assert sheet.size == (128, 128) and sheet.getpixel((0, 0))[3] == 0 and sheet.getpixel((16, 16))[3] == 255
        assert Image.open(f"{base}@4x.png").size == (512, 512) and Image.open(f"{base}-raw.png").size == (512, 512)
        assert len(json.loads(open(f"{base}.json").read())["frames"]) == 16
