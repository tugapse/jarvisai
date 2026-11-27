## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **OneShotAgentRunner** | [agents/chat_ui/oneshot.py](/agents/chat_ui/oneshot.py) |

This component provides the infrastructure for running an AI agent in a "one-shot" mode, simulating the chat UI experience without requiring continuous user interaction. Its primary responsibility is to execute a single agent request to completion, rendering all outputs—including status lines, tool calls, and results—in a format consistent with the interactive chat interface.

It functions as a specialized I/O layer, primarily through the `OneShotIO` class, which handles the display logic, permission prompts, and automated replies when running in non-interactive environments. It serves as the execution wrapper for the core agent logic, integrating the agent orchestrator with a specific, non-interactive presentation layer, differentiating it from standard interactive chat sessions.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `OneShotIO` | Class | A specialized implementation of `ChatIO` that writes directly to stdout and uses blocking `input()` for permission requests. Manages state for one-shot runs, including automatic replies. |
| `_prompt_preview` | Function | Shortens a potentially long prompt string into a preview suitable for display at the start of the run. |
| `run_one_shot` | Function | Executes the agent workflow from a single prompt to completion, utilizing the provided I/O mechanism and returning the final `RunResult`. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `run_one_shot` function initializes the `OneShotIO` instance and builds the `orchestrator` using `build_orchestrator`. It then executes the `orchestrator.run_loop()`. The `OneShotIO` class manages the interaction flow: it increments `_tools_since_reply` upon receiving a `TOOL_RESULT` event, and `request_user_input` handles blocking input or automated replies based on the `interactive` flag.
- **Side Effects:** Writes to `sys.stdout` via `self.out.write()`. It interacts with the terminal state by attempting to move up and clear lines (`_erase_rows`) if running in a TTY. It uses `signal.signal` to manage `SIGINT` during blocking input.
- **Error Handling:** `run_one_shot` uses a `try...finally` block to ensure `io.state.busy` is set to `False` and `orchestrator.close()` is called, even if an error occurs during the run loop. `request_user_input` catches `EOFError`, `KeyboardInterrupt`, and `OSError` during user input.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `re`, `shutil`, `signal`, `sys`, `threading`, `time`, `typing`.
- **Internal:** [ai.agents.agent_io](/ai/agents/agent_io.md), [ai.agents.chat_ui.renderer](/ai/agents/chat_ui/renderer.md), [ai.agents.chat_ui.bridge](/ai/agents/chat_ui/bridge.md), [ai.agents.agent](/ai/agents/agent.md).