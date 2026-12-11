# Agent (`ai/agents/agent.py`)

This file provides the `Agent` facade, which encapsulates the entire agentic workflow by loading pipeline configurations, initializing core components like the `ToolRegistry` and `LLMConnector`, and running the execution loop via `AgentOrchestrator`.

## Look here to
- How do I start a new agent session with a specific prompt?
- Where is the logic to load and validate the pipeline configuration from a JSON file?
- How do I initialize the `Agent` if I need to use a pre-existing session ID?
- What is the difference between running an agent with an isolated tool registry versus a shared one?

## Not here
- The specific logic for running the agent's turn is in the orchestrator ([ai/agents/agent_orchestrator.md](/ai/agents/agent_orchestrator.md)).
- The details of the LLM connection are managed by the connector ([ai/agents/llm_connector.md](/ai/agents/llm_connector.md)).
- The structure of the pipeline configuration itself is defined by the loaded JSON, which is validated against prompt file existence.

## How it works
### Initializing the Agent
1. `Agent.__init__` is called with `prog` and `pipeline_file`.
2. `load_pipeline_config(prog, pipeline_file)` is called to read and validate the pipeline JSON, which populates `self.pipeline_config`.
3. `self.registry = ToolRegistry()` creates the singleton tool registry.
4. `LLMConnector(self.prog.llm)` initializes the LLM interface.
5. `AgentOrchestrator` is instantiated using the connector, registry, config, and module registry.

### Running the Agent Loop
1. `Agent.run` is called with `user_prompt` and optional `session_id`.
2. If `session_id` is empty, a new UUID is generated and logged via `func.log`.
3. `self.orchestrator.run_loop(user_prompt, session_id)` is called to begin the execution flow managed by the orchestrator.

## Changing it
### Modifying Pipeline Loading Behavior
1. Modify `load_pipeline_config` in `ai/agents/agent.py`.
2. Adjust the logic within `load_pipeline_config` to change the search order for `pipeline_file` (e.g., prioritizing system directory over user directory).
3. If prompt file validation needs to change, update the logic inside the loop over `config.get("agents", {})` in `ai/agents/agent.py`.

### Changing Agent Initialization Defaults
1. Modify the signature of `Agent.__init__` in `ai/agents/agent.py` to accept new default values for `pipeline_file`.
2. Update the instantiation logic in `Agent.__init__` to use these new defaults.

## Contracts & pitfalls
- The `Agent` relies on `prog.llm` being initialized before `Agent.__init__` is called, otherwise `LLMConnector` initialization will fail or behave unexpectedly.
- `load_pipeline_config` strictly requires that any `prompt_file` referenced in the pipeline configuration must exist in either the user or system prompt directories, or the load fails and returns `{}`.
- The `ToolRegistry` instantiated in `Agent.__init__` is a singleton instance for the agent's lifetime.
- The `run` method relies on `func.log` for session start notifications; changing this logging mechanism requires updating `ai/functions.py` or the logging setup.

## Configuration
No configuration.
