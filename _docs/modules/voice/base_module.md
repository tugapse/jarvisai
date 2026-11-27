## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **BaseVoiceModule** | [modules/voice/base_module.py](/modules/voice/base_module.py) |

This component serves as the abstract foundation for all voice-related operations within the system, acting as the core Voice Orchestrator. Its primary responsibility is to manage the end-to-end pipeline for Text-to-Speech (TTS), encompassing text queuing, model inference execution, audio hardware initialization, and synchronized playback. It abstracts away complex threading, buffer management, and hardware interaction details from concrete implementations.

It functions as a high-level service layer within the application architecture. Subclasses inherit from this class to provide specific TTS model implementations (via `_run_inference`), while the base class handles the operational plumbing—such as the dedicated generation and playback threads, volume control, and ensuring the audio stream drains correctly via `collect_audio()`—integrating with other functional components like [ai.functions](/ai/functions.md) for logging.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `BaseVoiceModule` | Class | Abstract base class managing TTS pipeline lifecycle. |
| `process_token(text: str)` | Method | Adds a new text string to the internal queue for asynchronous TTS generation. |
| `abort()` | Method | Immediately halts all ongoing generation and playback processes by setting an abort signal and clearing queues. |
| `collect_audio()` | Method | Blocks execution until all queued text has been processed into audio and the underlying audio hardware buffer has fully drained. |
| `shutdown()` | Method | Gracefully terminates the module, stopping threads and releasing all PyAudio and hardware resources. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The module operates using two dedicated daemon threads: `_generation_loop` consumes text from `_text_queue` and calls the abstract `_run_inference` method, placing results in `_audio_queue`. The `_playback_loop` consumes audio from `_audio_queue`, handles necessary resampling (if `active_sample_rate` differs from `sample_rate`), applies volume scaling, and writes the data to the active PyAudio stream. `collect_audio` ensures synchronization by joining both queues and then pausing to allow the hardware buffer to empty.
- **Side Effects:** Interacts heavily with external hardware via `pyaudio` for audio output. It uses `os` and `sys` to redirect `stderr` during hardware initialization (`_silence_stderr`), which is a form of state mutation/redirection. It spawns and manages two background threads (`_gen_thread`, `_play_thread`).
- **Error Handling:** `_init_audio_hardware` attempts multiple sample rates (`24000`, `44100`, `48000`) and falls back to logging a critical error via `ai.functions.log` if no rate succeeds. The playback loop catches exceptions during `stream.write()` and sets `self.stream = None` to attempt re-initialization.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `os`, `time`, `threading`, `queue`, `numpy`, `pyaudio`, `contextlib`, `sys`, `abc`, `typing`.
- **Internal:** [ai.functions](/ai/functions.md).