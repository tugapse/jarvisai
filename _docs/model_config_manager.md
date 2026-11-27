## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **ModelConfigManager** | [ai/model_config_manager.py](/ai/model_config_manager.py) |

This component is responsible for centralizing the logic required to manage model configurations across various architectural types. Its primary responsibility is to generate standardized configuration dictionaries for different model paradigms (like Causal LM, Gemini, Ollama, etc.) and to handle the persistence (loading and saving) of these configurations to JSON files.

It serves as a core configuration service within the application architecture. It abstracts the specifics of each model type, allowing other parts of the system to request a configuration based only on a `ModelType` enum, without needing to know the internal structure of, for example, an `_generate_ollama_config` versus a `_generate_gemini_config`.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `ModelConfigManager.generate_default_config` | Static Method | Generates a default model configuration dictionary based on the specified model name and model type. Takes `model_name` (str) and `model_type` (ModelType) as input, returning a `dict`. |
| `ModelConfigManager.load_config` | Static Method | Loads and parses a JSON model configuration file from a given filepath. Takes `filepath` (str) as input and returns the loaded `dict`. Raises `FileNotFoundError` or `json.JSONDecodeError`. |
| `ModelConfigManager.save_config` | Static Method | Saves a model configuration dictionary to a specified JSON file. Takes `config` (dict) and `filepath` (str) as input. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `generate_default_config` method acts as a dispatcher, mapping a `ModelType` to the appropriate private generation method. Each private generation method (`_generate_..._config`) constructs a specific dictionary structure tailored to that model type's requirements (e.g., including `gguf_filename` for GGUF or `n_ctx` for Gemini). `load_config` uses `json.load` to deserialize data from a file path.
- **Side Effects:** Reads from the filesystem when calling `load_config` and writes to the filesystem when calling `save_config`.
- **Error Handling:** `load_config` explicitly checks for file existence (`FileNotFoundError`) and catches `json.JSONDecodeError` during parsing. `save_config` catches general exceptions during file writing.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `json`, `os`, `sys`, `argparse`
- **Internal:** [ai.entities.model_enums.ModelType](/ai/entities/model_enums.md), [ai.functions as func](/ai/functions.md), [ai.color.Color](/ai/color.md)