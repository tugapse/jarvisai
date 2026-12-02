## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| Microphone | /ai/core/listen.py |

This component is responsible for managing the capture of audio input from a microphone. Its primary function is to initialize the audio stream using `pyaudio`, read raw audio data in defined chunks, and manage the recording lifecycle, including starting, stopping, and providing the captured audio frames. It solves the problem of providing a standardized, thread-safe interface for capturing user voice input within the application.

The `Microphone` class acts as a specialized service within the application architecture. It inherits from `AsyncExecutor` [ai/chat/command_executor.md], allowing it to integrate asynchronous execution patterns. It utilizes `ai/color.md` for display formatting and is designed to be initiated via its `start_recording` method, fitting into the input handling layer before data is passed to processing components.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `Microphone` | Class | Manages audio recording, initialization, and frame retrieval. |
| `start_recording(callback=None)` | Method | Starts recording audio in a separate thread, optionally executing a callback upon completion. |
| `stop_recording()` | Method | Stops the current audio stream, cleans up resources, and returns the list of recorded audio frames. |
| `save_as_wave(filename)` | Method | Writes the currently held recorded frames into a standard WAV file format. |
| `is_recording()` | Method | Returns a boolean indicating whether the microphone is actively capturing audio. |
| `output_requested()` | Method | Checks if recording is active and stops it if it is, handling output requests. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The recording process is managed within the internal `_run_thread` method. This method initializes `pyaudio`, opens an input stream, and iterates for a set duration, reading fixed-size chunks (`CHUNK`) of audio data into the `self.frames` list. The recording status is controlled by the `self._is_running` flag, which can be toggled by user interaction or external calls.
- **Side Effects:** The component interacts with the operating system to access the microphone hardware via `pyaudio`. It prints status updates to standard output (`print`), which involves I/O operations. It also writes to the filesystem when `save_as_wave` is called.
- **Error Handling:** The `save_as_wave` method explicitly checks if `self.audio` is initialized and raises an `AttributeError` if it is not.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `threading`, `pyaudio`, `wave`, `time`.
- **Internal:** [ai/chat/command_executor.md] (via `AsyncExecutor`), [ai/color.md] (via `Color`).
