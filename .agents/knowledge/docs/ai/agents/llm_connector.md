# LLMConnector (`ai/agents/llm_connector.py`)

`LLMConnector` bridges high-level agent requests with LLM execution. It formats system prompts with tool descriptions, target options, and response rules, executes stream calls to output logs, handles transient stream failures, and delegates parsing to structured response parsers.

## Look here to
- change how available agent targets or tools are formatted and injected into system prompts
- modify output rule injection for prompt templates (`{{AGENT_OUTPUT_RULES}}` and `{{TOOLS}}`)
- adjust stream-drop retry behavior for mid-response LLM interruptions
- change how active LLM streams write to and read back from disk log files

## Not here
- Parsing XML output tags into structured dictionaries: done by [ResponseParser](/ai/agents/xml_response_parser.md).
- Format definitions and parser instantiation: managed in [response_format](/ai/agents/response_format.md).
- Low-level LLM API invocation: handled by [ask](/ai/direct.md).
- LLM base capabilities and message formatting: defined in [BaseModel](/ai/core/llms/base_llm.md).

## How it works

### Executing structured agent requests
1. `send_request` reads the prompt template file at `system_prompt_path`.
2. If `agent_config` is provided, `load_tools_descriptions` and `describe_targets` build target definitions (`SELF`, `USER`, `STOP`, or specific agents) and replace `{{TOOLS}}`.
3. `load_system_prompt_agent_output_rules` looks up the format rules file in the `inject` directory via [DirectoryManager](/ai/services/directory_manager.md) and replaces `{{AGENT_OUTPUT_RULES}}`.
4. System and user messages are built using `BaseModel.create_message`.
5. `_execute_llm_call` runs the LLM call; if a stream drops mid-response, it catches [LLMAPIError](/ai/core/llms/api_retry.md) and retries up to `PARTIAL_STREAM_RETRIES` times.
6. The raw response is retrieved from disk and parsed using `self.parser` or a parser fetched via `_parser_for`.

### Executing raw text requests
1. `send_raw_request` formats payload instructions and context into system and user messages.
2. `_execute_llm_call` streams the response directly without injecting agent output schema rules or running parsing logic.
3. Returns stripped text output or an empty string on error.

## Changing it

### Modifying target routing description format
1. Edit `describe_targets` in `LLMConnector` to adjust text generated for agent target options (`SELF`, `USER`, `STOP`, or downstream agent names).
2. Ensure system prompt files retain the `{{TOOLS}}` injection tag where constraints belong.

### Adjusting partial stream retry limits
1. Update `PARTIAL_STREAM_RETRIES` at the top of the file to change the maximum whole-call retries permitted when a stream drops mid-output.

## Contracts & pitfalls
- `_execute_llm_call` temporarily sets `self.llm.intercept_tools = False` to prevent chat tool interception from breaking output parsing, restoring the flag in a `finally` block.
- Streaming relies on file I/O: `ask` streams response output to `{system_logs_dir}/output/llm_output_active.md`, which `_execute_llm_call` reads back.
- Non-retryable [LLMAPIError](/ai/core/llms/api_retry.md) exceptions in `send_request` return a dictionary with `{"status": "FAILED", "api_error": True}` rather than raising exceptions directly to callers.
- If an output rule file is missing in `load_system_prompt_agent_output_rules`, `{{AGENT_OUTPUT_RULES}}` is silently replaced with an empty string.

## Configuration
No configuration.
