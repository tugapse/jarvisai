# BaseVoiceModule (`src/ai/modules/voice/base_module.py`)

This file defines the abstract base class for all voice modules, managing the multi-threaded pipeline for text-to-speech generation, audio buffering, and hardware playback.

## Look here to
- How to implement the core TTS model inference (`_run_inference`) for a specific voice type.
- Where to control the audio output device index (`device_index`) or sample rate (`sample_rate`).
- How to ensure the audio hardware buffer is completely drained after playback finishes (`collect_audio`).
- How to safely stop all background threads and release audio resources (`shutdown`).

## Not here
- The specific implementation of the TTS model inference logic (must be in a subclass).
- The definition of the audio hardware library (PyAudio is imported locally within `_init_audio_hardware`).
- The overall application entry point or module registration (see `__init__.md`).

## How it works
### Initialization and Thread Startup
1. `BaseVoiceModule.__init__` sets up queues (`_text_queue`, `_audio_queue`) and starts two daemon threads: `_generation_loop` and `_playback_loop`.
2. `_generation_loop` continuously pulls text from `_text_queue`, calls the abstract `_run_inference`, and pushes the resulting audio array to `_audio_queue`.
3. `_playback_loop` continuously pulls audio chunks from `_audio_queue`, initializes hardware via `_init_audio_hardware` if necessary, resamples the audio if `active_sample_rate` differs from `sample_rate`, applies volume scaling, and writes the data to the active stream.

### Audio Hardware Initialization
1. `_init_audio_hardware` attempts to open a PyAudio stream using a prioritized list of sample rates (`[self.sample_rate, 44100, 48000]`) while suppressing stderr noise using `_silence_stderr`.
2. If all rates fail, `func.log` is called with a critical error.

### Playback Completion
1. `collect_audio` first calls `self._text_queue.join()` to wait for all submitted text to be processed by the generation loop.
2. It then calls `self._audio_queue.join()` to wait for all generated audio chunks to be consumed by the playback loop.
3. Finally, it executes `time.sleep(2)` to ensure the underlying audio hardware buffer drains completely.

## Changing it
### Changing the Audio Output Device
1. Modify the `device_index` passed to `BaseVoiceModule.__init__`.
2. Ensure the target subclass correctly handles the initialization if it overrides any setup logic.

### Modifying Audio Resampling Behavior
1. Adjust the sample rates tested in `_init_audio_hardware` if new hardware profiles need support.
2. Modify the interpolation logic within `_playback_loop` if a different resampling algorithm is required.

### Changing the Audio Buffer Drain Time
1. Adjust the `time.sleep(2)` duration within `collect_audio` to match the expected latency of the target audio hardware.

## Contracts & pitfalls
- The `_run_inference` method *must* return a non-empty `np.ndarray` or `None` to ensure the audio pipeline does not stall or crash.
- `collect_audio` relies on `time.sleep(2)` being sufficient to drain the hardware buffer; insufficient time will result in cut-off audio.
- The `_silence_stderr` context manager is critical for preventing noise from PyAudio initialization; do not bypass it during hardware setup.
- The volume is clamped between 0.0 and 2.0 in `__init__`; values outside this range will be silently clipped.

## Configuration
No configuration.
