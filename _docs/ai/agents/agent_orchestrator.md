## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| AgentOrchestrator | [ai/agents/agent_orchestrator.py](/ai/agents/agent_orchestrator.py) |

This component serves as the central control plane for executing complex, multi-agent workflows. Its primary responsibility is managing the state transitions, context flow, and execution lifecycle of agents as they interact with each other, external tools, and the user. It orchestrates the entire loop, from initial prompt ingestion to final result delivery.

The `AgentOrchestrator` acts as the primary controller within the application architecture. It initializes and manages critical subsystems such as `AgentMemory` for short-term state, `ContextSentinel` for context management, `AgentSessionManager` for persistence, and integrates all available tools via `ToolRegistry`. It dictates when agents interact with the user via `AgentIO` or when they delegate tasks to other specialized agents, such as those managed by `DirectoryManager` or `ProcessManager`.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `TurnResult` | Class | Holds the outcome of a single `run_loop` execution, detailing the reason for stopping, the active agent, the final message, and the number of iterations performed. |
| `AgentOrchestrator` | Class | The main orchestrator class. Provides methods to run the pipeline (`run_loop`), manage state (`reset_state`, `close`), and handle lifecycle events (`emit`). |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `run_loop` method drives the core logic, iterating through turns. In each turn, it retrieves the current agent's state from `AgentMemory`, constructs a context-aware payload using `ContextSentinel` and `ContextEnricher`, sends it to the `LLMConnector`, and then processes the response to determine the next agent, tool execution, or user interaction. State is persisted via `AgentSessionManager` after every successful turn.
- **Side Effects:** The component interacts heavily with external systems: it calls `AgentIO` to request user input, interacts with `ProcessManager` to update activity status, and manages external resources like MCP servers via `MCPBridge` (which may involve network/process interaction). It reads and writes state to memory/session managers.
- **Error Handling:** It handles API errors from the LLM connector by attempting to re-run the turn. It manages format errors by incrementing `format_error_count` and injecting system-level reminders, halting the loop after three consecutive failures. It also handles iteration budget exhaustion (`max_iterations`).

## 4. Dependencies & Configuration
**Environment & Configuration:**
- `HIL_TOOLS` — A list of tools requiring Human-In-the-Loop approval, configurable via `ProgramConfig`.

**Module Dependencies:**
- **Standard/External:** `os`, `re`, `copy`, `json`, `threading`, `dataclasses`, `typing`.
- **Internal:** [ai/agents/llm_connector.py](/ai/agents/llm_connector.py), [ai/functions.py](/ai/functions.py), [ai/config.py](/ai/config.py), [ai/color.py](/ai/color.py), [ai/agents/agent_io.py](/ai/agents/agent_io.py), [ai/agents/memory_manager.py](/ai/agents/memory_manager.py), [ai/agents/context_sentinel.py](/ai/agents/context_sentinel.py), [ai/agents/context_enricher.py](/ai/agents/context_enricher.py), [ai/agents/payload_limits.py](/ai/agents/payload_limits.py), [ai/agents/tool_catalog.py](/ai/agents/tool_catalog.py), [ai/agents/session_manager.py](/ai/agents/session_manager.py), [ai/core/events.py](/ai/core/events.py), [ai/services/directory_manager.py](/ai/services/directory_manager.py), [ai/services/module_registry.py](/ai/services/module_registry.py), [ai/modules/knowledge/sources.py](/ai/modules/knowledge/sources.md), [ai/services/process_manager.py](/ai/services/process_manager.md), [ai/tools/mcp_bridge.py](/ai/tools/mcp_bridge.md), [ai/tools/mcp_admin_tools.py](/ai/tools/mcp_admin_tools.md), [ai/tools/tool_registry.py](/ai/tools/tool_registry.md), [ai/agents/approval_scope.py](/ai/agents/approval_scope.md).
