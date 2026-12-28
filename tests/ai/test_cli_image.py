"""``ai image``: argument parsing, the request it sends, output file names and the server it picks."""

import base64
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from ai.cli import build_parser, image


def parse(*argv):
    with patch("ai.modules.images.images_module.is_images_installed", return_value=True):
        args = build_parser().parse_args(["image", *argv])
    for key, value in image.DEFAULTS.items():
        if not hasattr(args, key):
            setattr(args, key, value)
    return args


def test_image_command_hidden_when_sd_cpp_not_installed():
    with patch("ai.modules.images.images_module.is_images_installed", return_value=False):
        with pytest.raises(SystemExit):
            build_parser().parse_args(["image", "a fox"])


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
