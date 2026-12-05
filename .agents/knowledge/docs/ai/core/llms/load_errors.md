# Load Errors (`ai/core/llms/load_errors.py`)

This file defines custom exceptions specifically for errors encountered while loading a local model, ensuring these errors are independent of engine-specific imports.

## Look here to
- Define a specific error when a model exceeds available GPU memory.
- Create a custom exception type for GPU memory allocation failures during model loading.
- Capture diagnostic information like `model_path` and `log_tail` when a load fails.

## Not here
- Model loading logic: This file only defines the error structure, not the loading process itself.
- Engine-specific logging or GPU management: The errors are designed to be free of engine imports.

## How it works
### Defining GpuMemoryError
1. An instance of `GpuMemoryError` is created, inheriting from `RuntimeError`.
2. The constructor accepts a message, and optionally captures `model_path`, `n_gpu_layers`, and `log_tail` for detailed failure reporting.

## Changing it
### Modifying GpuMemoryError attributes
1. Update the `__init__` signature in `GpuMemoryError` to include new diagnostic fields.
2. Update any calling code that instantiates `GpuMemoryError` to provide the new required or optional arguments.

## Contracts & pitfalls
- `GpuMemoryError` must be raised by code that has already interacted with the engine's GPU allocation mechanism.
- The attributes (`model_path`, `n_gpu_layers`, `log_tail`) are expected to be populated by the caller when the failure occurs.

## Configuration
No configuration.
