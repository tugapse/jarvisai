"""``ai image``: generate images on the Brain Server (stable-diffusion.cpp image models)."""
import os
from typing import List, Optional

from httpx import Response

from ai.cli.base import add_command

NAME = "image"
HELP = "Generate images with the Brain Server's image models"
DESCRIPTION = """Sends the prompt to a JARVIS server: the one running on this machine (a relay forwards
it to its Brain Server), or the one given with --server. The image model takes the GPU from the
chat model while it works; the next chat request swaps them back.

  ai image "a red fox in the snow"                    image-<time>.png in this folder
  ai image "a red fox" -o fox.png --size 768x1024 --seed 42
  ai image "a red fox" --model images/flux2-klein-4b -n 2
  ai image "a red fox" --server http://server-x:9999
  ai image --list                                     the image models
"""

DEFAULTS = {"image_command": False, "image_prompt": None, "image_output": None, "image_model": None,
            "image_size": None, "image_steps": None, "image_cfg": None, "image_seed": None,
            "image_negative": None, "image_count": None, "image_list": False, "image_server": None,
            "image_force": False}

LEGACY = {}

GENERATE_TIMEOUT = 1800.0  # seconds: the first request downloads and loads the model


def register(subparsers, parent):
    parser = add_command(subparsers, NAME, HELP, DESCRIPTION, usage='%(prog)s "PROMPT" [OPTIONS]')
    parser.set_defaults(image_command=True)
    parser.add_argument("image_prompt", metavar="PROMPT", nargs="?", help="What to draw")
    parser.add_argument("-o", "--output", dest="image_output", metavar="FILE",
                        help="Output PNG (default image-<time>.png; -1, -2... are added for -n > 1)")
    parser.add_argument("--model", dest="image_model", metavar="NAME", help="Image model config (see --list)")
    parser.add_argument("--size", dest="image_size", metavar="WxH", help="Image size, e.g. 1024x1024")
    parser.add_argument("--steps", dest="image_steps", type=int, help="Sampling steps (default: the model's)")
    parser.add_argument("--cfg", dest="image_cfg", type=float, help="CFG scale (default: the model's)")
    parser.add_argument("--seed", dest="image_seed", type=int, help="Seed, for repeatable images")
    parser.add_argument("--negative", dest="image_negative", metavar="TEXT", help="Negative prompt")
    parser.add_argument("-n", dest="image_count", type=int, help="How many images (1-4)")
    parser.add_argument("--force", dest="image_force", action="store_true",
                        help="Cancel what the chat model is doing instead of waiting for it")
    parser.add_argument("--list", dest="image_list", action="store_true", help="List the image models")
    parser.add_argument("--server", dest="image_server", metavar="PORT|URL",
                        help="Server to use: a local server's port, or any server's URL")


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
        raise ServerControlError(f"{e} Or name one with --server http://HOST:9999.") from e


def output_paths(output: Optional[str], count: int, stamp: str) -> List[str]:
    base = output or f"image-{stamp}.png"
    if count <= 1:
        return [base]
    root, ext = os.path.splitext(base)
    return [f"{root}-{i}{ext or '.png'}" for i in range(1, count + 1)]


def build_request(args) -> dict:
    body = {"prompt": args.image_prompt, "model": args.image_model, "size": args.image_size,
            "steps": args.image_steps, "cfg_scale": args.image_cfg, "seed": args.image_seed,
            "negative_prompt": args.image_negative, "n": args.image_count,
            "on_busy": "force" if args.image_force else None}
    return {k: v for k, v in body.items() if v is not None}


def _call(method: str, url: str, body: Optional[dict] = None, timeout: float = 30.0):
    import httpx
    from ai.services.server_control import ServerControlError
    try:
        response: Response = httpx.request(method, url, json=body, timeout=timeout, headers={"X-Jarvis-Client": "cli"})
    except httpx.HTTPError as e:
        raise ServerControlError(f"{url} is not answering: {e}") from e
    if response.status_code >= 400:
        try:
            detail = response.json().get("detail")
        except Exception:
            detail = response.text
        if response.status_code == 404 and not detail:
            detail = "this server has no image generation (update it)"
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
                func.out(f"No image models on {endpoint}.")
            for model in models:
                mark = f"  {Color.DIM}(default){Color.RESET}" if model.get("default") else ""
                func.out(f"  {Color.CYAN}{model['key']}{Color.RESET}  {model.get('model_name', '')}{mark}")
            sys.exit(0)
        if not args.image_prompt:
            func.error('Give a prompt: ai image "a red fox in the snow"')
            sys.exit(2)
        func.log(f"Generating on {endpoint} (the first image also loads the model)...")
        start = time.time()
        result = _call("POST", f"{endpoint}/api/v1/images/generations", build_request(args), GENERATE_TIMEOUT)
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
        func.out(f"{Color.GREEN}Saved {path}{Color.RESET}  seed {image.get('seed')}")
    timings = result.get("timings") or {}
    load = f", load {timings['load_s']:g}s" if timings.get("load_s") else ""
    tiled = " · VAE tiled" if result.get("vae_tiling") else ""
    func.out(f"{Color.DIM}{result.get('model')} · {result.get('width')}x{result.get('height')} · "
             f"{result.get('steps')} steps{tiled} · generate {timings.get('generate_s')}s{load} · "
             f"total {time.time() - start:.1f}s{Color.RESET}")
    sys.exit(0)


MAINTENANCE = (image_command,)
