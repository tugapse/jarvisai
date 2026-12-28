"""``ai 3d``: generate 3D meshes on the Brain Server and export them to GLB, OBJ, STL, PLY or glTF."""

import base64
import os
import re
import sys
import time
from typing import Optional

import httpx

import ai.functions as func
from ai.cli.base import add_command
from ai.cli.image import server_endpoint
from ai.color import Color
from ai.modules.mesh3d import EXPORT_FORMATS, normalize_export_format
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    return LocaleService.get_instance().get(f"cli.mesh3d.{key}", **kwargs)


NAME = "3d"
HELP = _t("help.mesh3d_generate")
DESCRIPTION = _t("help.mesh3d_description") + "\n"

DEFAULTS = {
    "mesh3d_command": False,
    "mesh3d_prompt": None,
    "mesh3d_output": None,
    "mesh3d_model": None,
    "mesh3d_ref": None,
    "mesh3d_seed": None,
    "mesh3d_no_texture": False,
    "mesh3d_format": "glb",
    "mesh3d_export": None,
    "mesh3d_list": False,
    "mesh3d_server": None,
}

LEGACY = {}

POLL_SECONDS = 1.5
JOB_TIMEOUT = 1800.0


def register(subparsers, parent):
    parser = add_command(
        subparsers,
        NAME,
        HELP,
        DESCRIPTION,
        usage='%(prog)s ["PROMPT"] [OPTIONS]  |  %(prog)s --export ASSET_ID --format obj|stl|ply|gltf|glb',
    )
    parser.set_defaults(mesh3d_command=True)
    parser.add_argument("mesh3d_prompt", metavar="PROMPT", nargs="?", help=_t("label.prompt"))
    parser.add_argument("-o", "--output", dest="mesh3d_output", metavar="FILE", help=_t("label.output"))
    parser.add_argument("--model", dest="mesh3d_model", metavar="NAME", help=_t("label.model"))
    parser.add_argument("--ref", dest="mesh3d_ref", metavar="IMAGE|ASSET", help=_t("label.ref"))
    parser.add_argument("--seed", dest="mesh3d_seed", type=int, help=_t("label.seed"))
    parser.add_argument("--no-texture", dest="mesh3d_no_texture", action="store_true", help=_t("label.no_texture"))
    parser.add_argument(
        "-f",
        "--format",
        dest="mesh3d_format",
        default="glb",
        choices=EXPORT_FORMATS,
        help=_t("label.format", formats=", ".join(EXPORT_FORMATS)),
    )
    parser.add_argument("--export", dest="mesh3d_export", metavar="ASSET_ID", help=_t("label.export_asset"))
    parser.add_argument("--list", dest="mesh3d_list", action="store_true", help=_t("label.list_models"))
    parser.add_argument("--server", dest="mesh3d_server", metavar="PORT|URL", help=_t("label.server"))


def add_legacy(parser):
    pass


def _filename_from_response(response: httpx.Response, fallback: str) -> str:
    header = response.headers.get("content-disposition") or ""
    match = re.search(r'filename="([^"]+)"', header)
    return match.group(1) if match else fallback


def _read_ref_arg(ref: str) -> str:
    if ref.startswith("asset:") or ref.startswith("data:"):
        return ref
    if not os.path.isfile(ref):
        func.error(_t("error.ref_not_found", path=ref))
        sys.exit(1)
    with open(ref, "rb") as f:
        raw = f.read()
    ext = os.path.splitext(ref)[1].lower().lstrip(".")
    mime = "image/jpeg" if ext in ("jpg", "jpeg") else ("image/webp" if ext == "webp" else "image/png")
    return f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}"


def _download_export(endpoint: str, asset_id: str, fmt: str, output: Optional[str]) -> str:
    url = f"{endpoint}/api/v1/studio/assets/{asset_id}/export"
    response = httpx.get(url, params={"format": fmt}, timeout=180.0)
    if response.status_code >= 400:
        func.error(_t("error.export_failed", status=response.status_code, detail=response.text))
        sys.exit(1)
    ext = (
        "obj.zip"
        if fmt == "obj"
        else ("gltf.zip" if fmt == "gltf" else ("dae.zip" if fmt == "dae" else ("ascii.fbx" if fmt == "fbx-ascii" else fmt)))
    )
    default_name = _filename_from_response(response, f"{asset_id}.{ext}")
    path = output or default_name
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    with open(path, "wb") as f:
        f.write(response.content)
    return path


