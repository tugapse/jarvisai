"""Tests for 3D mesh model catalog, runner error formatting, and Studio model3d jobs."""

import base64
import time
from unittest.mock import MagicMock, patch

import pytest

from ai.modules.mesh3d.convert import EXPORT_FORMATS, export_mesh3d_file, normalize_export_format
from ai.modules.mesh3d.models import DEFAULT_3D_MODEL, MODELS, get_3d_model, list_3d_models
from ai.modules.mesh3d.runner import _format_worker_error
from ai.modules.server.services.studio_jobs import StudioJobs
from ai.modules.server.services.studio_store import StudioStore


def _png_bytes() -> bytes:
    return b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


def test_list_3d_models_includes_all_hunyuan_variants():
    keys = [m["key"] for m in list_3d_models()]
    assert keys == ["hunyuan3d-2mini", "hunyuan3d-2", "hunyuan3d-2.1"]
    assert DEFAULT_3D_MODEL == "hunyuan3d-2mini"
    assert get_3d_model(None).key == "hunyuan3d-2mini"
    assert get_3d_model("hunyuan3d-2.1").staged_offload is True
    with pytest.raises(ValueError, match="Unknown 3D model"):
        get_3d_model("nonexistent-3d")


def test_format_worker_error_detects_oom():
    msg = _format_worker_error(1, ["Traceback...", "torch.OutOfMemoryError: CUDA out of memory."])
    assert "VRAM" in msg or "GPU memory" in msg


def test_studio_jobs_check_model3d():
    with patch("ai.modules.mesh3d.is_mesh3d_installed", return_value=True):
        StudioJobs.check("model3d", {"prompt": "a medieval sword"})
        StudioJobs.check("model3d", {"ref_images": ["asset:20261228-120000-abcdef"]})
        StudioJobs.check("model3d", {"prompt": "", "ref_images": ["asset:20261228-120000-abcdef"], "model": "hunyuan3d-2"})
        with pytest.raises(ValueError):
            StudioJobs.check("model3d", {"prompt": ""})
        with pytest.raises(ValueError):
            StudioJobs.check("model3d", {"prompt": "sword", "model": "bad-model"})
    with patch("ai.modules.mesh3d.is_mesh3d_installed", return_value=False):
        with pytest.raises(ValueError, match="not installed"):
            StudioJobs.check("model3d", {"prompt": "a medieval sword"})


def test_studio_jobs_runs_model3d_from_ref_asset(tmp_path):
    store = StudioStore(str(tmp_path))
    ref_asset = store.create("upload", {"ref.png": _png_bytes()}, main="ref.png", title="ref")
    hub = MagicMock()
    jobs = StudioJobs(hub, store)

    fake_result = {
        "glb": b"glTF\x02\x00\x00\x00" + b"\x00" * 16,
        "preview": _png_bytes(),
        "model": "hunyuan3d-2",
        "seed": 42,
        "faces": 40000,
        "vertices": 20000,
        "textured": True,
        "seconds": 55.2,
        "shape_seconds": 33.1,
        "paint_seconds": 22.1,
    }

    with patch("ai.modules.mesh3d.generate_mesh3d", return_value=fake_result) as mock_gen:
        job = jobs.submit("model3d", {
            "prompt": "Treasure chest",
            "model": "hunyuan3d-2",
            "ref_images": [f"asset:{ref_asset['id']}"],
            "textured": True,
        })
        deadline = time.time() + 5
        while job.status in ("queued", "running") and time.time() < deadline:
            time.sleep(0.02)

    assert job.status == "done", job.error
    assert job.asset_id is not None
    hub.unload_brain.assert_called_once()
    mock_gen.assert_called_once()

    record = store.get(job.asset_id)
    assert record["kind"] == "model3d"
    assert record["main"].endswith(".glb")
    assert record["preview"] == "preview.png"
    assert record["model"] == "hunyuan3d-2"
    assert record["summary"]["faces"] == 40000
    assert record["summary"]["textured"] is True


