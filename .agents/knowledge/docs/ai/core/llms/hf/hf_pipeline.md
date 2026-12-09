# HFPipelineMixin (`src/ai/core/llms/hf/hf_pipeline.py`)

This mixin class provides utility methods for preparing chat history and inputs specifically for Hugging Face (HF) based LLM pipelines, handling role alternation and input tensor creation.

## Look here to
- How to ensure chat history roles alternate correctly before passing to the LLM?
- Where is the logic to inject a `system_prompt` if it's missing from the message history?
- How does the input preparation change if `tokenizer.apply_chat_template` is unavailable?
- What is the specific format used when manually constructing the input string for the tokenizer?

## Not here
- The definition of the base LLM structure: see [ai/core/llms/base_llm.md](/ai/core/llms/base_llm.md).
- Logging utilities: handled by [ai/functions.md](/ai/functions.md).
- General AI module structure: see [ai/__init__.md](/ai/__init__.md).

## How it works
### Ensuring alternating roles
1. The `_ensure_alternating_roles` method first separates messages into `system_messages` and `other_messages`.
2. System messages are prepended to `cleaned_messages`.
3. It iterates through `other_messages`, accumulating content if the role matches the `current_message` role; otherwise, it appends the `current_message` and starts a new one.
4. The final `current_message` is appended.
5. A warning is logged via `func.log` if the length changes, indicating history was cleaned.

### Preparing input tensors
1. The `_prepare_input` method checks if `self.system_prompt` exists and if no system message is present in `messages`; if so, it inserts the system message at index 0 using `BaseModel.create_message`.
2. It checks for `hasattr(self.tokenizer, "apply_chat_template")`.
3. If available, it calls `self.tokenizer.apply_chat_template` to get `input_string`, then tokenizes it using `self.tokenizer(input_string, return_tensors="pt")`, logging the usage via `func.debug`.
4. If not available, it manually constructs `prepared_messages`, iterates through them to build `input_text` using specific prefixes ("System: ", "User: ", "Jarvis Ai: "), and appends "Jarvis Ai:" if the last message was a user message.
5. Finally, it tokenizes the `input_text` using `self.tokenizer(input_text, return_tensors="pt")`, logging the usage via `func.debug`.

## Changing it
### Modifying role alternation logic
1. Alter the logic inside `_ensure_alternating_roles` to change how consecutive messages are merged (e.g., change concatenation from `\n` to a different separator).
2. If the change affects how system messages are handled, review the initial separation logic.
3. Ensure the warning logged via `func.log` is appropriate for the new behavior.

### Changing manual input formatting
1. Modify the string construction loop within `_prepare_input` (the `else` block).
2. Change the prefixes used for roles (e.g., change "Jarvis Ai:" to something else).
3. Adjust the final conditional check (`if messages and messages[-1]["role"] == "user":`) if the desired final prompt structure changes.

## Contracts & pitfalls
- The `_ensure_alternating_roles` method assumes message dictionaries contain at least "role" and "content".
- The manual formatting in `_prepare_input` relies on specific prefixes ("System: ", "User: ", "Jarvis Ai: ") which must be consistent with downstream expectations.
- If `self.tokenizer` lacks `apply_chat_template`, the fallback manual formatting is used, which has a specific structure (e.g., the final "Jarvis Ai:" prompt).
- The system prompt injection relies on `BaseModel.create_message` being available and functioning correctly.

## Configuration
No configuration.
