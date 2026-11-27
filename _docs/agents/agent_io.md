## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **AgentIO** | [ai/agents/agent_io.py](/ai/agents/agent_io.py) |

This component provides a standardized I/O abstraction layer for the agent orchestrator, decoupling the core logic from specific user interfaces. Its primary responsibility is to define how the orchestrator communicates events to the outside world and how it solicits necessary input or permissions from the user or environment.

It serves as a critical interface layer within the application architecture. The orchestrator emits structured `AgentEvent` objects, and the concrete implementation of `AgentIO` (like [ConsoleIO](/ai/agents/agent_io.py)) handles the translation of these abstract events into concrete terminal output or interactive prompts, fitting between the core agent logic and the presentation layer.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `AgentEventType` | Enum | Defines the distinct kinds of events that can be emitted by the orchestrator (e.g., `HEADER`, `STATUS`, `TOOL_CALL`). |
| `AgentEvent` | Dataclass | A container structure representing a single event emitted by the orchestrator, holding type, agent context, text, and arbitrary data. |
| `AgentIO` | Class | The base interface defining methods for emitting events (`emit`), requesting tool permissions (`request_permission`), and asking for user input (`request_user_input`). |
| `ConsoleIO` | Class | A concrete implementation of `AgentIO` designed to reproduce classic one-shot terminal behavior, utilizing [TerminalUI](/ai/agents/terminal_ui.py). |

## 3. Implementation Details & Side Effects
- **Core Logic:** `AgentIO` defines the contract for I/O operations. `ConsoleIO` implements this contract by mapping `AgentEventType` values to specific rendering functions within [TerminalUI](/ai/agents/terminal_ui.py). For permission requests, `ConsoleIO` explicitly uses the `input()` function to block execution and gather user input.
- **Side Effects:** Interacts with the standard input/output streams via `input()` and `func.out()` (which implies console output). `ConsoleIO.request_permission` specifically calls `input()` to block execution until a user provides a response.
- **Error Handling:** `ConsoleIO.emit` handles `AgentEventType.ERROR` by calling `func.error(event.text)`, which is an external function call for error logging.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `dataclasses`, `enum`, `typing` (standard library).
- **Internal:** [ai.functions](/ai/functions.py), [ai.color](/ai/color.py), [ai.agents.terminal_ui](/ai/agents/terminal_ui.py), [ai.agents.tool_preview](/ai/agents/tool_preview.py).