# Agent (`ai/agents/agent.py`)

This file provides the high-level `Agent` facade, responsible for initializing all necessary components—like the Tool Registry, LLM Connector, and Agent Orchestrator—and running the primary agentic workflow based on a pipeline configuration.

## Look here to
- How do I initialize the agent with a specific pipeline configuration file?
- Where is the main entry point to start an agentic workflow with a user prompt?
- How can I ensure the agent starts a new session or resume an existing one?
- What is the process for building the `AgentOrchestrator` from a pipeline file?
- Where is the logic for validating that required prompt files exist during configuration loading?

## Not here
- The specific logic for running the agent's execution loop is handled by the `AgentOrchestrator` ([ai/agents/agent_orchestrator.md](/ai/agents/agent_orchestrator.md)).
- The details of the LLM connection are managed by `LLMConnector` ([ai/agents/llm_connector.md](/ai/agents/llm_connector.md)).
- The structure of the pipeline configuration itself is loaded via `load_pipeline_config` which relies on `DirectoryManager` ([ai/services/directory_manager.md](/ai/services/directory_manager.md)).

## How it works
### Building the Orchestrator
1. Call `load_pipeline_config(prog, pipeline_file)` to locate and parse the configuration, which validates prompt file existence.
2. If configuration loads successfully, initialize `LLMConnector` using `prog.llm`.
3. Initialize `ToolRegistry` and populate it with built-in tools from `prog.modules.tool_categories()`.
4. Use `load_and_register_user_tools` to dynamically load tools from the user tools directory into the `ToolRegistry`.
5. Instantiate `AgentOrchestrator` with the connector, registry, config, and modules.

### Running the Agent Loop
1. Call `Agent.__init__` with `prog` and `pipeline_file` to load configuration and initialize components.
2. Call `Agent.run(user_prompt, session_id)` to start execution.
3. If `session_id` is missing, generate a new UUID and log the start of the new session.
4. Delegate the core execution to `self.orchestrator.run_loop(user_prompt, session_id)`.

## Changing it
### Modifying Agent Initialization
1. Change the default pipeline file used in `Agent.__init__` or `Agent.run` if a different default is required.
2. If the initialization logic needs to change how components are wired, modify `Agent.__init__` to adjust the instantiation order or arguments passed to `AgentOrchestrator`.

### Altering Session Management
1. Modify `Agent.run` to change the logic for generating or accepting the `session_id` (e.g., using a different ID generation mechanism instead of `uuid.uuid4()`).

## Contracts & pitfalls
- The `Agent` relies on `prog.llm` being initialized before `Agent.__init__` is called, otherwise `LLMConnector` initialization will fail or be incomplete.
- `load_pipeline_config` strictly requires that any `prompt_file` referenced in the pipeline configuration must exist in either the user or system prompt directories, or it will cause an error return `{}`.
- The `Agent` assumes that `prog.modules` contains a `tool_categories` method if it intends to load built-in tools.

## Configuration
No configuration.