def test_studio_jobs_runs_model3d_from_prompt_only(tmp_path):
    store = StudioStore(str(tmp_path))
    hub = MagicMock()
    hub.generate_image.return_value = {
        "model": "images/z-image-turbo",
        "width": 768,
        "height": 768,
        "images": [{"png_b64": base64.b64encode(_png_bytes()).decode("ascii"), "seed": 7}],
    }
    jobs = StudioJobs(hub, store)

    fake_result = {
        "glb": b"glTF\x02\x00\x00\x00" + b"\x00" * 16,
        "preview": _png_bytes(),
        "model": "hunyuan3d-2mini",
        "seed": 99,
        "faces": 30000,
        "vertices": 15000,
        "textured": False,
        "seconds": 28.0,
        "shape_seconds": 28.0,
        "paint_seconds": 0.0,
    }

    with patch("ai.modules.mesh3d.generate_mesh3d", return_value=fake_result):
        job = jobs.submit("model3d", {"prompt": "Cute red dragon", "textured": False})
        deadline = time.time() + 5
        while job.status in ("queued", "running") and time.time() < deadline:
            time.sleep(0.02)

    assert job.status == "done", job.error
    hub.generate_image.assert_called_once()
    record = store.get(job.asset_id)
    assert record["kind"] == "model3d"
    assert "source.png" in record["files"]
    assert "preview.png" in record["files"]
    assert record["main"].endswith(".glb")


def test_export_format_validation_and_glb_passthrough(tmp_path):
    assert EXPORT_FORMATS == ("glb", "fbx", "fbx-ascii", "dae", "obj", "stl", "ply", "gltf")
    assert normalize_export_format(".OBJ") == "obj"
    assert normalize_export_format("FBX") == "fbx"
    assert normalize_export_format("fbx-ascii") == "fbx-ascii"
    assert normalize_export_format("dae") == "dae"
    with pytest.raises(ValueError, match="Unsupported 3D export format"):
        normalize_export_format("usdz")

    glb = tmp_path / "chest.glb"
    payload = b"glTF\x02\x00\x00\x00test"
    glb.write_bytes(payload)
    data, filename, media_type = export_mesh3d_file(str(glb), "glb", stem="chest")
    assert data == payload
    assert filename == "chest.glb"
    assert media_type == "model/gltf-binary"


def test_cli_3d_parser_accepts_export_and_format():
    from ai.cli import parse_args

    with patch("ai.modules.mesh3d.mesh3d_module.is_mesh3d_installed", return_value=True):
        _, args = parse_args(["3d", "--export", "20261228-120000-abcdef", "--format", "obj", "-o", "out.zip"], warn=False)
        assert args.mesh3d_command is True
        assert args.mesh3d_export == "20261228-120000-abcdef"
        assert args.mesh3d_format == "obj"
        assert args.mesh3d_output == "out.zip"

    with patch("ai.modules.mesh3d.mesh3d_module.is_mesh3d_installed", return_value=False):
        with pytest.raises(SystemExit):
            parse_args(["3d", "--list"], warn=False)


def test_fbx_binary_and_ascii_writers_produce_valid_headers():
    from ai.modules.mesh3d.fbx.ascii_writer import write_fbx_ascii
    from ai.modules.mesh3d.fbx.binary_writer import write_fbx_binary
    from ai.modules.mesh3d.fbx.scene_builder import FbxNode, FbxProp

    nodes = [
        FbxNode("FBXHeaderExtension", [], [FbxNode("FBXVersion", [FbxProp("I", 7400)])]),
        FbxNode("Objects", [], [
            FbxNode("Geometry", [FbxProp("L", 1), FbxProp("S", "Box\x00\x01Geometry"), FbxProp("S", "Mesh")], [
                FbxNode("Vertices", [FbxProp("d", [0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0, 0.0])]),
                FbxNode("PolygonVertexIndex", [FbxProp("i", [0, 1, -3])]),
            ]),
        ]),
    ]
    bin_bytes = write_fbx_binary(nodes)
    assert bin_bytes.startswith(b"Kaydara FBX Binary  \x00\x1a\x00")
    ascii_text = write_fbx_ascii(nodes).decode("utf-8")
    assert "; FBX 7.4.0 project file" in ascii_text
    assert 'Geometry::Box' in ascii_text
    assert "Vertices: *9 {" in ascii_text
