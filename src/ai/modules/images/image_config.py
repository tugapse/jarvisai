"""
Image model configs (``model_type: "sd_cpp"``) and generation requests.

A config lives with the other model configs, under ``images/`` by convention::

    {
      "model_name": "z-image-turbo",
      "model_type": "sd_cpp",
      "model_properties": {
        "files": {
          "diffusion_model_path": {"repo_id": "leejet/Z-Image-Turbo-GGUF", "filename": "z_image_turbo-Q4_K.gguf"},
          "llm_path": {"repo_id": "unsloth/Qwen3-4B-Instruct-2507-GGUF", "filename": "Qwen3-4B-Instruct-2507-Q4_K_M.gguf"},
          "vae_path": "/models/ae.safetensors"
        },
        "engine_options": {"offload_params_to_cpu": true, "diffusion_flash_attn": true},
        "defaults": {"width": 1024, "height": 1024, "steps": 8, "cfg_scale": 1.0}
      }
    }

``files`` keys are stable-diffusion-cpp-python's ``StableDiffusion`` path arguments; each value is
a local path or a Hugging Face file (downloaded once into the HF cache). ``engine_options`` go to
the same constructor; ``defaults`` fill what a request leaves out.

Optional:
  ``loras``: ``[{"repo_id", "filename", "strength"} | {"path", "strength"}]``, applied to every image.
  ``prompt_template``: e.g. ``"pixel art sprite, {prompt}, game asset"``; the request's prompt goes in
  ``{prompt}`` (a request with ``raw_prompt: true`` skips it).
  ``ref_prompt_template``: the template used instead when the request sends ``ref_images``.
"""

import os
from dataclasses import dataclass, field
from typing import Any, Dict, Optional, Union
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    return LocaleService.get_instance().get(f"modules.images.image_config.{key}", **kwargs)


IMAGE_MODEL_TYPES = ("sd_cpp",)
DEFAULT_IMAGE_MODEL = "images/z-image-turbo"
DEFAULT_REF_IMAGE_MODEL = "images/flux2-klein-4b"  # used when a request sends references and no model

# Path arguments of stable_diffusion_cpp.StableDiffusion a config may set.
FILE_KEYS = (
    "model_path", "diffusion_model_path", "llm_path", "llm_vision_path", "vae_path",
    "clip_l_path", "clip_g_path", "clip_vision_path", "t5xxl_path", "taesd_path",
    "control_net_path", "photo_maker_path", "upscaler_path",
)
# Other constructor arguments a config may set (anything else is refused, so a typo is not silent).
ENGINE_OPTION_KEYS = (
    "offload_params_to_cpu", "keep_clip_on_cpu", "keep_vae_on_cpu", "keep_control_net_on_cpu",
    "diffusion_flash_attn", "flash_attn", "enable_mmap", "flow_shift", "vae_decode_only", "wtype",
    "n_threads", "rng_type", "chroma_use_dit_mask", "qwen_image_zero_cond_t", "lora_model_dir",
    "verbose",
)

MIN_SIDE, MAX_SIDE, SIDE_STEP = 256, 2048, 16
MAX_IMAGES = 4
MAX_STEPS = 100
MAX_PROMPT_CHARS = 4000
MAX_REF_IMAGES = 4
MAX_REF_IMAGE_BYTES = 8 * 1024 * 1024
# VAE tiling "auto": decode in tiles when the GPU has less free memory than this. Decoding 1024x1024
# without tiles needs ~6.7 GB of compute buffer (measured on an RTX 4060 with Z-Image and FLUX.2).
VAE_TILING_MIN_FREE_MB = 7500
VAE_TILING_VALUES = (True, False, "auto")


class ImageConfigError(ValueError):
    """An image config or request that cannot be used; the message is meant for the user."""


def is_image_config(config_data: dict) -> bool:
    return str((config_data or {}).get("model_type", "")).lower() in IMAGE_MODEL_TYPES


def supports_ref_images(config_data: dict) -> Optional[bool]:
    """An image config's ``supports_ref_images`` (True, False, or None when it does not say)."""
    value = ((config_data or {}).get("model_properties") or {}).get("supports_ref_images")
    return None if value is None else bool(value)


FileSpec = Union[str, Dict[str, str]]


