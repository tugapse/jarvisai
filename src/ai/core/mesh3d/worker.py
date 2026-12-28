"""
Standalone 3D mesh generation worker executed inside the isolated 3D Python environment.

Reads a JSON job spec file passed as ``sys.argv[1]`` and writes structured JSON-line events
prefixed with ``__PROGRESS__:`` and ``__RESULT__:`` to stdout.
"""

import gc
import json
import os
import sys
import time


def _emit(tag: str, payload: dict) -> None:
    print(f"{tag}:{json.dumps(payload)}", flush=True)


def _progress(stage: str, done: int, total: int) -> None:
    _emit("__PROGRESS__", {"stage": stage, "done": done, "total": total})


def _load_v21_pipeline(repo_dir: str, repo_id: str, subfolder: str, variant: str):
    """Loads Hunyuan3D-2.1 with staged CPU/GPU offload to fit within 8 GB VRAM."""
    import torch

    hy3d_shape_dir = os.path.join(repo_dir, "hy3dshape")
    if hy3d_shape_dir not in sys.path:
        sys.path.insert(0, hy3d_shape_dir)
    from hy3dshape.pipelines import Hunyuan3DDiTFlowMatchingPipeline

    pipe = Hunyuan3DDiTFlowMatchingPipeline.from_pretrained(
        repo_id,
        subfolder=subfolder,
        variant=variant,
        use_safetensors=True,
        device="cpu",
    )
    return pipe, True


def _run_v21_shape(pipe, image, steps: int, octree_resolution: int, seed: int):
    """Runs Hunyuan3D-2.1 shape generation moving conditioner -> model -> vae through CUDA one at a time."""
    import torch

    gen = torch.Generator(device="cuda").manual_seed(seed)
    # 1. Conditioner on CUDA
    pipe.conditioner.to("cuda")
    pipe.device = torch.device("cuda")
    image_in = pipe.image_processor(image)
    cond = pipe.conditioner(image=image_in)
    pipe.conditioner.to("cpu")
    gc.collect()
    torch.cuda.empty_cache()

    # 2. DiT model on CUDA
    pipe.model.to("cuda")
    latents = pipe.sample(
        cond=cond,
        num_inference_steps=steps,
        guidance_scale=5.0,
        generator=gen,
    )
    pipe.model.to("cpu")
    del cond
    gc.collect()
    torch.cuda.empty_cache()

    # 3. VAE decode on CUDA
    pipe.vae.to("cuda")
    pipe.vae.enable_flashvdm_decoder(enabled=True)
    latents = 1.0 / pipe.vae.scale_factor * latents
    latents = pipe.vae(latents)
    outputs = pipe.vae.latents2mesh(
        latents,
        bounds=1.01,
        mc_level=0.0,
        num_chunks=8000,
        octree_resolution=octree_resolution,
        mc_algo="mc",
        enable_pbar=False,
    )
    pipe.vae.to("cpu")
    gc.collect()
    torch.cuda.empty_cache()
    return pipe.export_mesh(outputs[0])


def _run_job(spec: dict) -> dict:
    t_total = time.time()
    home = spec["home"]
    repo_dir = os.path.join(home, spec.get("repo_dir_name", "Hunyuan3D-2"))
    hy2_dir = os.path.join(home, "Hunyuan3D-2")
    if hy2_dir not in sys.path:
        sys.path.insert(0, hy2_dir)

    import torch
    from PIL import Image
    from hy3dgen.rembg import BackgroundRemover
    from hy3dgen.shapegen.postprocessors import DegenerateFaceRemover, FaceReducer, FloaterRemover

    total_stages = 4 if spec.get("textured", True) else 3

    # Stage 1: background removal + clean preview PNG
    _progress("rembg", 0, total_stages)
    src_img = Image.open(spec["input_image"]).convert("RGB")
    if spec.get("remove_bg", True):
        rembg = BackgroundRemover()
        image = rembg(src_img)
        del rembg
        gc.collect()
    else:
        image = src_img.convert("RGBA")

    if spec.get("output_preview"):
        image.save(spec["output_preview"], format="PNG")
    _progress("rembg", 1, total_stages)

    # Stage 2: 3D shape generation
    _progress("shape", 1, total_stages)
    t_shape = time.time()
    steps = int(spec.get("steps", 30))
    octree = int(spec.get("octree_resolution", 256))
    max_faces = int(spec.get("max_faces", 30000))
    seed = int(spec.get("seed", 42))

    if spec.get("staged_offload"):
        pipe, _ = _load_v21_pipeline(
            repo_dir,
            spec["repo"],
            spec["subfolder"],
            spec.get("variant") or "fp16",
        )
        mesh = _run_v21_shape(pipe, image, steps=steps, octree_resolution=octree, seed=seed)
        del pipe
    else:
        from hy3dgen.shapegen.pipelines import Hunyuan3DDiTFlowMatchingPipeline

        pipe = Hunyuan3DDiTFlowMatchingPipeline.from_pretrained(
            spec["repo"],
            subfolder=spec["subfolder"],
            variant=spec.get("variant") or "fp16",
            use_safetensors=True,
        )
        mesh = pipe(
            image=image,
            num_inference_steps=steps,
            octree_resolution=octree,
            num_chunks=8000,
            generator=torch.manual_seed(seed),
            output_type="trimesh",
        )[0]
        del pipe

    mesh = FloaterRemover()(mesh)
    mesh = DegenerateFaceRemover()(mesh)
    mesh = FaceReducer()(mesh, max_facenum=max_faces)
    shape_seconds = round(time.time() - t_shape, 1)
    gc.collect()
    torch.cuda.empty_cache()
    _progress("shape", 2, total_stages)

    # Stage 3 (optional): texture painting with immediate Light_Shadow_Remover offload
    paint_seconds = 0.0
    textured = bool(spec.get("textured", True))
    if textured:
        _progress("paint", 2, total_stages)
        t_paint = time.time()
        from hy3dgen.texgen import Hunyuan3DPaintPipeline
        from hy3dgen.texgen.utils.dehighlight_utils import Light_Shadow_Remover

        orig_init = Light_Shadow_Remover.__init__

        def _patched_init(self, config):
            orig_init(self, config)
            self.pipeline.enable_model_cpu_offload()
            torch.cuda.empty_cache()

        Light_Shadow_Remover.__init__ = _patched_init
        try:
            paint = Hunyuan3DPaintPipeline.from_pretrained(
                "tencent/Hunyuan3D-2",
                subfolder="hunyuan3d-paint-v2-0-turbo",
            )
            paint.enable_model_cpu_offload()
            mesh = paint(mesh, image=image)
            del paint
        finally:
            Light_Shadow_Remover.__init__ = orig_init
        paint_seconds = round(time.time() - t_paint, 1)
        gc.collect()
        torch.cuda.empty_cache()
        _progress("paint", 3, total_stages)

    # Final stage: export GLB
    _progress("save", total_stages - 1, total_stages)
    mesh.export(spec["output_glb"])
    _progress("save", total_stages, total_stages)

    return {
        "faces": int(len(mesh.faces)),
        "vertices": int(len(mesh.vertices)),
        "textured": textured,
        "shape_seconds": shape_seconds,
        "paint_seconds": paint_seconds,
        "seconds": round(time.time() - t_total, 1),
    }


def main() -> int:
    if len(sys.argv) < 2:
        print("Usage: worker.py <spec.json>", file=sys.stderr)
        return 2
    with open(sys.argv[1], encoding="utf-8") as f:
        spec = json.load(f)
    result = _run_job(spec)
    _emit("__RESULT__", result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
