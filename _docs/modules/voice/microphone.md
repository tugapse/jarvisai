## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| Microphone | /modules/voice/microphone.py |

This component is responsible for capturing raw audio input from a microphone. It manages the entire process of initializing the audio stream, reading audio chunks at a specified sample rate, and accumulating these frames into a buffer. It provides mechanisms for both timed recording and interrupt-driven stopping, allowing the captured data to be processed later.

The `Microphone` class acts as a specialized service layer within the application's input handling architecture. It inherits from `AsyncExecutor` to integrate asynchronous execution capabilities. It interfaces with external audio hardware via `pyaudio` and provides the raw audio data to downstream processors, such as those potentially managed by [AsyncExecutor](/ai/chat/command_executor.md).

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `Microphone` | Class | Manages audio recording and processing. Initializes with recording parameters and provides methods to control the capture lifecycle. |
| `Microphone.start_recording` | Method | Initiates audio recording, optionally executing a callback upon completion. |
| `Microphone.stop_recording` | Method | Halts the current audio stream, cleans up resources, and returns the collected audio frames. |
| `Microphone.save_as_wave` | Method | Writes the currently held audio frames to a specified `.wav` file on the filesystem. |
| `Microphone.is_recording` | Method | Returns a boolean indicating the current recording status. |
| `Microphone.output_requested` | Method | Checks if recording is active and stops it if it is, typically in response to an external system signal. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The recording process runs within a dedicated thread initiated by `run()`. It continuously reads fixed-size chunks of audio data from the `pyaudio` stream, appending them to the internal `self.frames` list. During recording, it updates a console display in real-time using ANSI escape codes to show elapsed time. Stopping is triggered either by reaching `max_record_seconds` or by external interruption (e.g., user input via `_check_input`).
- **Side Effects:** Reads from the microphone hardware (I/O), writes to the console (I/O), and writes to the filesystem when `save_as_wave` is called.
- **Error Handling:** The `save_as_wave` method raises an `AttributeError` if the `self.audio` object is not initialized before attempting to save.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `threading`, `pyaudio`, `wave`, `time`
- **Internal:** [AsyncExecutor](/ai/chat/command_executor.md), [Color](/ai/color.md)