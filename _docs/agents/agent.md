## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **Agent** | [agents/agent.py](/agents/agent.py) |

This component serves as the primary facade for initiating and managing an agentic workflow. Its core responsibility is to encapsulate the entire lifecycle of an AI agent, from loading the necessary configuration to executing the final turn based on user input. It abstracts the complexity of the underlying components, providing a simple entry point for running an agent.

Architecturally, the `Agent` class acts as a high-level controller. It orchestrates the initialization of the `ToolRegistry`, `LLMConnector`, and `AgentOrchestrator` using data derived from the pipeline configuration loaded via `load_pipeline_config`. It integrates event handling to allow the agent to monitor and react to lifecycle events occurring within the [AgentOrchestrator](/ai/agents/agent_orchestrator.md).

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `load_pipeline_config` | Function | Loads the pipeline configuration JSON file, searching multiple predefined paths and verifying prompt file existence. Returns a dictionary or an empty dictionary on failure. |
| `build_orchestrator` | Function | Constructs and wires up a complete [AgentOrchestrator](/ai/agents/agent_orchestrator.md) instance, including tools and LLM connectivity, based on a pipeline file. |
| `Agent` | Class | The main agent facade. Initializes core components based on a pipeline configuration and provides the `run` method to start the agent loop. |
| `Agent.run` | Method | Starts the agent's execution loop. Manages session ID generation and delegates execution to the orchestrator. |

## 3. Implementation Details & Side Effects
- **Core Logic:** `load_pipeline_config` implements a multi-path search strategy for configuration files, falling back to specific directory lookups. It then iterates through agent definitions to resolve relative prompt file paths using `DirectoryManager.resolve_prompt_file`. `Agent.__init__` initializes the core components by calling `load_pipeline_config` and setting up event listeners between the `AgentOrchestrator` and the `Agent` instance.
- **Side Effects:** Reads from the filesystem (to load JSON configuration and prompt files). Interacts with external services via `LLMConnector` (implied by `prog.llm`).
- **Error Handling:** `load_pipeline_config` catches general exceptions during JSON parsing and uses `func.error` upon file not found or prompt file missing. `build_orchestrator` raises a `ValueError` if configuration loading fails or if the LLM is uninitialized.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `os`, `sys`, `json`, `uuid`, `typing`.
- **Internal:** [ai.functions](/ai/functions.md), [ai.config.ProgramSetting](/ai/config.md), [ai.services.directory_manager.DirectoryManager](/ai/services/directory_manager.md), [ai.tools.tool_registry.ToolRegistry](/ai/tools/tool_registry.md), [ai.agents.llm_connector.LLMConnector](/ai/agents/llm_connector.md), [ai.agents.agent_orchestrator.AgentOrchestrator](/ai/agents/agent_orchestrator.md), [ai.core.events.Events](/ai/core/events.md), [ai.tools.tool_loader.load_and_register_user_tools](/ai/tools/tool_loader.md).