@dataclass
class ImageModelConfig:
    name: str
    files: Dict[str, FileSpec]
    engine_options: Dict[str, Any] = field(default_factory=dict)
    defaults: Dict[str, Any] = field(default_factory=dict)
    loras: list = field(default_factory=list)
    prompt_template: str = ""
    ref_prompt_template: str = ""
    supports_ref_images: Optional[bool] = None  # False: refuse references; None: not declared (allowed)

    @classmethod
    def from_dict(cls, data: dict, key: str = "") -> "ImageModelConfig":
        if not is_image_config(data):
            raise ImageConfigError(_t("error.model_not_image", key=key or data.get('model_name'), IMAGE_MODEL_TYPES=', '.join(IMAGE_MODEL_TYPES)))
        props = data.get("model_properties") or {}
        files = props.get("files") or {}
        if not isinstance(files, dict) or not files:
            raise ImageConfigError(_t("error.no_model_properties", key=key))
        unknown = [k for k in files if k not in FILE_KEYS]
        if unknown:
            raise ImageConfigError(_t("error.unknown_file_keys", key=key, unknown=unknown, FILE_KEYS=list(FILE_KEYS)))
        if "model_path" not in files and "diffusion_model_path" not in files:
            raise ImageConfigError(_t("error.missing_model_path", key=key))
        for name, spec in files.items():
            if isinstance(spec, dict):
                if not spec.get("repo_id") or not spec.get("filename"):
                    raise ImageConfigError(_t("error.missing_repo_or_filename", key=key, name=name))
            elif not isinstance(spec, str) or not spec.strip():
                raise ImageConfigError(_t("error.invalid_file_spec", key=key, name=name))
        options = props.get("engine_options") or {}
        unknown = [k for k in options if k not in ENGINE_OPTION_KEYS]
        if unknown:
            raise ImageConfigError(_t("error.unknown_engine_options", key=key, unknown=unknown))
        loras = props.get("loras") or []
        if not isinstance(loras, list):
            raise ImageConfigError(_t("error.loras_not_list", key=key))
        for lora in loras:
            if not isinstance(lora, dict) or not (lora.get("path") or (lora.get("repo_id") and lora.get("filename"))):
                raise ImageConfigError(_t("error.invalid_lora_spec", key=key))
            try:
                float(lora.get("strength", 1.0))
            except (TypeError, ValueError):
                raise ImageConfigError(_t("error.lora_strength_not_number", key=key))
        template = str(props.get("prompt_template") or "")
        ref_template = str(props.get("ref_prompt_template") or "")
        for name, value in (("prompt_template", template), ("ref_prompt_template", ref_template)):
            if value and "{prompt}" not in value:
                raise ImageConfigError(_t("error.template_missing_prompt", key=key, name=name))
        return cls(name=str(data.get("model_name") or key), files=dict(files),
                   engine_options=dict(options), defaults=dict(props.get("defaults") or {}),
                   loras=list(loras), prompt_template=template, ref_prompt_template=ref_template,
                   supports_ref_images=supports_ref_images(data))

    def to_worker(self) -> dict:
        """What the worker process needs to load the model (plain JSON)."""
        return {"name": self.name, "files": self.files, "engine_options": self.engine_options,
                "loras": self.loras}


def parse_size(size: Optional[str]) -> Optional[tuple]:
    """'1024x768' -> (1024, 768); None for None/''/'auto'."""
    if size is None or str(size).strip().lower() in ("", "auto"):
        return None
    try:
        width, height = (int(v) for v in str(size).lower().split("x", 1))
    except ValueError:
        raise ImageConfigError(_t("error.invalid_size", size=size))
    return width, height


def _side(value: Any, name: str) -> int:
    try:
        side = int(value)
    except (TypeError, ValueError):
        raise ImageConfigError(_t("error.side_not_number", name=name))
    if not MIN_SIDE <= side <= MAX_SIDE:
        raise ImageConfigError(_t("error.side_out_of_range", name=name, MIN_SIDE=MIN_SIDE, MAX_SIDE=MAX_SIDE))
    return side - side % SIDE_STEP  # the models work in 16-pixel blocks


