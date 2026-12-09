# Exceptions Module (`ai/modules/server/exceptions.py`)

This file defines the custom exception hierarchy used throughout the server module for handling session and model-related errors.

## Look here to
- Define a new specific error when a session operation fails in a particular way.
- Implement error handling logic for when a requested model configuration is missing.
- Catch specific session file access issues like path traversal attempts.
- Create a new type of error for when a model swap is blocked.

## Not here
- Session file creation or reading logic: Handled elsewhere.
- Model loading or engine execution: Handled elsewhere.

## How it works
Definitions only: no runtime flow. This file defines several exception classes inheriting from `Exception` or `SessionError` to categorize failures.

### Session Errors
The `SessionError` hierarchy defines:
1. `SessionNotFoundError`: Raised when a session file is absent.
2. `InvalidPathError`: Raised when a path operation attempts to leave the root session directory.
3. `SessionAccessError`: Raised for general I/O issues during session handling.

### Model Errors
The `ModelError` hierarchy defines:
1. `ModelNotFoundError`: Raised when a requested model lacks a configuration file.
2. `ModelLoadError`: Raised when a model config exists but the loading process fails.
3. `ModelBusyError`: Raised when a model swap is rejected because the current model is active.

## Changing it
No extension points: change the code directly.

## Contracts & pitfalls
- Any code catching `SessionError` must be prepared to handle `SessionNotFoundError`, `InvalidPathError`, and `SessionAccessError` specifically if granular recovery is needed.
- `ModelLoadError` implies the configuration file was present, meaning the failure is in the loading mechanism, not the file discovery.

## Configuration
No configuration.
