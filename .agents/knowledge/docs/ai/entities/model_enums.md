# Model Enums (`src/ai/entities/model_enums.py`)

This file defines several enumeration types (`EngineType`, `ModelType`, `InferenceBackend`) used throughout the system to categorize supported LLM engines, model architectures, and inference hardware.

## Look here to
- Determine which LLM engine type is required for a specific task (e.g., `HUGGINGFACE`, `OLLAMA`).
- Identify the architectural type of a model being used (e.g., `CAUSAL_LM` vs `SEQ2SEQ_LM`).
- Specify the hardware backend for running model inference (e.g., `GPU_CUDA`, `CPU`).
- Find the specific string identifier for a model type when interacting with external services.

## Not here
- Logic for loading or initializing any specific engine or model type; this file only defines the types.
- Details on how the `jarvis-wake` client is implemented; it is only referenced by `VOICE_INPUT`.
- The overall application routing structure; that is handled elsewhere in the repository.

## How it works
Definitions only: no runtime flow. This file defines three distinct enumeration types: `EngineType` lists supported execution environments (like `HUGGINGFACE` or `GEMINI_API`), `ModelType` classifies model architectures (like `CAUSAL_LM` or `OPEN_AI`), and `InferenceBackend` specifies the computational hardware (`GPU_CUDA`, `CPU`).

## Changing it
### Adding a new EngineType
1. Add a new member to the `EngineType` enum (e.g., `NEW_ENGINE = "new_engine"`).
2. Update any calling code that consumes `EngineType` to handle the new value.

### Adding a new ModelType
1. Add a new member to the `ModelType` enum (e.g., `NEW_MODEL = "new_model"`).
2. Update any calling code that consumes `ModelType` to handle the new value.

### Adding a new InferenceBackend
1. Add a new member to the `InferenceBackend` enum (e.g., `NEW_BACKEND = "new_backend"`).
2. Update any calling code that consumes `InferenceBackend` to handle the new value.

## Contracts & pitfalls
- The string values assigned to each enum member (e.g., `"huggingface"`) must match the expected input/output strings of the components that consume them.
- `ModelType.__str__` returns the `.value`, while `ModelType.__repr__` returns the `.name`. Consumers must know which representation to expect.

## Configuration
No configuration.
