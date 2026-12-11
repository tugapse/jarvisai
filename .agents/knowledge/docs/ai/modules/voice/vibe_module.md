# VibeVoiceModule (`src/ai/modules/voice/vibe_module.py`)

This file implements the VibeVoice-Realtime-0.5B text-to-speech model, handling hardware detection, voice embedding loading, and audio generation via the VibeVoice package.

## Look here to
- How to change the default model ID or voice profile file used for TTS?
- Where to modify the inference steps for the VibeVoice model?
- How to force the module to run on CPU instead of auto-detecting CUDA?
- How to locate or change the path to the voice profile `.pt` files?
- What are the parameters controlling the audio output volume?

## Not here
- The core logic for audio playback and queue management is handled by the base class ([ai/modules/voice/base_module.md](/ai/modules/voice/base_module.md)).
- The mechanism for resolving model paths and checking local snapshots is in ([ai/core/hf_cache.md](/ai/core/hf_cache.md)).
- General logging utilities are available in ([ai/functions.md](/ai/functions.md)).

## How it works
### Initialization and Preloading
1. The `VibeVoiceModule` is initialized with `model_id` and `voice_file`, setting up base module parameters like `sample_rate=24000`.
2. `preload()` calls `_initialize_model()` to begin setup.
3. `_initialize_model()` first detects hardware (`self.device`) and sets the model data type (`self.model_dtype`).
4. It then searches up the directory tree from the current file's location to find the `assets/voices` directory.
5. If a `voice_file` is provided and found in `assets/voices`, its embeddings are loaded using `torch.load` and cast via `_recursive_cast`. A fallback mechanism searches for any `.pt` file if the preferred voice is missing.
6. The processor is loaded using `VibeVoiceStreamingProcessor.from_pretrained` after resolving the model source via `resolve_model`.
7. The core model weights are loaded using `load_pretrained` and moved to the detected device.
8. If the model supports it, `set_ddpm_inference_steps(num_steps=5)` is called.

### Running Inference
1. `_run_inference(text)` is called with input text.
2. A deep copy of `self.voice_embeddings` is created as `prompt_cache`.
3. `self.processor.process_input_with_cached_prompt` converts the text into raw inputs, which are then cast to the correct device/dtype.
4. The model generates output within a `torch.no_grad()` block, utilizing `torch.amp.autocast` based on the device.
5. The resulting audio tensor is extracted from `output.speech_outputs` or `output.wav`/`output.audio`.
6. The tensor is moved to CPU, converted to a NumPy array, and returned.

## Changing it
### Changing the default TTS model or voice profile
1. Modify the `model_id` argument in the `VibeVoiceModule.__init__` call.
2. Modify the `voice_file` argument in the `VibeVoiceModule.__init__` call.
3. If changing the voice file, ensure the corresponding `.pt` file exists in the `assets/voices` directory relative to the module's location.

### Adjusting inference quality/speed
1. Modify the `num_steps=5` argument within `self.model.set_ddpm_inference_steps(num_steps=5)` inside `_initialize_model()`.
2. If changing the `cfg_scale=1.5` in `_run_inference()`, this affects the generation quality.

## Contracts & pitfalls
- The module assumes that the `assets/voices` directory structure exists relative to the module file for voice embedding loading.
- The fallback logic in `_initialize_model` will select the first available `.pt` file if the specified `voice_file` is missing.
- `_recursive_cast` must correctly handle all nested structures (Tensors, dicts, lists, objects) to ensure data integrity across device/dtype changes.
- The `_run_inference` method returns an array of zeros if `self.model` is not loaded or if the input text is empty/whitespace.
- The `TRITON_DEFAULT_FP_FUSION` environment variable is set to "1" to maintain current behavior, and changing this may affect TTS thread warnings.

## Configuration
TRITON_DEFAULT_FP_FUSION: Controls FP fusion behavior in Triton; defaults to "1".
