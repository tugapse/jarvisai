## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| AgentIO | /ai/agents/agent_io.py |

This component provides a standardized I/O abstraction layer for the agent orchestrator, decoupling the core logic from specific user interfaces. Its primary responsibility is to manage how the orchestrator communicates state changes (events) to the outside world and how it gathers necessary input (permissions or user answers) from the environment.

This file defines the base `AgentIO` interface, which is implemented by concrete classes like `ConsoleIO`. The orchestrator interacts with this interface to emit events, such as `AgentEventType.LLM_REQUEST` or `AgentEventType.QUESTION`, ensuring that the application structure remains modular and adaptable to different frontends, such as the interactive chat UI found in [ai/agents/chat_ui/bridge.md].

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `AgentEventType` | Enum | Defines the distinct kinds of events that the orchestrator can emit (e.g., `HEADER`, `STATUS`, `TOOL_CALL`). |
| `AgentEvent` | Class | A dataclass representing a single, structured event emitted by the orchestrator, containing type, agent context, text, and arbitrary data. |
| `AgentIO` | Class | The base interface defining methods for emitting events (`emit`), requesting tool permissions (`request_permission`), and soliciting user input (`request_user_input`). |
| `ConsoleIO` | Class | A concrete implementation of `AgentIO` designed for classic, blocking terminal execution, utilizing `TerminalUI` for output. |

## 3. Implementation Details & Side Effects
- **Core Logic:** `AgentIO` defines the contract for I/O operations. `ConsoleIO` implements this by routing `AgentEvent` types to specific methods within `TerminalUI` for rendering. `request_permission` in `ConsoleIO` specifically formats and prints tool authorization requests to the console and blocks execution waiting for user input.
- **Side Effects:** `ConsoleIO` explicitly interacts with the standard input/output streams (`input()` and `func.out()`) for user interaction and logging. It also calls methods on `TerminalUI` which implies filesystem/terminal interaction.
- **Error Handling:** `ConsoleIO.emit` handles `AgentEventType.ERROR` by calling `func.error(event.text)`, which is expected to handle logging or error reporting.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `dataclasses`, `enum`, `typing`
- **Internal:** [ai/functions.md] (as `func`), [ai/color.md] (as `Color`), [ai/agents/terminal_ui.md] (as `TerminalUI`), [ai/agents/tool_preview.md] (as `describe_tool_request`)
