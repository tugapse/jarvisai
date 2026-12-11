# ModelEnums (`src/ai/entities/model_enums.py`)

This file defines the enumeration types (`EngineType`, `ModelType`, `InferenceBackend`) used throughout the system to categorize supported LLM engines, model architectures, and inference hardware.

## Look here to
- What are the supported LLM engines (e.g., HuggingFace, Ollama, Gemini)?
- How do I specify the architectural type of a model (e.g., Causal LM vs. Seq2Seq)?
- Which hardware backends are available for running inference (e.g., CUDA, CPU)?
- Where is the definition for the `VOICE_INPUT` engine type located?

## Not here
- The logic for how a specific engine type (like `HUGGINGFACE`) is initialized or used is defined elsewhere.
- The specific implementation details of the Gemini API calls are not in this file.

## How it works
Definitions only: no runtime flow. This file defines three distinct enumerations: `EngineType` lists supported execution environments, `ModelType` classifies model architectures and sources, and `InferenceBackend` specifies the computational hardware.

## Changing it
### Adding a new EngineType
1. Add a new member to the `EngineType` enum.
2. Ensure any consuming code that handles engine selection is updated to recognize the new value.

### Adding a new ModelType
1. Add a new member to the `ModelType` enum, providing a descriptive value.
2. Update any system components that rely on model classification to handle the new type.

### Adding a new InferenceBackend
1. Add a new member to the `InferenceBackend` enum.
2. Update inference pipeline components to support the new hardware identifier.

## Contracts & pitfalls
- The string representation of `ModelType` is derived from its `.value` attribute, which is used by `__str__`.
- `ModelType.__repr__` returns the enum member's name, which is the standard Python representation.
- The string values defined in `EngineType` must match the expected input strings for the respective backend modules.

## Configuration
No configuration.