def build_job(config: ImageModelConfig, request: Dict[str, Any]) -> dict:
    """
    The generation parameters for the worker: the request, with the config's defaults for what it
    leaves out, checked against the limits above.

    Request keys: prompt, negative_prompt, n, size or width/height, steps, cfg_scale, seed,
    sample_method, vae_tiling (true, false or "auto": tiles when the GPU is short of memory).
    """
    prompt = str(request.get("prompt") or "").strip()
    if not prompt:
        raise ImageConfigError(_t("error.prompt_empty"))
    template = (config.ref_prompt_template if request.get("ref_images") else "") or config.prompt_template
    if template and not request.get("raw_prompt"):
        prompt = template.replace("{prompt}", prompt)
    if len(prompt) > MAX_PROMPT_CHARS:
        raise ImageConfigError(_t("error.prompt_too_long", MAX_PROMPT_CHARS=MAX_PROMPT_CHARS))

    def pick(name, fallback=None):
        value = request.get(name)
        return config.defaults.get(name, fallback) if value is None else value

    size = parse_size(request.get("size"))
    width = _side(size[0] if size else pick("width", 1024), "width")
    height = _side(size[1] if size else pick("height", 1024), "height")
    try:
        n = int(request.get("n") or 1)
        steps = int(pick("steps", 20))
        cfg_scale = float(pick("cfg_scale", 1.0))
        seed = int(request["seed"]) if request.get("seed") is not None else -1
    except (TypeError, ValueError) as e:
        raise ImageConfigError(_t("error.invalid_request_number", e=e))
    if not 1 <= n <= MAX_IMAGES:
        raise ImageConfigError(_t("error.n_out_of_range", MAX_IMAGES=MAX_IMAGES))
    if not 1 <= steps <= MAX_STEPS:
        raise ImageConfigError(_t("error.steps_out_of_range", MAX_STEPS=MAX_STEPS))
    job = {"prompt": prompt, "negative_prompt": str(pick("negative_prompt", "") or ""),
           "n": n, "width": width, "height": height, "steps": steps, "cfg_scale": cfg_scale, "seed": seed}
    vae_tiling = pick("vae_tiling", "auto")
    if isinstance(vae_tiling, str):
        vae_tiling = {"true": True, "false": False}.get(vae_tiling.strip().lower(), vae_tiling.strip().lower())
    if vae_tiling not in VAE_TILING_VALUES:
        raise ImageConfigError(_t("error.invalid_vae_tiling"))
    job["vae_tiling"] = vae_tiling
    job["vae_tiling_min_free_mb"] = int(config.defaults.get("vae_tiling_min_free_mb", VAE_TILING_MIN_FREE_MB))
    sample_method = pick("sample_method")
    if sample_method:
        job["sample_method"] = str(sample_method)
    flow_shift = pick("flow_shift")
    if flow_shift is not None:
        job["flow_shift"] = float(flow_shift)
    refs = request.get("ref_images") or []
    if refs:
        if config.supports_ref_images is False:
            raise ImageConfigError(_t("error.model_without_ref_images", model=config.name,
                                      ref_model=DEFAULT_REF_IMAGE_MODEL))
        job["ref_images"] = check_ref_images(refs)
    return job


def check_ref_images(refs) -> list:
    """Reference images as base64 PNG/JPEG/WebP strings: at most MAX_REF_IMAGES, each a real image."""
    import base64
    import binascii
    if not isinstance(refs, list) or len(refs) > MAX_REF_IMAGES:
        raise ImageConfigError(_t("error.ref_images_list_too_long", MAX_REF_IMAGES=MAX_REF_IMAGES))
    checked = []
    for index, ref in enumerate(refs, 1):
        data = str(ref or "")
        if data.startswith("data:"):
            data = data.split(",", 1)[-1]  # data URL
        try:
            raw = base64.b64decode(data, validate=True)
        except (binascii.Error, ValueError):
            raise ImageConfigError(_t("error.invalid_base64", index=index))
        if len(raw) > MAX_REF_IMAGE_BYTES:
            raise ImageConfigError(_t("error.ref_image_too_large", index=index, MAX_REF_IMAGE_BYTES=MAX_REF_IMAGE_BYTES // (1024 * 1024)))
        if not (raw.startswith(b"\x89PNG") or raw.startswith(b"\xff\xd8") or raw[8:12] == b"WEBP"):
            raise ImageConfigError(_t("error.invalid_image_format", index=index))
        checked.append(data)
    return checked


def resolve_file(spec: FileSpec, download=None) -> str:
    """A config file spec as a local path: a path as it is, a HF file downloaded (cached) first."""
    if isinstance(spec, str):
        path = os.path.expanduser(spec)
        if not os.path.isfile(path):
            raise ImageConfigError(_t("error.model_file_not_found", path=path))
        return path
    if download is None:
        from huggingface_hub import hf_hub_download as download
    return download(repo_id=spec["repo_id"], filename=spec["filename"])
