"""
Image generation: diffusion models (Z-Image, FLUX.2 klein...) run by stable-diffusion.cpp.

The Brain Server owns the GPU. An image model and the LLM never share it: the hub unloads one
before it loads the other (see BrainHub.generate_image). The model itself runs in a child process
(sd_worker), so unloading it frees every byte of VRAM and a crash in the C++ code never takes the
server down.
"""


def slug(text: str, limit: int = 40) -> str:
    """A file name from a description: ``"A red fox!"`` -> ``a-red-fox``."""
    out = "".join(c.lower() if c.isalnum() else "-" for c in text).strip("-")
    while "--" in out:
        out = out.replace("--", "-")
    return out[:limit].strip("-") or "image"
