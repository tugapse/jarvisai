## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **VibeVoiceModule** | [modules/voice/vibe_module.py](/modules/voice/vibe_module.py) |

This component implements the `VibeVoice-Realtime-0.5B` text-to-speech model, providing high-quality, real-time audio generation capabilities. Its primary responsibility is to manage the entire lifecycle of the VibeVoice model, from hardware detection and voice embedding loading to running the final inference pipeline.

It functions as a specialized service within the application's voice generation layer. It inherits from [BaseVoiceModule](/ai/modules/voice/base_module.md) and integrates external libraries like `vibevoice` to perform the core synthesis, acting as a dedicated audio generation backend service.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `VibeVoiceModule` | Class | Implements the VibeVoice-Realtime-0.5B text-to-speech model. Initialized with model ID and voice profile. |
| `VibeVoiceModule.__init__` | Method | Initializes the module, setting parameters like `model_id`, `voice_file`, and `volume`. |
| `VibeVoiceModule.preload` | Method | Triggers the complete model loading sequence, preparing the module for inference. |
| `VibeVoiceModule._run_inference` | Method | Converts input text into an audio waveform using the loaded VibeVoice model, returning a NumPy array. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `_initialize_model` method first detects the hardware (`cuda` or `cpu`) and sets the appropriate data type (`float16` or `float32`). It then searches the filesystem for the specified voice profile (`.pt` file). After loading the voice embeddings, it uses `resolve_model` to load the VibeVoice processor and then uses `load_pretrained` to load the core model weights. Inference in `_run_inference` involves processing the text via the processor, running the model generation within a `torch.no_grad()` and `torch.amp.autocast` context, and finally converting the resulting tensor to a NumPy array.
- **Side Effects:** Reads from the filesystem (to locate voice profile files and check for tokenizer snapshots). Interacts with external libraries (`torch`, `vibevoice`) to load large model weights into memory and potentially onto the GPU.
- **Error Handling:** The voice file loading includes a fallback mechanism: if the preferred `voice_file` is not found, it attempts to load the first available `.pt` file in the `assets/voices` directory. The `_run_inference` method returns an array of zeros if the model is not loaded or the input text is empty.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `os`, `torch`, `copy`, `numpy`, `pathlib`, `json`.
- **Internal:** [BaseVoiceModule](/ai/modules/voice/base_module.md), [ai.functions](/ai/functions.md), [ai.core.hf_cache](/ai/core/hf_cache.md).