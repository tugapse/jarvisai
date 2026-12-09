# SdCppImageEngine (`src/ai/core/images/sd_cpp_engine.py`)

This file manages the lifecycle of an external, dedicated worker process (`sd_worker`) responsible for running Stable Diffusion generation tasks, handling model loading, job submission, and resource cleanup.

## Look here to
- How do I start the image generation worker process and load the model?
- What is the correct way to submit a single generation job to the running worker?
- How do I gracefully stop the worker process to free GPU memory?
- Where is the timeout setting for forcefully stopping the worker?
- How can I monitor the worker's standard error output during operation?

## Not here
- The definition of the image model configuration: see [ai/core/images/image_config.md](/ai/core/images/image_config.md).
- The logic of the worker process itself: see [ai/core/images/sd_worker.md](/ai/core/images/sd_worker.md).
- The general utility functions used for logging/debugging: see [ai/functions.md](/ai/functions.md).

## How it works
### Starting and Loading the Model
1. Call `SdCppImageEngine.__init__` with a key and `ImageModelConfig`.
2. Call `load(on_progress)`:
    a. The `_lock` ensures only one operation runs at a time.
    b. `_start()` is called, which determines the Python executable, sets up the `PYTHONPATH` environment, and spawns the `sd_worker` process using `subprocess.Popen`.
    c. A daemon thread starts `_drain_stderr` to capture worker output.
    d. `_send({"op": "load", "config": self.config.to_worker()})` sends the load command to the worker's stdin.
    e. `_read_until("ready", on_progress)` blocks, reading stdout until the "ready" event is received, processing progress updates along the way.
    f. The return value is the `load_s` time recorded by the worker.

### Generating an Image Job
1. Call `generate(job, on_progress)`:
    a. The `_lock` ensures mutual exclusion.
    b. It checks `self.alive` to ensure the model is loaded.
    c. `_send({"op": "generate", "job": job})` submits the job payload to the worker's stdin.
    d. `_read_until("images", on_progress)` blocks, reading stdout until the "images" event is received, processing progress updates.

### Unloading and Killing the Worker
1. Call `unload()`:
    a. It attempts a graceful shutdown by sending `{"op": "quit"}` to the worker's stdin.
    b. It waits up to `QUIT_TIMEOUT` seconds for the process to exit.
    c. It calls `_kill()` to ensure the process is terminated and resources are released.
2. Call `cancel()`:
    a. This immediately calls `_kill()`, forcefully stopping the worker process without attempting a graceful quit.

## Changing it
### Modifying Worker Startup Environment
1. Change the logic within `_start()` to alter the `env` dictionary passed to `subprocess.Popen`.
2. If changing the default Python executable, modify the check for `WORKER_PYTHON_ENV` in `_start()`.

### Changing Job Submission Payload
1. Modify the dictionary structure passed to `_send()` within `generate()` to change the structure of the `job` payload sent to the worker.
2. If the worker expects a different event name upon completion, update the final argument in the call to `_read_until()` within `generate()`.

## Contracts & pitfalls
- The worker process must be started via `_start()` before any calls to `generate()` or `load()` can succeed.
- `_lock` ensures that only one operation (load or generate) interacts with the worker at a time.
- `unload()` attempts a graceful shutdown; if this fails, `_kill()` is called, which forcefully terminates the process.
- The worker must emit a JSON object on stdout for every event, or `_read_until` will raise an `ImageEngineError` if the process dies unexpectedly.
- The `_stderr_tail` buffer has a maximum size of 40 lines; older messages are discarded.

## Configuration
WORKER_PYTHON_ENV: Controls the Python executable path used to launch the worker process. Default is `sys.executable`.
QUIT_TIMEOUT: Controls the maximum time (in seconds) the worker is given to exit during an `unload()` call. Default is 10.0.
