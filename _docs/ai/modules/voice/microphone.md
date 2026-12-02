## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| Microphone | /ai/modules/voice/microphone.py |

This component is responsible for managing the capture of audio input from a microphone. It encapsulates the logic for initializing audio streams, reading raw audio chunks at a specified sample rate, and managing the recording lifecycle, including starting, stopping, and retrieving the captured audio frames.

It functions as a specialized service within the application's voice module. It inherits from [AsyncExecutor](/ai/chat/command_executor.md), allowing it to integrate into the asynchronous command execution flow, and utilizes [Color](/ai/color.md) for displaying user-facing status messages during the recording process.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `Microphone` | Class | Manages the process of capturing audio input from the microphone, allowing for timed or interrupt-driven recording, and providing the raw audio frames for subsequent processing. |
| `start_recording` | Method | Starts recording audio in a separate thread. Accepts an optional callback function to execute upon completion. |
| `stop_recording` | Method | Stops recording audio immediately and returns the list of recorded audio frames. |
| `save_as_wave` | Method | Saves the currently recorded audio frames into a standard WAV file format. |
| `is_recording` | Method | Checks the current operational state to determine if the microphone is actively recording. |
| `output_requested` | Method | Handles an external request to stop recording if the microphone is currently active. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `_run_thread` method initializes PyAudio and opens an input stream. It then iterates for a duration determined by `max_record_seconds`, reading fixed-size chunks (`CHUNK`) of audio data into the `self.frames` list. Status updates are printed to the console, dynamically updating the line using ANSI escape codes.
- **Side Effects:** The code interacts with the operating system to access the microphone hardware (via PyAudio). It performs console I/O (printing status messages) and reads/writes to the filesystem when `save_as_wave` is called.
- **Error Handling:** The `save_as_wave` method explicitly raises an `AttributeError` if the `self.audio` object is not initialized before attempting to save the file.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `threading`, `wave`, `time`, `pyaudio` (imported internally in `_run_thread`).
- **Internal:** [ai/chat/command_executor.py](/ai/chat/command_executor.md), [ai/color.py](/ai/color.md).
