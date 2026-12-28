"""
The Studio's jobs on the Brain Server: images drawn in the background, one at a time
(they share the GPU anyway), each saved as a Studio asset when it ends.

A job is polled (``GET /api/v1/studio/jobs/{id}``): ``status`` queued | running | done | failed |
cancelled, ``progress`` {stage, done, total}, then ``asset_id`` or ``error``.
Cancelling stops a queued job at once.
"""

import base64
import itertools
import queue
import threading
import time
from typing import Dict, List, Optional

import ai.functions as func
from ai.modules.images import slug
from ai.modules.server.services.studio_store import StudioStore
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    return LocaleService.get_instance().get(f"modules.server.services.studio_jobs.{key}", **kwargs)


JOB_KINDS = ("image", "model3d")
KEEP_FINISHED = 50
FINISHED = ("done", "failed", "cancelled")


class JobNotFound(LookupError):
    pass


class StudioJob:
    _ids = itertools.count(1)

    def __init__(self, kind: str, params: dict, client: str):
        self.id = f"job-{int(time.time())}-{next(self._ids)}"
        self.kind = kind
        self.params = params
        self.client = client
        self.status = "queued"
        self.progress: dict = {}
        self.error: Optional[str] = None
        self.asset_id: Optional[str] = None
        self.created = time.time()
        self.started: Optional[float] = None
        self.finished: Optional[float] = None
        self.cancel_requested = False

    def to_dict(self) -> dict:
        return {"id": self.id, "kind": self.kind, "status": self.status, "progress": self.progress,
                "error": self.error, "asset_id": self.asset_id, "created": int(self.created),
                "title": str(self.params.get("prompt") or "")[:120],
                "elapsed_s": round((self.finished or time.time()) - (self.started or self.created), 1)}


