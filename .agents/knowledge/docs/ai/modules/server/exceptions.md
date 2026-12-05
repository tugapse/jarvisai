# Exceptions Module (`ai/modules/server/exceptions.py`)

This file defines the custom exception hierarchy used throughout the server module for handling session management and model loading failures.

## Look here to
- Define a new specific error when a session file is corrupted during reading.
- Introduce a new error type for when a model configuration file is malformed.
- Change the base exception for session handling to inherit from a different parent class.
- Handle a specific IO failure during session access by raising a different error.

## Not here
- Logic for session file creation or reading: Handled by session management logic.
- Model loading implementation details: Handled by the model engine components.

## How it works
Definitions only: no runtime flow. This file defines several custom exception classes, including `SessionError` (base for session issues) and `ModelError` (base for model issues), and specific subclasses like `SessionNotFoundError` and `ModelLoadError`.

## Changing it
No extension points: change the code directly.

## Contracts & pitfalls
- `SessionNotFoundError` must be raised when a session file is absent.
- `InvalidPathError` must be raised if a path operation attempts to escape the root session directory.
- `ModelBusyError` is raised specifically when a model swap is refused due to active usage.

## Configuration
No configuration.
