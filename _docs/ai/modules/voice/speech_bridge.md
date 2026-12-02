## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| SpeechBridge | [ai/modules/voice/speech_bridge.py](/ai/modules/voice/speech_bridge.py) |

This component is responsible for acting as the intermediary layer between raw textual input and the actual voice synthesis engine. Its primary responsibility is to ingest large streams of text, perform necessary cleaning, transformation, and intelligent segmentation before passing manageable chunks to the voice module. It specifically handles complex formatting issues like markdown, list markers, and file path syntax to ensure the resulting audio output sounds natural.

The `SpeechBridge` fits into the application's service layer, bridging the text processing pipeline with the audio output subsystem. It relies on an external `voice_module` (passed during initialization) to handle the final synthesis. It utilizes utilities from [ai/color.md](/ai/color.md) for debugging output and [ai/functions.md](/ai/functions.md) for general utility calls, managing the flow of data between the input stream and the voice service.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `SpeechBridge` | Class | Manages text buffering, cleaning, and chunking for voice synthesis. |
| `feed(text: str)` | Method | Feeds a chunk of text into the bridge, handling code block detection and text processing. |
| `flush()` | Method | Sends any remaining buffered text to the voice module and resets the buffer. |
| `abort()` | Method | Stops ongoing speech synthesis and clears the internal state of the bridge. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The bridge processes text by first stripping markdown elements (headers, bold/italic, list markers). It then uses regex to transform file paths into natural language phrases. Text is accumulated in an internal buffer, and upon detecting a sentence boundary, the buffer is split, the sentence chunk is sent to the voice module, and the buffer is updated with the remainder. Code blocks are detected via ```` delimiters, triggering specific announcements.
- **Side Effects:** Interacts with the external `voice_module` by calling `process_token` and `abort`. It also performs console output via `func.out` when `debug` is True.
- **Error Handling:** The `feed` method includes a check (`if not self.voice: return`) to gracefully handle initialization where the voice module might be missing.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `re`, `random`, `typing`
- **Internal:** [ai/functions.md](/ai/functions.md), [ai/color.md](/ai/color.md)
