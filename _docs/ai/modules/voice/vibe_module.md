## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| VibeVoiceModule | [ai/modules/voice/vibe_module.py](/ai/modules/voice/vibe_module.py) |

This component, `VibeVoiceModule`, is responsible for implementing the VibeVoice-Realtime-0.5B text-to-speech model. Its primary responsibility is to handle the entire lifecycle of audio generation, from hardware detection and voice profile loading to running the inference pipeline using the VibeVoice package. It ensures high-quality, real-time audio synthesis by managing model weights and processing inputs correctly.

This module functions as a specialized service within the application's voice generation pipeline. It inherits from [BaseVoiceModule](/ai/modules/voice/base_module.md) and relies on utilities from [ai/functions.md](/ai/functions.md) and [ai/core/hf_cache.md](/ai/core/hf_cache.md) to manage model loading and configuration. It acts as the core engine for text-to-speech functionality, feeding generated audio back into the system for playback.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `VibeVoiceModule` | Class | Implements the VibeVoice-Realtime-0.5B text-to-speech model, handling model loading and audio generation. |
| `VibeVoiceModule.preload()` | Method | Triggers the model loading sequence, preparing the module for inference. |
| `VibeVoiceModule._run_inference(text: str)` | Method | Converts input text into an audio waveform using the loaded VibeVoice model, returning a NumPy array. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The module first detects the available hardware (CUDA or CPU) and determines the appropriate data type. It then searches the file system for a specified voice profile (`.pt` file) within an `assets/voices` directory. After loading the voice embeddings, it uses `resolve_model` and `load_pretrained` to load the VibeVoice model and processor. Inference is executed within a `torch.no_grad()` block, utilizing `torch.amp.autocast` for optimized computation.
- **Side Effects:** Reads from the filesystem (to locate voice profile files and check for tokenizer snapshots). Interacts with external libraries (`vibevoice`, `torch`) to load large model weights and performs tensor operations on the selected device.
- **Error Handling:** Includes fallbacks if the preferred voice file is not found, attempting to load the first available `.pt` file in the assets directory. It handles potential `OSError` or `ValueError` during JSON parsing in `_text_tokenizer_cached`.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- None

**Module Dependencies:**
- **Standard/External:** `torch`, `numpy`, `pathlib`, `copy`
- **Internal:** [ai/modules/voice/base_module.py](/ai/modules/voice/base_module.md), [ai/functions.py](/ai/functions.md), [ai/core/hf_cache.py](/ai/core/hf_cache.md)
