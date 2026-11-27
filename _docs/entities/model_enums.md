## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **model_enums** | [entities/model_enums.py](/entities/model_enums.py) |

This component serves as a centralized registry for defining various enumerated types critical to the AI engine's operation. It establishes distinct, named constants for different types of LLM engines, model architectures, and inference backends that the system can utilize. By using enums, it ensures type safety and prevents the use of arbitrary, misspelled strings throughout the codebase.

This file functions as a core data model definition layer within the application's entity structure. It provides the necessary vocabulary for other services, such as the [InferenceBackend](/entities/model_enums.md) or model selection logic, to reliably communicate which specific engine or model type is being requested or used.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `EngineType` | Enum | Defines supported LLM engine types: `HUGGINGFACE`, `OLLAMA`, `GGUF`, `VOICE_ENGINE`, `VECTOR_MEMORY`, `GEMINI_API`, `GEMINI_VERTEX`, `SERVER`, and `CLIENT`. |
| `ModelType` | Enum | Defines architectural types of supported language models: `CAUSAL_LM`, `SEQ2SEQ_LM`, `OLLAMA`, `GGUF`, `GEMINI`, `OPEN_AI`, and `JARVIS`. Includes custom `__str__` and `__repr__` methods. |
| `InferenceBackend` | Enum | Defines the computational hardware or backend used for model inference: `GPU_CUDA`, `GPU_AMD`, and `CPU`. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The classes are simple enumerations. `ModelType` overrides `__str__` to return the enum's value and `__repr__` to return the enum's name.
- **Side Effects:** None.
- **Error Handling:** None.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `enum`
- **Internal:** None