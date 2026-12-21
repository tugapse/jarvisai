"""``ai image``: generate images on the Brain Server (stable-diffusion.cpp image models)."""
import os
from typing import List, Optional

from httpx import Response

from ai.cli.base import add_command
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    return LocaleService.get_instance().get(f"cli.image.{key}", **kwargs)


NAME = "image"
HELP = _t("help.image_generate")
DESCRIPTION = (_t("help.image_description") + "\n")

DEFAULTS = {"image_command": False, "image_prompt": None, "image_output": None, "image_model": None,
            "image_size": None, "image_steps": None, "image_cfg": None, "image_seed": None,
            "image_negative": None, "image_count": None, "image_ref": None, "image_list": False,
            "image_server": None, "image_force": False}

LEGACY = {}

REF_MODEL = "images/flux2-klein-4b"
GENERATE_TIMEOUT = 1800.0  # seconds: the first request downloads and loads the model


def register(subparsers, parent):
    parser = add_command(subparsers, NAME, HELP, DESCRIPTION, usage='%(prog)s "PROMPT" [OPTIONS]')
    parser.set_defaults(image_command=True)
    parser.add_argument("image_prompt", metavar="PROMPT", nargs="?", help=_t("label.prompt"))
    parser.add_argument("-o", "--output", dest="image_output", metavar="FILE",
                        help=_t("label.output"))
    parser.add_argument("--model", dest="image_model", metavar="NAME", help=_t("label.model"))
    parser.add_argument("--size", dest="image_size", metavar="WxH", help=_t("label.size"))
    parser.add_argument("--steps", dest="image_steps", type=int, help=_t("label.steps"))
    parser.add_argument("--cfg", dest="image_cfg", type=float, help=_t("label.cfg_scale"))
    parser.add_argument("--seed", dest="image_seed", type=int, help=_t("label.seed"))
    parser.add_argument("--negative", dest="image_negative", metavar="TEXT", help=_t("label.negative_prompt"))
    parser.add_argument("-n", dest="image_count", type=int, help=_t("label.image_count"))
    parser.add_argument("--ref", dest="image_ref", action="append", metavar="IMAGE",
                        help=_t("label.ref"))
    parser.add_argument("--force", dest="image_force", action="store_true",
                        help=_t("label.force"))
    parser.add_argument("--list", dest="image_list", action="store_true", help=_t("label.list_models"))
    parser.add_argument("--server", dest="image_server", metavar="PORT|URL",
                        help=_t("label.server"))


def add_legacy(parser):
    pass


def server_endpoint(target: Optional[str]) -> str:
    """A URL as given; otherwise the local server (the only one, or the one on port ``target``)."""
    if target and "://" in target:
        return target.rstrip("/")
    from ai.services.local_server import LocalServerFinder
    from ai.services.server_control import ServerControlError, pick_server
    try:
        return pick_server(LocalServerFinder().servers(), target)["endpoint"].rstrip("/")
    except ServerControlError as e:
        raise ServerControlError(_t("error.server_connection_issue", e=e)) from e


def output_paths(output: Optional[str], count: int, stamp: str) -> List[str]:
    base = output or f"image-{stamp}.png"
    if count <= 1:
        return [base]
    root, ext = os.path.splitext(base)
    return [f"{root}-{i}{ext or '.png'}" for i in range(1, count + 1)]


def read_ref_images(paths: Optional[List[str]]) -> Optional[List[str]]:
    if not paths:
        return None
    import base64
    encoded = []
    for path in paths:
        try:
            with open(path, "rb") as f:
                encoded.append(base64.b64encode(f.read()).decode("ascii"))
        except OSError as e:
            raise OSError(_t("error.cannot_read_ref", path=path, e=e)) from e
    return encoded


def build_request(args, ref_images: Optional[List[str]] = None) -> dict:
    model = args.image_model or (REF_MODEL if ref_images else None)
    body = {"prompt": args.image_prompt, "model": model, "size": args.image_size,
            "steps": args.image_steps, "cfg_scale": args.image_cfg, "seed": args.image_seed,
            "negative_prompt": args.image_negative, "n": args.image_count,
            "ref_images": ref_images or None,
            "on_busy": "force" if args.image_force else None}
    return {k: v for k, v in body.items() if v is not None}


def _call(method: str, url: str, body: Optional[dict] = None, timeout: float = 30.0):
    import httpx
    from ai.services.locale_service import language_headers
    from ai.services.server_control import ServerControlError
    try:
        response: Response = httpx.request(method, url, json=body, timeout=timeout, headers={"X-Jarvis-Client": "cli", **language_headers()})
    except httpx.HTTPError as e:
        raise ServerControlError(_t("error.network_timeout", url=url, e=e)) from e
    if response.status_code >= 400:
        try:
            detail = response.json().get("detail")
        except Exception:
            detail = response.text
        if response.status_code == 404 and not detail:
            detail = _t("error.no_image_generation_support")
        raise ServerControlError(f"{url}: {detail or f'HTTP {response.status_code}'}")
    return response.json()


def image_command(prog, args, directory_manager) -> None:
    """``ai image``: lists the image models or generates images, then exits."""
    if not getattr(args, "image_command", False):
        return
    import base64
    import sys
    import time

    import ai.functions as func
    from ai.color import Color
    from ai.services.server_control import ServerControlError

    try:
        endpoint = server_endpoint(args.image_server)
        if args.image_list:
            models = _call("GET", f"{endpoint}/api/v1/images/models")
            if not models:
                func.out(_t("status.no_models_found", endpoint=endpoint))
            for model in models:
                mark = f"  {Color.DIM}(default){Color.RESET}" if model.get("default") else ""
                func.out(f"  {Color.CYAN}{model['key']}{Color.RESET}  {model.get('model_name', '')}{mark}")
            sys.exit(0)
        if not args.image_prompt:
            func.error(_t("error.missing_prompt"))
            sys.exit(2)
        try:
            ref_images = read_ref_images(args.image_ref)
        except OSError as e:
            func.error(str(e))
            sys.exit(2)
        func.log(f"Generating on {endpoint} (the first image also loads the model)...")
        start = time.time()
        result = _call("POST", f"{endpoint}/api/v1/images/generations", build_request(args, ref_images), GENERATE_TIMEOUT)
    except ServerControlError as e:
        func.error(str(e))
        sys.exit(1)

    images = result.get("data") or []
    paths = output_paths(args.image_output, len(images), time.strftime("%Y%m%d-%H%M%S"))
    for image, path in zip(images, paths):
        folder = os.path.dirname(path)
        if folder:
            os.makedirs(folder, exist_ok=True)
        with open(path, "wb") as f:
            f.write(base64.b64decode(image["b64_json"]))
        func.out(_t("status.image_saved", GREEN=Color.GREEN, path=path, RESET=Color.RESET, image=image.get('seed')))
    timings = result.get("timings") or {}
    load = _t("status.load_time_suffix", timings=timings['load_s']) if timings.get("load_s") else ""
    tiled = (" " + _t("status.vae_tiling_indicator")) if result.get("vae_tiling") else ""
    func.out(_t("status.generation_summary", DIM=Color.DIM, result=result.get('model'), result1=result.get('width'), result2=result.get('height'), result3=result.get('steps'), tiled=tiled, timings=timings.get('generate_s'), load=load, start=time.time() - start, RESET=Color.RESET))
    sys.exit(0)


MAINTENANCE = (image_command,)
