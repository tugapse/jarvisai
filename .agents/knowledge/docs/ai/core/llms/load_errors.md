# Load Errors (`ai/core/llms/load_errors.py`)

This file defines custom exceptions specifically for errors encountered during the loading of local models, ensuring these errors are independent of the main engine imports.

## Look here to
- Define a new specific error type for model loading failures.
- Capture details like `model_path` or `n_gpu_layers` when a model fails to load.
- Determine the specific exception raised when GPU memory allocation fails during model loading.

## Not here
- The logic for GPU memory allocation itself (this is an error wrapper).
- The implementation details of the model loading process.

## How it works
### Defining GpuMemoryError
1. An instance of `GpuMemoryError` is created, inheriting from `RuntimeError`.
2. The constructor accepts a message, and optionally captures `model_path`, `n_gpu_layers`, and `log_tail` for diagnostic context.

## Changing it
### Adding a new model loading error
1. Define a new class inheriting from `RuntimeError` in this file.
2. Implement the constructor to capture relevant context specific to the new error type.

## Contracts & pitfalls
- `GpuMemoryError` assumes that `model_path`, `n_gpu_layers`, and `log_tail` are strings or `None` when instantiated.
- The error is designed to be raised by the model loading mechanism, which must provide the necessary diagnostic context upon failure.

## Configuration
No configuration.
