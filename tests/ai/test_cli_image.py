"""``ai image``: argument parsing, the request it sends, output file names and the server it picks."""

import base64
import os
import json
from types import SimpleNamespace

import pytest

from ai.cli import build_parser, image
from optional_deps import needs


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


def test_ref_request_defaults_to_ref_model():
    args = parse("same fox", "--ref", "a.png", "--ref", "b.png")
    assert args.image_ref == ["a.png", "b.png"]
    assert image.build_request(args, ["QUJD", "REVG"]) == {
        "prompt": "same fox", "model": image.REF_MODEL, "ref_images": ["QUJD", "REVG"]}


def test_ref_request_respects_explicit_model():
    args = parse("same fox", "--ref", "a.png", "--model", "images/custom")
    assert image.build_request(args, ["QUJD"]) == {
        "prompt": "same fox", "model": "images/custom", "ref_images": ["QUJD"]}


def test_generate_sends_ref_images(tmp_path, monkeypatch):
    ref1 = tmp_path / "ref1.png"
    ref2 = tmp_path / "ref2.png"
    ref1.write_bytes(b"\x89PNG one")
    ref2.write_bytes(b"\x89PNG two")
    png = base64.b64encode(b"\x89PNG out").decode()
    calls = []

    def fake_request(method, url, json=None, timeout=None, headers=None):
        calls.append(json)
        return SimpleNamespace(status_code=200, json=lambda: {
            "model": image.REF_MODEL, "width": 1024, "height": 1024, "steps": 4,
            "data": [{"b64_json": png, "seed": 11}], "timings": {"load_s": 0, "generate_s": 5}})

    import httpx
    monkeypatch.setattr(httpx, "request", fake_request)
    out = tmp_path / "out.png"
    args = parse("same fox", "--ref", str(ref1), "--ref", str(ref2), "-o", str(out),
                 "--server", "http://brain:9999")
    with pytest.raises(SystemExit) as done:
        image.image_command(None, args, None)
    assert done.value.code == 0 and out.read_bytes() == b"\x89PNG out"
    assert calls[0]["model"] == image.REF_MODEL
    assert calls[0]["ref_images"] == [
        base64.b64encode(b"\x89PNG one").decode(),
        base64.b64encode(b"\x89PNG two").decode(),
    ]


def test_missing_ref_file_exits(tmp_path):
    args = parse("same fox", "--ref", str(tmp_path / "missing.png"), "--server", "http://brain:9999")
    with pytest.raises(SystemExit) as done:
        image.image_command(None, args, None)
    assert done.value.code == 2


class TestSprite:
    def parse(self, *argv):
        from ai.cli import sprite
        args = build_parser().parse_args(["sprite", *argv])
        for key, value in sprite.DEFAULTS.items():
            if not hasattr(args, key):
                setattr(args, key, value)
        return args

    def draw_bodies(self, args, ref=None):
        """The bodies ai sprite would post, stopped before any image is decoded."""
        from ai.cli import sprite
        from ai.core.images.sprite_jobs import make_sprite
        bodies = []

        def draw(body):
            bodies.append(body)
            raise RuntimeError("stop")
        with pytest.raises(RuntimeError):
            make_sprite(sprite.sprite_spec(args, ref), draw)
        return bodies

    def test_walk_request(self):
        body = self.draw_bodies(self.parse("a knight", "--seed", "3"), "QUJD")[0]
        assert body == {"prompt": "a knight", "model": "images/sprite-walk", "seed": 3, "ref_images": ["QUJD"]}

    def test_single_request(self):
        assert self.draw_bodies(self.parse("a slime", "--single"))[0]["model"] == "images/pixel-art"

    def test_slug(self):
        from ai.cli import sprite
        assert sprite.slug("A Knight, with a RED plume!") == "a-knight-with-a-red-plume"

    @needs("PIL")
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


@needs("PIL")  # sprite.table_actions loads ai.core.images.sprites, which imports PIL
class TestSpriteTable:
    def parse(self, *argv):
        from ai.cli import sprite
        args = build_parser().parse_args(["sprite", *argv])
        for key, value in sprite.DEFAULTS.items():
            if not hasattr(args, key):
                setattr(args, key, value)
        return args

    def test_actions(self):
        from ai.cli import sprite
        assert sprite.table_actions(None) == ["idle", "run", "attack", "jump"]
        assert sprite.table_actions("Hurt, die,hurt") == ["hurt", "die"]
        with pytest.raises(ValueError, match="Unknown action"):
            sprite.table_actions("idle,dance")

    def test_end_to_end(self, tmp_path, monkeypatch):
        import io
        from PIL import Image
        from ai.cli import sprite

        def png(height):
            image = Image.new("RGB", (512, 512), (250, 250, 250))
            image.paste((200, 30, 30), (226, 472 - height, 286, 472))
            buffer = io.BytesIO()
            image.save(buffer, format="PNG")
            return base64.b64encode(buffer.getvalue()).decode()

        calls = []

        def fake_request(method, url, json=None, timeout=None, headers=None):
            calls.append(json)
            return SimpleNamespace(status_code=200, json=lambda: {"data": [{"b64_json": png(400), "seed": 1}]})

        import httpx
        monkeypatch.setattr(httpx, "request", fake_request)
        base = tmp_path / "hero"
        args = self.parse("a hero", "--table", "--actions", "idle,jump", "--mirror", "-o", str(base),
                          "--seed", "9", "--server", "http://b:9999")
        with pytest.raises(SystemExit) as done:
            sprite.sprite_command(None, args, None)
        assert done.value.code == 0
        assert len(calls) == 1 + 8 and "ref_images" not in calls[0]
        assert all(c["ref_images"] == [png(400)] for c in calls[1:])  # the base drawn first
        assert all(c["raw_prompt"] and c["model"] == "images/pixel-art" for c in calls)
        assert calls[0]["width"] == 768 and calls[1]["width"] == 512 and calls[1]["seed"] == 10
        sheet = Image.open(f"{base}.png")
        assert sheet.size == (512, 512)  # 4 rows (2 actions + mirrored) x 4 frames of 128
        tags = [t["name"] for t in json.loads(open(f"{base}.json").read())["meta"]["frameTags"]]
        assert tags == ["idle", "jump", "idle_left", "jump_left"]
        assert os.path.isfile(f"{base}.gif") and os.path.isfile(f"{base}-raw/jump-3.png")

    def test_ref_skips_the_base(self, tmp_path, monkeypatch):
        import io
        from PIL import Image
        from ai.cli import sprite
        from ai.core.images.sprite_jobs import make_sprite
        buffer = io.BytesIO()
        Image.new("RGB", (8, 8)).save(buffer, format="PNG")
        b64 = base64.b64encode(buffer.getvalue()).decode()
        calls = []
        monkeypatch.setattr("ai.core.images.sprites.assemble_table",
                            lambda frames, **k: (Image.new("RGBA", (512, 128)), SimpleNamespace(rows=1, cols=4, tags=[])))
        args = self.parse("x", "--table", "--actions", "idle", "--server", "http://b:9999")
        result = make_sprite(sprite.sprite_spec(args, b64),
                             lambda body: calls.append(body) or {"data": [{"b64_json": b64}]})
        assert len(calls) == 4 and all(c["ref_images"] == [b64] for c in calls) and len(result.frames["idle"]) == 4
