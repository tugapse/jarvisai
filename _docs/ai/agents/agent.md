## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| Agent | /ai/agents/agent.py |

This component serves as the primary facade for the agentic system, encapsulating the entire lifecycle of an AI agent. Its main responsibility is to initialize all necessary sub-components—such as the `ToolRegistry`, `LLMConnector`, and `AgentOrchestrator`—based on a provided pipeline configuration, and then manage the execution loop.

It functions as the high-level controller within the application architecture. It relies on configuration loaded via `load_pipeline_config` to define its behavior, and delegates the actual execution logic to the [AgentOrchestrator](/ai/agents/agent_orchestrator.md), utilizing services like [DirectoryManager](/ai/services/directory_manager.md) for resource discovery.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `load_pipeline_config()` | Function | Loads the pipeline configuration JSON file from user or system directories, verifying prompt file existence. Returns a dict or empty dict on failure. |
| `build_orchestrator()` | Function | Constructs and wires a complete `AgentOrchestrator`, loading pipeline settings, initializing the LLM connector, and registering both built-in and user-defined tools. |
| `Agent` | Class | High-level facade managing the agentic loop. |
| `Agent.__init__()` | Method | Initializes the agent by loading the pipeline configuration and instantiating the core components (`ToolRegistry`, `LLMConnector`, `AgentOrchestrator`). |
| `Agent.run()` | Method | Starts the agent's execution loop, accepting a user prompt and optionally resuming a session via a session ID. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `Agent` class orchestrates the setup by first loading the configuration. The `AgentOrchestrator` then uses this configuration to build the execution environment, which involves registering tools from both internal modules and external user directories. The `run` method manages session state using `uuid.uuid4()` if no session ID is provided before calling the orchestrator's loop.
- **Side Effects:** The code interacts with the filesystem (reading JSON configuration and verifying prompt file existence) and uses `func.log` for logging.
- **Error Handling:** `load_pipeline_config` catches generic `Exception` during JSON parsing and uses `func.error` upon failure to find configuration or missing prompt files. `build_orchestrator` explicitly raises `ValueError` if pipeline loading fails or if the LLM is uninitialized.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `os`, `sys`, `json`, `uuid`, `typing`
- **Internal:** [ai.functions](/ai/functions.md), [ai.config](/ai/config.md), [ai.services.directory_manager](/ai/services/directory_manager.md), [ai.tools.tool_registry](/ai/tools/tool_registry.md), [ai.agents.llm_connector](/ai/agents/llm_connector.md), [ai.agents.agent_orchestrator](/ai/agents/agent_orchestrator.md), [ai.core.events](/ai/core/events.md), [ai.tools.tool_loader](/ai/tools/tool_loader.md)
