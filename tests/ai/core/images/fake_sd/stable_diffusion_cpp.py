"""Stand-in for stable-diffusion-cpp-python in the image worker tests: no model, a solid image."""
import os

from PIL import Image

LOADS = []


class StableDiffusion:
    def __init__(self, **kwargs):
        print("fake sd.cpp log line on stdout")  # the real library logs to fd 1: must not break the protocol
        if os.environ.get("FAKE_SD_FAIL_LOAD"):
            raise RuntimeError("fake load failure")
        self.kwargs = kwargs
        LOADS.append(kwargs)

    def generate_image(self, prompt, width, height, sample_steps, seed, progress_callback=None, **kwargs):
        if os.environ.get("FAKE_SD_CRASH"):
            os._exit(3)
        if os.environ.get("FAKE_SD_SLOW"):
            import time
            time.sleep(float(os.environ["FAKE_SD_SLOW"]))  # busy: not reading stdin
        for step in range(1, sample_steps + 1):
            if progress_callback:
                progress_callback(step, sample_steps, 0.1)
        if os.environ.get("FAKE_SD_RECORD"):
            import json
            refs = kwargs.get("ref_images") or []
            with open(os.environ["FAKE_SD_RECORD"], "w") as f:
                json.dump({"prompt": prompt, "ref_sizes": [list(r.size) for r in refs]}, f)
        tiling = 255 if kwargs.get("vae_tiling") else 0  # green channel tells the test what was asked
        return [Image.new("RGB", (width, height), (seed % 256, tiling, 0))]
