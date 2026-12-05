# BaseVoiceModule (`src/ai/modules/voice/base_module.py`)

This file defines the abstract base class for all voice modules, orchestrating the entire pipeline from text input to hardware audio playback using dedicated threads.

## Look here to
- How to ensure the audio hardware stream is properly initialized and handles sample rate discrepancies.
- What steps are required to stop the TTS generation and playback threads cleanly using `abort()`.
- Where to implement the core TTS inference logic for a specific voice model.
- How to wait until all queued audio has finished playing on the hardware buffer using `collect_audio()`.

## Not here
- The specific implementation of the TTS model inference: this is handled by subclasses implementing `_run_inference`.
- The definition of the audio device index or sample rate: these are passed during initialization.
- The detailed logging mechanism: this relies on `ai.functions.log`.

## How it works
### Initialization and Thread Startup
1. `BaseVoiceModule.__init__` sets up queues (`_text_queue`, `_audio_queue`) and starts two daemon threads: `_generation_loop` and `_playback_loop`.
2. `_generation_loop` continuously pulls text from `_text_queue`, calls the abstract `_run_inference(text)`, and places the resulting audio array into `_audio_queue`.
3. `_playback_loop` continuously pulls audio chunks from `_audio_queue`. If `self.stream` is `None`, it calls `_init_audio_hardware()`. It then resamples the audio if `self.active_sample_rate` differs from `self.sample_rate`, applies volume scaling, and writes the data to the stream.

### Hardware Initialization Flow
1. `_init_audio_hardware` attempts to create a PyAudio stream by iterating through `[self.sample_rate, 44100, 48000]`.
2. It uses `_silence_stderr` context manager to suppress potential noise during initialization.
3. If all rates fail, it calls `func.log` with a critical error.

### Audio Completion Flow
1. `collect_audio` first calls `self._text_queue.join()` to wait for all submitted text to be processed by the generation loop.
2. It then calls `self._audio_queue.join()` to wait for all generated audio chunks to be consumed by the playback loop.
3. Finally, it pauses for 2 seconds (`time.sleep(2)`) to allow the underlying hardware buffer to drain completely.

## Changing it
### Modifying Audio Hardware Initialization Rates
1. Modify the `rates` list inside `_init_audio_hardware` to include new sample rates to test against.
2. Ensure the new rate is compatible with the hardware if the current list fails to find a match.

### Changing Volume Clamping Behavior
1. Adjust the `np.clip` call in `__init__` to change the acceptable range for the `volume` parameter (currently 0.0 to 2.0).

## Contracts & pitfalls
- The `_run_inference` method *must* return a non-empty `np.ndarray` for successful processing; returning `None` is handled but results in no audio being queued.
- `collect_audio` relies on a fixed `time.sleep(2)` tail; this value should be adjusted if audio clipping or premature stopping is observed on specific hardware.
- The `_playback_loop` assumes that if `self.stream.write()` fails, setting `self.stream = None` is sufficient to trigger re-initialization on the next chunk.
- The `abort()` method clears queues but does not guarantee immediate thread termination; the threads rely on `_is_running` flag checks.

## Configuration
No configuration.
