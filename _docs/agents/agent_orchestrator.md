## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **AgentOrchestrator** | [agents/agent_orchestrator.py](/agents/agent_orchestrator.py) |

This component serves as the central control plane for multi-agent execution, managing the entire lifecycle of an autonomous workflow. Its primary responsibility is to orchestrate the flow of control between different agents, handle state persistence across turns, and manage the context provided to the Large Language Models (LLMs) to ensure coherence and goal progression.

The `AgentOrchestrator` acts as the high-level controller within the application architecture. It integrates various services such as [ai.agents.memory_manager.AgentMemory](/ai/agents/memory_manager.md), [ai.services.directory_manager.DirectoryManager](/ai/services/directory_manager.md), and [ai.agents.context_enricher.ContextEnricher](/ai/agents/context_enricher.md) to build the context payload for the [ai.agents.llm_connector.LLMConnector](/ai/agents/llm_connector.md). It manages session state via [ai.agents.session_manager.AgentSessionManager](/ai/agents/session_manager.md) and enforces execution limits.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `TurnResult` | Class | Represents the outcome of a single `run_loop` execution, detailing the reason for stopping, the active agent, and the final message. |
| `AgentOrchestrator` | Class | Orchestrates multi-agent execution, routing, and state management. |
| `AgentOrchestrator.emit` | Method | Shortcut to send an event through the I/O channel, handling status updates and general events. |
| `AgentOrchestrator.cancel` | Method | Requests the running loop to stop gracefully at the next safe point. |
| `AgentOrchestrator.close` | Method | Shuts down external resources managed by the orchestrator, such as MCP server processes. |
| `AgentOrchestrator.reset_state` | Method | Clears all in-memory agent state, preparing the orchestrator for a fresh session. |
| `AgentOrchestrator.run_loop` | Method | The main execution loop. It hydrates session state if available, runs the iterative process, and returns a `TurnResult`. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `run_loop` iterates up to `MAX_ITERATIONS`, cycling through agents based on the LLM response. It first validates the current agent's state, then uses `ContextSentinel` to enforce context limits by summarizing history. It constructs a payload incorporating memory, tool results, and context enrichment. The response is processed by `_process_agent_response` to determine the next agent, which might be the user, another agent, or itself. State is committed via `AgentSessionManager` after each successful turn.
- **Side Effects:** Interacts heavily with the filesystem via [ai.services.directory_manager.DirectoryManager](/ai/services/directory_manager.md) for configuration and knowledge updates. It communicates with external systems via [ai.tools.mcp_bridge.MCPBridge](/ai/tools/mcp_bridge.md) for MCP server management. It reads/writes to the session state managed by [ai.agents.session_manager.AgentSessionManager](/ai/agents/session_manager.md). It interacts with the I/O channel via [ai.agents.agent_io.AgentIO](/ai/agents/agent_io.md) for user input/output.
- **Error Handling:** Implements format error handling via `_handle_format_error`, halting the loop after three consecutive parsing failures. It handles API failures from the LLM connector by returning an `api_error` reason. Session integrity is checked during state loading to prevent execution on stale or invalid agent states.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- `ProgramConfig` — Used to retrieve global settings like `HIL_TOOLS`, `AGENT_TOOL_CATEGORIES`, and `MAX_ITERATIONS`.

**Module Dependencies:**
- **Standard/External:** `os`, `re`, `copy`, `json`, `threading`, `dataclasses`, `typing`.
- **Internal:** [ai.agents.llm_connector.LLMConnector](/ai/agents/llm_connector.md), [ai.functions.func](/ai/functions.md), [ai.config.ProgramConfig](/ai/config.md), [ai.color.Color](/ai/color.md), [ai.agents.agent_io.AgentIO](/ai/agents/agent_io.md), [ai.agents.memory_manager.AgentMemory](/ai/agents/memory_manager.md), [ai.agents.context_sentinel.ContextSentinel](/ai/agents/context_sentinel.md), [ai.agents.context_enricher.ContextEnricher](/ai/agents/context_enricher.md), [ai.agents.payload_limits.cap_tool_result](/ai/agents/payload_limits.md), [ai.agents.tool_catalog.ToolCatalog](/ai/agents/tool_catalog.md), [ai.agents.session_manager.AgentSessionManager](/ai/agents/session_manager.md), [ai.core.events.Events](/ai/core/events.md), [ai.services.directory_manager.DirectoryManager](/ai/services/directory_manager.md), [ai.services.module_registry.ModuleRegistry](/ai/services/module_registry.md), [ai.modules.knowledge.sources.agent_allowed_sources](/ai/modules/knowledge/sources.md), [ai.services.process_manager.ProcessManager](/ai/services/process_manager.md), [ai.tools.mcp_bridge.MCPBridge](/ai/tools/mcp_bridge.md), [ai.tools.mcp_admin_tools.MCPAdminTools](/ai/tools/mcp_admin_tools.md), [ai.tools.tool_registry.ToolRegistry](/ai/tools/tool_registry.md), [ai.tools.category.ToolCategory](/ai/tools/category.md).