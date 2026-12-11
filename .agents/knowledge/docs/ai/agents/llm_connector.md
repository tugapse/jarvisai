# LLMConnector (`src/ai/agents/llm_connector.py`)

This file manages the interface for communicating with a Language Model (LLM), handling prompt loading, configuration injection, execution, and response parsing for both structured (XML) and raw text outputs.

## Look here to
- How to inject custom instructions into the system prompt for a specific run.
- Where to find the maximum context window size supported by the connected LLM.
- How to configure the LLMConnector to use a specific response format (e.g., "xml" vs "plain").
- How to execute a direct, non-structured request bypassing XML parsing.
- Where to find the logic for retrying LLM calls when a stream is interrupted.

## Not here
- The definition of the LLM itself: handled by `ai/core/llms/base_llm.py`.
- The specific logic for XML parsing: handled by `ai/agents/xml_response_parser.py`.
- The core mechanism for asking the LLM: handled by `ai/direct.py`.
- The structure of the base LLM object: handled by `ai/core/llms/base_llm.py`.

## How it works
### Structured Request Flow (`send_request`)
1. The function reads the base system prompt content from `system_prompt_path`.
2. If `agent_config` is present, tool descriptions are injected into the content via `load_tools_descriptions`.
3. Agent output rules are injected into the content via `load_system_prompt_agent_output_rules`.
4. The `extra_system_prompt` is appended to the content.
5. Messages are constructed using `BaseModel.create_message` for SYSTEM and USER roles.
6. The system content is passed to `_execute_llm_call`.
7. `_execute_llm_call` acquires the `llm_call_lock`, sets `self.llm.system_prompt`, and calls `_generate`.
8. `_generate` calls `ask` (from `ai/direct.py`) with `stream=True` and writes output to a temporary file.
9. Upon successful execution, the content is read from the file.
10. The response is parsed using `self.parser` or `self._parser_for(response_format)`.
11. The final parsed dictionary is returned.

### Raw Request Flow (`send_raw_request`)
1. Messages are constructed using the provided `system_prompt` and payload context/instruction.
2. `_execute_llm_call` is called to execute the request under the lock.
3. `_generate` is called, which executes `ask` but the result is returned directly as a string, bypassing structured parsing.

## Changing it
### Modifying Tool Injection Logic
1. Update `load_tools_descriptions` to change how `allowed_tools` or `tool_descriptions` are processed.
2. Ensure that any changes to the structure of `agent_config` are reflected in the calling code.

### Changing Response Format Handling
1. Modify `_parser_for` to register a new parser type if a new format string is introduced.
2. Update `send_request` to handle the new format string in the `response_format` argument.

### Altering Retry Behavior
1. Change the `PARTIAL_STREAM_RETRIES` constant.
2. Adjust the condition inside the `while True` loop in `send_request` to modify when a retry occurs based on `LLMAPIError`.

## Contracts & pitfalls
- The `llm_call_lock` must be used around any call to `_execute_llm_call` to prevent interleaved state changes on the shared `llm` object.
- `send_request` assumes that if `response_format` is "xml", the response will be parsable by `ResponseParser`.
- The `_generate` method relies on `ask` writing the complete output to a file named `llm_output_active.md` within the system logs directory.
- `stop_generation` only works if `self._in_call` is true and the underlying LLM object has a `stop_generation_event`.

## Configuration
No configuration.