class StudioJobs:
    """Runs Studio jobs on ``hub`` in one worker thread and saves their results in ``store``."""

    def __init__(self, hub, store: StudioStore):
        self.hub = hub
        self.store = store
        self._jobs: Dict[str, StudioJob] = {}
        self._queue: "queue.Queue[StudioJob]" = queue.Queue()
        self._lock = threading.Lock()
        self._worker: Optional[threading.Thread] = None

    # --- API ----------------------------------------------------------------------------------

    def submit(self, kind: str, params: dict, client: str = "") -> StudioJob:
        """Queues a job (``params`` already checked by ``check``) and returns it."""
        job = StudioJob(kind, params, client)
        with self._lock:
            self._jobs[job.id] = job
            self._trim()
            if self._worker is None or not self._worker.is_alive():
                self._worker = threading.Thread(target=self._loop, name="studio-jobs", daemon=True)
                self._worker.start()
        self._queue.put(job)
        return job

    def get(self, job_id: str) -> StudioJob:
        job = self._jobs.get(job_id)
        if job is None:
            raise JobNotFound(_t("error.job_not_found", job_id=job_id))
        return job

    def list(self) -> List[StudioJob]:
        return sorted(self._jobs.values(), key=lambda j: j.created, reverse=True)

    def cancel(self, job_id: str) -> StudioJob:
        job = self.get(job_id)
        if job.status == "queued":
            job.status, job.finished = "cancelled", time.time()
        elif job.status == "running":
            job.cancel_requested = True
        return job

    @staticmethod
    def check(kind: str, params: dict) -> None:
        """Raises ValueError (a message for the user) for a job that cannot run."""
        if kind not in JOB_KINDS:
            raise ValueError(_t("error.unknown_kind", kind=kind, kinds=", ".join(JOB_KINDS)))
        if kind == "model3d":
            from ai.modules.mesh3d import get_3d_model, is_mesh3d_installed
            if not is_mesh3d_installed():
                raise ValueError("3D engine is not installed. Run 'ai install' to enable 3D mesh generation.")
            prompt = str(params.get("prompt") or "").strip()
            refs = [r for r in (params.get("ref_images") or []) if isinstance(r, str) and r.strip()]
            if not prompt and not refs:
                raise ValueError(_t("error.prompt_or_ref_required"))
            get_3d_model(params.get("model"))
            return
        from ai.modules.images.images_module import is_images_installed
        if not is_images_installed():
            raise ValueError("Image engine (sd_cpp) is not installed. Run 'ai install' to enable image generation.")
        if not str(params.get("prompt") or "").strip():
            raise ValueError(_t("error.empty_prompt"))

    # --- worker -------------------------------------------------------------------------------

    def _trim(self) -> None:
        finished = [j for j in self._jobs.values() if j.status in FINISHED]
        for job in sorted(finished, key=lambda j: j.created)[:max(0, len(finished) - KEEP_FINISHED)]:
            self._jobs.pop(job.id, None)

    def _loop(self) -> None:
        while True:
            job = self._queue.get()
            if job.status != "queued":
                continue
            job.status, job.started = "running", time.time()
            try:
                record = self._run_model3d(job) if job.kind == "model3d" else self._run_image(job)
                job.asset_id = record["id"]
                job.status = "done"
            except _Cancelled:
                job.status = "cancelled"
            except Exception as e:
                func.debug(f"Studio job {job.id} failed: {e!r}")
                job.status, job.error = "failed", str(e) or type(e).__name__
            finally:
                job.finished = time.time()

    def _generate(self, job: StudioJob, body: dict) -> dict:
        """One image request on the hub, as the HTTP API answers it."""
        if job.cancel_requested:
            raise _Cancelled()
        from ai.modules.server.brain_hub import ON_BUSY_WAIT
        body = dict(body)
        body["ref_images"] = self.store.resolve_refs(body.get("ref_images"))
        result = self.hub.generate_image(body.get("model"), body, body.get("on_busy") or ON_BUSY_WAIT,
                                         _t("status.activity_line", client=job.client))
        return {"model": result["model"], "width": result.get("width"), "height": result.get("height"),
                "data": [{"b64_json": i["png_b64"], "seed": i["seed"]} for i in result.get("images") or []]}

    def _run_image(self, job: StudioJob) -> dict:
        params = job.params
        job.progress = {"stage": "draw", "done": 0, "total": 1}
        answer = self._generate(job, params)
        base = slug(params["prompt"])
        files = {}
        for index, image in enumerate(answer["data"], 1):
            name = f"{base}.png" if len(answer["data"]) == 1 else f"{base}-{index}.png"
            files[name] = base64.b64decode(image["b64_json"])
        if not files:
            raise RuntimeError(_t("error.no_images"))
        job.progress = {"stage": "save", "done": 1, "total": 1}
        main = next(iter(files))
        settings = {k: params.get(k)
                    for k in ("size", "width", "height", "steps", "cfg_scale", "negative_prompt",
                              "sample_method", "raw_prompt", "vae_tiling", "n")
                    if params.get(k) is not None}
        return self.store.create("image", files, main=main, title=params["prompt"][:120], prompt=params["prompt"],
                                 model=answer["model"], seed=answer["data"][0].get("seed"),
                                 params=settings, refs=_ref_names(params.get("ref_images")),
                                 summary={"width": answer.get("width"), "height": answer.get("height"),
                                          "count": len(files)})

    def _run_model3d(self, job: StudioJob) -> dict:
        from ai.modules.mesh3d import Mesh3DCancelled, generate_mesh3d

        params = job.params
        prompt = str(params.get("prompt") or "").strip()
        refs = [r for r in (params.get("ref_images") or []) if isinstance(r, str) and r.strip()]
        generated_source: Optional[bytes] = None

        if refs:
            raw_b64 = self.store.resolve_refs(refs[:1])[0]
            if isinstance(raw_b64, str) and raw_b64.startswith("data:"):
                raw_b64 = raw_b64.split(",", 1)[-1]
            image_bytes = base64.b64decode(raw_b64)
        else:
            job.progress = {"stage": "draw", "done": 0, "total": 1}
            concept_prompt = f"{prompt}, centered single object, clean white background, 3D game asset render"
            answer = self._generate(job, {"prompt": concept_prompt, "size": "768x768", "n": 1})
            if not answer.get("data"):
                raise RuntimeError(_t("error.no_images"))
            image_bytes = base64.b64decode(answer["data"][0]["b64_json"])
            generated_source = image_bytes

        if job.cancel_requested:
            raise _Cancelled()

        # Free LLM / SD VRAM before launching the 3D worker subprocess.
        if hasattr(self.hub, "unload_brain"):
            self.hub.unload_brain()

        textured = params.get("textured")
        if textured is None:
            textured = True
        remove_bg = params.get("remove_bg")
        if remove_bg is None:
            remove_bg = True

        def _on_progress(data: dict) -> None:
            job.progress = data

        try:
            result = generate_mesh3d(
                image_bytes,
                params.get("model"),
                textured=bool(textured),
                seed=params.get("seed"),
                steps=params.get("steps"),
                max_faces=params.get("max_faces"),
                octree_resolution=params.get("octree_resolution"),
                remove_bg=bool(remove_bg),
                guidance_scale=params.get("guidance_scale"),
                on_progress=_on_progress,
                is_cancelled=lambda: job.cancel_requested,
            )
        except Mesh3DCancelled:
            raise _Cancelled()

        base = slug(prompt) if prompt else "model-3d"
        glb_name = f"{base}.glb"
        files = {
            glb_name: result["glb"],
            "preview.png": result["preview"],
        }
        if generated_source is not None:
            files["source.png"] = generated_source

        settings = {
            k: params.get(k)
            for k in ("textured", "steps", "max_faces", "octree_resolution", "remove_bg", "guidance_scale")
            if params.get(k) is not None
        }
        title = (prompt or base)[:120]
        return self.store.create(
            "model3d",
            files,
            main=glb_name,
            preview="preview.png",
            title=title,
            prompt=prompt,
            model=result["model"],
            seed=result["seed"],
            params=settings,
            refs=_ref_names(refs),
            summary={
                "faces": result["faces"],
                "vertices": result["vertices"],
                "textured": result["textured"],
                "seconds": result["seconds"],
                "shape_seconds": result["shape_seconds"],
                "paint_seconds": result["paint_seconds"],
            },
        )


class _Cancelled(Exception):
    pass


def _ref_names(refs) -> list:
    """What the asset remembers of its references: asset ids, not the image data."""
    return [r for r in (refs or []) if isinstance(r, str) and r.startswith("asset:")]
