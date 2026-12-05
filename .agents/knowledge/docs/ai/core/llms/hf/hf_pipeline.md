# HFPipelineMixin (`src/ai/core/llms/hf/hf_pipeline.py`)

This mixin class provides utility methods for preparing chat history and inputs specifically for Hugging Face (HF) based LLM pipelines, handling role alternation and input tensor preparation.

## Look here to
- How to ensure chat history roles alternate correctly before processing?
- What is the process for converting a list of message dictionaries into model input tensors?
- How is the `system_prompt` injected if it is not already present in the message history?
- Where is the logic to switch between `tokenizer.apply_chat_template` and manual string formatting?

## Not here
- The definition of the base LLM interface: see [ai/core/llms/base_llm.md](/ai/core/llms/base_llm.md).
- The logging function used for warnings: see [ai/functions.md](/ai/functions.md).
- The overall structure of the AI framework: see [ai/__init__.md](/ai/__init__.md).

## How it works
### Cleaning Chat History Roles
1. The `_ensure_alternating_roles` method first separates messages into `system_messages` and `other_messages`.
2. System messages are appended first to `cleaned_messages`.
3. The first message from `other_messages` initializes `current_message`.
4. The code iterates through the rest of `other_messages`, appending content to `current_message` if the role matches, or appending `current_message` and starting a new one if the role changes.
5. The final `current_message` is appended.
6. A warning is logged via `func.log` if the length of `cleaned_messages` is less than the original message count.

### Preparing Model Input
1. The `_prepare_input` method checks if `self.system_prompt` exists and if no system message is present; if so, it inserts the system prompt at the start of `messages` using `BaseModel.create_message`.
2. It checks if `self.tokenizer` has `apply_chat_template`; if true, it uses this method to generate `input_string`, tokenizes it using `self.tokenizer(input_string, return_tensors="pt")`, and logs the usage.
3. If `apply_chat_template` is unavailable, it manually constructs `prepared_messages`, iterates over them to build `input_text` (using specific prefixes like "System:", "User:", "Jarvis Ai:"), and appends "Jarvis Ai:" if the last message was a user message.
4. Finally, it tokenizes `input_text` using `self.tokenizer(input_text, return_tensors="pt")` and logs the usage.

## Changing it
### Modifying Role Alternation Logic
1. Modify the logic within `_ensure_alternating_roles` to change how consecutive messages are merged (e.g., change concatenation from `\n` to a different separator).
2. If the merging logic changes, verify the warning condition in `_ensure_alternating_roles` still accurately reflects the change in message count.

### Altering Manual Input Formatting
1. Modify the `input_text` construction loop within `_prepare_input` (the `else` block) to change the prefixes used for roles (e.g., change "Jarvis Ai:" to something else).
2. If changing prefixes, ensure the final conditional check (`if messages and messages[-1]["role"] == "user":`) correctly appends the required final prompt marker.

## Contracts & pitfalls
- `_ensure_alternating_roles` assumes message dictionaries contain at least 'role' and 'content'.
- The manual formatting in `_prepare_input` relies on specific prefixes ("System:", "User:", "Jarvis Ai:") being consistent with expectations downstream.
- The system prompt injection logic in `_prepare_input` assumes `BaseModel.create_message` is available and correctly constructs the message object.
- The warning logged by `_ensure_alternating_roles` suggests upstream history management might need review if frequent cleaning occurs.

## Configuration
No configuration.
