## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| BaseVoiceModule | [ai/modules/voice/base_module.py](/ai/modules/voice/base_module.py) |

This component defines the abstract base class for managing the entire Text-to-Speech (TTS) pipeline. Its primary responsibility is to orchestrate the asynchronous flow of text input, model inference, and final audio playback. It manages the necessary threading, hardware initialization, and buffering mechanisms required to deliver smooth, uninterrupted synthesized speech.

This class serves as the core service layer for voice generation within the application. It acts as a controller, coordinating between the input queue (`_text_queue`), the generation logic (implemented by subclasses via `_run_inference`), and the output playback thread (`_playback_loop`). It relies on the abstract methods defined within it to delegate the actual TTS computation to concrete implementations, such as those found in other specialized voice modules.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `BaseVoiceModule` | Class | Abstract base class managing the TTS pipeline lifecycle. |
| `process_token(text: str)` | Method | Adds a new piece of text to the processing queue for TTS generation. |
| `abort()` | Method | Stops all ongoing generation and playback processes immediately by signaling worker threads. |
| `collect_audio()` | Method | Blocks execution until all queued text has been processed and the underlying audio hardware buffer has fully drained. |
| `shutdown()` | Method | Gracefully stops all threads and releases all associated audio hardware resources. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The class operates using two dedicated daemon threads: `_generation_loop` and `_playback_loop`. Text is placed in `_text_queue`, consumed by the generation loop, passed to the abstract `_run_inference` method, and the resulting audio array is placed in `_audio_queue`. The playback loop consumes this audio, handles resampling if the hardware rate differs from the requested rate, applies the volume multiplier, and writes the data to the active audio stream.
- **Side Effects:** The code interacts with the operating system via `os.open` and `os.dup2` within `_silence_stderr` to redirect standard error. It initializes and interacts with external audio hardware via PyAudio (`self.pa`, `self.stream`). It also uses `time.sleep(2)` in `collect_audio` to ensure hardware buffer drainage.
- **Error Handling:** The `_init_audio_hardware` method attempts initialization across multiple sample rates and logs a critical error via `ai/functions.md` if no rate is supported. The playback loop includes a `try...except` block around `self.stream.write()` to handle potential stream errors by setting `self.stream = None`.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `os`, `time`, `threading`, `queue`, `numpy`, `contextlib`, `sys`, `abc`, `typing`, `pyaudio` (imported conditionally).
- **Internal:** [ai/functions.md](/ai/functions.md)
