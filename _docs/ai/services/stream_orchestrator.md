## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| StreamOrchestrator | /ai/services/stream_orchestrator.py |

This component is responsible for managing the entire lifecycle of a token stream received from an AI model. Its primary responsibility is to ingest raw tokens, sanitize them, route them through various processing stages (such as UI rendering or tool execution), and maintain a coherent state of the conversation history and executed actions. It ensures that tokens are correctly transformed before being presented to the user or used for internal logic.

The `StreamOrchestrator` acts as the central service layer for streaming responses. It orchestrates interactions between several specialized components, including the [OutputPrinter](/ai/extras/output_printer.md) for display, the [SpeechBridge](/ai/modules/voice/speech_bridge.md) for voice output, and a handler manager for determining the token's intent. It integrates the results into a final [StreamResult](/ai/services/stream_orchestrator.md) object upon completion.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| StreamResult | Class | Holds the final results after processing a streaming response, including accumulated text and tool calls. |
| StreamOrchestrator | Class | Orchestrates the processing of a token stream from an AI model. |
| StreamOrchestrator.run | Method | Processes the entire token stream generator, returning a StreamResult. Raises `KeyboardInterrupt` on user interruption. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `run` method iterates over the input stream, first checking for dictionary tokens (native tool calls). If the token is a string, it is sanitized via `_sanitize`, processed by the `OutputPrinter`, and then routed by the `handler` to determine if it should be displayed or treated as a tool call. The `_display_and_relay` method handles both text accumulation and feeding the content to the `speech_bridge`.
- **Side Effects:** Interacts with the console via `OutputPrinter.process_token` and `func.out`, interacts with the network/audio system via `SpeechBridge.feed` and `SpeechBridge.flush`, and mutates internal state (`self.accumulated_text`, `self.tool_calls`).
- **Error Handling:** Catches `KeyboardInterrupt` to gracefully abort the stream and returns a `StreamResult` indicating interruption. It also catches general `Exception`s, flushes the speech bridge, and re-raises the error.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `re`, `unicodedata`, `typing`, `dataclasses`.
- **Internal:** [ai/color.md](/ai/color.md), [ai/functions.md](/ai/functions.md), [ai/extras/output_printer.md](/ai/extras/output_printer.md), [ai/modules/voice/speech_bridge.md](/ai/modules/voice/speech_bridge.md).