def _list_models(endpoint: str) -> None:
    response = httpx.get(f"{endpoint}/api/v1/studio/3d/models", timeout=30.0)
    if response.status_code >= 400:
        func.error(_t("error.list_failed", status=response.status_code, detail=response.text))
        sys.exit(1)
    for item in response.json():
        default_mark = " (default)" if item.get("default") else ""
        avail = "" if item.get("available") else " [unavailable]"
        func.out(f"  {Color.CYAN}{item['key']}{Color.RESET}{default_mark}{avail} — {item.get('description', '')}")


def mesh3d_command(prog, args, directory_manager):
    if not getattr(args, "mesh3d_command", False):
        return

    endpoint = server_endpoint(getattr(args, "mesh3d_server", None))
    fmt = normalize_export_format(getattr(args, "mesh3d_format", "glb"))

    if getattr(args, "mesh3d_list", False):
        _list_models(endpoint)
        sys.exit(0)

    export_id = getattr(args, "mesh3d_export", None)
    if export_id:
        asset_id = export_id[len("asset:"):] if export_id.startswith("asset:") else export_id
        func.out(_t("status.exporting", asset_id=asset_id, fmt=fmt))
        path = _download_export(endpoint, asset_id, fmt, getattr(args, "mesh3d_output", None))
        func.out(_t("status.saved", GREEN=Color.GREEN, path=path, RESET=Color.RESET))
        sys.exit(0)

    prompt = (getattr(args, "mesh3d_prompt", None) or "").strip()
    ref_arg = getattr(args, "mesh3d_ref", None)
    if not prompt and not ref_arg:
        func.error(_t("error.prompt_or_ref_required"))
        sys.exit(1)

    body = {
        "kind": "model3d",
        "prompt": prompt,
        "textured": not bool(getattr(args, "mesh3d_no_texture", False)),
    }
    if getattr(args, "mesh3d_model", None):
        body["model"] = args.mesh3d_model
    if getattr(args, "mesh3d_seed", None) is not None:
        body["seed"] = args.mesh3d_seed
    if ref_arg:
        body["ref_images"] = [_read_ref_arg(ref_arg)]

    start = time.time()
    response = httpx.post(f"{endpoint}/api/v1/studio/jobs", json=body, timeout=60.0)
    if response.status_code >= 400:
        func.error(_t("error.start_failed", status=response.status_code, detail=response.text))
        sys.exit(1)
    job = response.json()
    job_id = job["id"]
    func.out(_t("status.started", job_id=job_id))

    last_stage = None
    deadline = start + JOB_TIMEOUT
    while time.time() < deadline:
        time.sleep(POLL_SECONDS)
        poll = httpx.get(f"{endpoint}/api/v1/studio/jobs/{job_id}", timeout=30.0)
        if poll.status_code >= 400:
            func.error(_t("error.poll_failed", status=poll.status_code, detail=poll.text))
            sys.exit(1)
        job = poll.json()
        stage = (job.get("progress") or {}).get("stage")
        if stage and stage != last_stage:
            last_stage = stage
            func.out(f"  {Color.DIM}[{stage}] {job.get('elapsed_s', 0)}s{Color.RESET}")
        status = job.get("status")
        if status == "done":
            break
        if status in ("failed", "cancelled"):
            func.error(_t("error.job_failed", error=job.get("error") or status))
            sys.exit(1)
    else:
        func.error(_t("error.timeout"))
        sys.exit(1)

    asset_id = job.get("asset_id")
    if not asset_id:
        func.error(_t("error.no_asset"))
        sys.exit(1)

    path = _download_export(endpoint, asset_id, fmt, getattr(args, "mesh3d_output", None))
    func.out(_t("status.saved", GREEN=Color.GREEN, path=path, RESET=Color.RESET))
    func.out(_t("status.done_summary", DIM=Color.DIM, asset_id=asset_id, fmt=fmt, elapsed=round(time.time() - start, 1), RESET=Color.RESET))
    sys.exit(0)


MAINTENANCE = (mesh3d_command,)
