# VibeVoiceModule (`src/ai/modules/voice/vibe_module.py`)

This file implements the VibeVoice-Realtime-0.5B text-to-speech model, handling hardware detection, voice profile loading, and audio synthesis using the VibeVoice package.

## Look here to
- How do I ensure the VibeVoice model loads correctly on a specific device (CUDA vs CPU)?
- Where should I modify the voice profile file path if the default search fails?
- How can I change the inference configuration, such as the `cfg_scale` or `num_steps`?
- What is the expected input format for the `_run_inference` method?

## Not here
- The core logic for audio playback and queue management is handled by the base class ([ai/modules/voice/base_module.md](/ai/modules/voice/base_module.md)).
- Model weight loading utilities are provided by the caching system ([ai/core/hf_cache.md](/ai/core/hf_cache.md)).
- General logging and utility functions are in ([ai/functions.md](/ai/functions.md)).

## How it works
### Model Initialization Flow
1. `VibeVoiceModule.__init__` is called, setting up model identifiers and calling `super().__init__` to start audio queues.
2. `preload` calls `_initialize_model` to begin setup.
3. `_initialize_model` detects hardware (`self.device`) and sets `self.model_dtype`.
4. It searches up the directory tree from `__file__` to locate the `assets/voices` directory.
5. It attempts to locate the voice profile specified by `self.voice_file` within that directory; if not found, it falls back to the first available `.pt` file.
6. If a voice path is found, `torch.load` reads the embeddings, which are then recursively cast using `_recursive_cast`.
7. `resolve_model` finds the model source, and `VibeVoiceStreamingProcessor.from_pretrained` loads the processor.
8. `load_pretrained` loads the core model weights onto the detected device.
9. If the model supports it, `set_ddpm_inference_steps` is called to set inference steps to 5.

### Audio Inference Flow
1. `_run_inference` is called with input `text`.
2. It creates a deep copy of `self.voice_embeddings` as `prompt_cache`.
3. `self.processor.process_input_with_cached_prompt` converts the text into tensors, which are then recursively cast.
4. The model generates output within a `torch.no_grad()` block, utilizing `torch.amp.autocast` based on the detected device.
5. The output is extracted from `output.speech_outputs` or `output.wav`/`output.audio`.
6. The resulting tensor is moved to CPU, converted to NumPy, and returned.

## Changing it
### Changing the default Triton FP Fusion setting
1. Modify the line `os.environ.setdefault("TRITON_DEFAULT_FP_FUSION", "1")` to change the default behavior for Triton.

### Altering the voice file search logic
1. Modify the loop in `_initialize_model` that iterates through `p.parents` to change the directory structure being searched for `assets/voices`.
2. Update the fallback logic in `_initialize_model` if the current `try/except StopIteration` block needs modification.

### Adjusting inference parameters
1. Modify the call to `self.model.set_ddpm_inference_steps(num_steps=5)` within `_initialize_model` to change the default number of DDPM steps.
2. Modify the `cfg_scale=1.5` parameter in the `self.model.generate` call within `_run_inference`.

## Contracts & pitfalls
- The module relies on the existence of an `assets/voices` directory relative to the module file for voice profile discovery.
- If the preferred `self.voice_file` is missing, the fallback logic attempts to load the first available `.pt` file in `assets/voices`.
- The `_recursive_cast` method assumes that objects loaded from voice profiles are structured as Tensors, dicts, lists, or objects with `__dict__`.
- The `_run_inference` method returns `np.zeros(1, dtype=np.float32)` if `self.model` is not loaded or if the input text is empty/whitespace.
- The `TRITON_DEFAULT_FP_FUSION` environment variable must be set to "1" to maintain current behavior, as warned by Triton 3.9.

## Configuration
TRITON_DEFAULT_FP_FUSION: Controls the default FP fusion behavior for Triton; default is "1".
