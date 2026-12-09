# sd_worker.py (`src/ai/core/images/sd_worker.py`)

This file implements the child process responsible for running a single Stable Diffusion model instance, handling requests via a JSON-per-line protocol over stdin/stdout.

## Look here to
- How to load a new Stable Diffusion model configuration into the worker.
- Where to find the logic for determining if VAE tiling should be used during generation.
- How to send a generation request (`op: "generate"`) to the worker.
- How to handle the worker's lifecycle, specifically ensuring VRAM is released if the parent process dies.

## Not here
- The definition of the `StableDiffusion` class or its methods, which is imported from `stable_diffusion_cpp`.
- The logic for resolving file paths from configuration, handled by `ai/core/images/image_config.py` ([ai/core/images/image_config.md]).
- The structure of the incoming JSON requests, which are processed by `Worker.serve`.

## How it works
### Worker Initialization and Serving
1. The `main` function calls `die_with_parent()` to set up process death signals for Linux environments.
2. It redirects standard output (`sys.stdout`) to standard error (`sys.stderr`) while maintaining a separate, buffered stream (`protocol`) for the protocol communication.
3. A `Worker` instance is created, and `Worker.serve(sys.stdin)` begins reading lines from standard input.
4. For each line, `Worker.serve` parses the JSON request, checks the `op` field, and calls `load` or `generate` accordingly.

### Loading a Model
1. `Worker.load(config)` iterates through `config["files"]` and `config["loras"]`.
2. For each file/lora, it calls `resolve_file` from `ai/core/images/image_config.py` to get the path and sends a "loading" event.
3. It constructs the `self.lora_tags` string by appending `<lora:...>` tags based on the configuration.
4. It initializes `self.sd` using `StableDiffusion(**paths, **engine_options)`.
5. It sends a "ready" event upon successful initialization.

### Generating an Image
1. `Worker.generate(job)` first checks if `self.sd` is loaded; otherwise, it raises a `RuntimeError`.
2. It determines the `tiling` flag by calling `use_vae_tiling(job)`, which checks GPU memory via `free_vram_mb()` if the job setting is "auto".
3. It constructs the prompt by combining `job['prompt']` and `self.lora_tags`.
4. It processes any reference images (`job.get("ref_images")`) by decoding them using `open_b64_image`.
5. It loops `n` times, generating one image per iteration, adjusting the seed for each.
6. For each generation, it calls `self.sd.generate_image(**kwargs)` and saves the resulting image to a PNG buffer, encoding it to base64.
7. It sends the final "images" event containing all results and the total generation time.

## Changing it
### Modifying the VAE Tiling Logic
1. Modify the `use_vae_tiling` function in `sd_worker.py` to change the default threshold or the logic for checking GPU memory.
2. If changing the default threshold, ensure the hardcoded value `7500` in `use_vae_tiling` is updated or replaced with a configurable setting.

### Changing the Protocol Structure
1. Modify the expected JSON structure in `Worker.serve` to handle a new operation (`op`).
2. Implement the corresponding logic within `Worker.serve` and potentially create a new method called by `Worker.serve` to handle the new operation's flow.

## Contracts & pitfalls
- The worker expects requests to arrive as one JSON object per line on stdin.
- The worker maintains state (`self.sd`, `self.lora_tags`) between requests; failure to handle state correctly between calls will lead to incorrect results.
- `open_b64_image` assumes valid base64 encoded PNG data is provided in `ref_images`.
- The `die_with_parent` function is specific to Linux and relies on `libc.so.6` for proper VRAM cleanup upon parent termination.
- The `_progress` callback is designed to be non-critical; exceptions during progress reporting are silently ignored.

## Configuration
No configuration.
