## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **ThinkingAnimationHandler** | [extras/think_parser.py](/extras/think_parser.py) |

This component is responsible for parsing and managing the state transitions associated with LLM "thinking" tags (`<think>...</think>`) within a streamed output. Its primary responsibility is to intercept these tags, manage the visual representation of the thinking process (via spinners, dots, or progress bars), and correctly buffer the subsequent text output.

It functions as a specialized stateful processor within the application's streaming pipeline. It integrates with the [ThinkingLogManager](/ai/extras/thinking_log_manager.md) to record thinking events and uses the `ai.functions` module for output rendering, effectively acting as a presentation layer utility for internal LLM deliberation states.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `ThinkingAnimationHandler` | Class | Manages the state and display logic for LLM thinking tags. |
| `process_token_and_thinking_state` | Method | Processes a raw token string, updating the internal thinking state and returning the current thinking status and content to be displayed. |
| `get_max_thinking_indicator_length` | Method | Calculates the necessary length for clearing the display line when the thinking indicator is active. |
| `print_think` | Method | Prints the thinking message using the configured output mechanism (`func.out`). |

## 3. Implementation Details & Side Effects
- **Core Logic:** The handler maintains state flags (`_is_thinking_active`, `_has_thinking_intro_printed`) and uses regular expressions to detect the start and end of `<think>` tags. When a start tag is found, it transitions to an active state, prints an introductory message, and begins buffering. While active, it increments a counter and calls `_draw_animation_frame()` to update the display based on the configured `mode`. Upon finding an end tag, it resets the state and releases the buffered content.
- **Side Effects:** The code interacts with external state via `func.out` when `show_animation` is true, causing console output. It also mutates the internal state variables (`_is_thinking_active`, `_current_thinking_count`, etc.) during processing. It calls methods on the injected `ThinkingLogManager` to write logs.
- **Error Handling:** The logic relies on successful regex matching. If tags are malformed or unexpected sequences occur, the state transitions follow defined paths (e.g., if an end tag is found but thinking is not active, it is simply stripped from the buffer).

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `re`
- **Internal:** [ai.functions](/ai/functions.md), [ai.extras.thinking_log_manager.ThinkingLogManager](/ai/extras/thinking_log_manager.md)