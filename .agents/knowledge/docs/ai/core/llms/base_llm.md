# BaseLLM (`src/ai/core/llms/base_llm.py`)

This file defines the abstract base class for all LLM implementations, managing core state, context preparation, tool interception logic, and hardware resource handling for inference.

## Look here to
- How to configure the context window size for a new model implementation.
- Where to hook into the LLM lifecycle events (e.g., before generation starts).
- How to intercept and parse agent tool calls during streaming responses.
- What parameters must be passed to `ModelParams` when initializing an LLM instance.
- How to ensure GPU resources are properly released after inference.

## Not here
- The specific implementation details of a model (e.g., GPT-4, Llama) are in subclasses.
- The definition of specific inference backends is in [ai/entities/model_enums.md](/ai/entities/model_enums.md).
- The actual execution of the generation loop is handled by subclasses implementing `chat` or `generate_structured`.

## How it works
### Initializing Model State
1. An instance of `BaseModel` is created, setting `model_name`, `system_prompt`, and initializing `TokenCountInfo`.
2. `self.HIL_TOOLS` is retrieved from the global configuration via `ProgramConfig.get_current().get(ProgramSetting.HIL_TOOLS)`.
3. If hardware checks are performed via `init_pytorch_cuda()`, `self.inference_device` is set to `InferenceBackend.GPU_CUDA` if PyTorch CUDA is available.

### Preparing Input for Inference
1. `_prepare_input` is called with a list of `messages`.
2. If `self.system_prompt` exists and no system message is present, it is prepended to the messages list.
3. If the tokenizer supports `apply_chat_template`, the messages are formatted using this method; otherwise, they are concatenated into a raw string format.
4. The resulting string or tokenized data is returned as a PyTorch tensor.

### Handling Streaming Interception
1. When streaming, `handle_sentinel` monitors incoming chunks.
2. If `intercept_tools` is True and the interceptor is not active, it waits for a trigger prefix (`"____"` or `"<|"`) to start interception.
3. Once active, `handle_sentinel` passes the accumulated buffer to `ToolRegistry.parse_manual_tags` to extract an `action`.
4. If an action is found, the stream is interrupted, and the action is returned.

## Changing it
### Modifying Token Tracking Logic
1. Update `TokenCountInfo.__init__` to change initial counter values.
2. Adjust the calculation logic within `TokenCountInfo.get_log_string` if the usage percentage formula needs modification.

### Changing Default Generation Parameters
1. Modify the default values within `ModelParams.__init__` for parameters like `temperature` or `top_p`.
2. Ensure any consuming code correctly passes these parameters when calling `chat` or `generate_structured`.

### Altering System Prompt Preprocessing
1. Change the logic in `BaseModel.check_system_prompt` to alter how `self.system_prompt` is combined with `self.get_system_info()`.
2. If changing the override behavior, modify the conditional logic related to `self.override_system_by_user_template`.

## Contracts & pitfalls
- The `chat` and `generate_structured` methods must be implemented by subclasses, otherwise, `NotImplementedError` is raised.
- The `handle_sentinel` logic relies on the presence of `TRIGGER_PREFIXES` (`"____"`, `"<|"`) in the streamed content for tool interception to activate.
- `_prepare_input` requires `self.tokenizer` to be defined before it can execute without raising a `ValueError`.
- `clean_cache` relies on the presence of `torch` and `torch.cuda` for GPU cache clearing; this is guarded but should be noted if GPU usage is expected.

## Configuration
No configuration.
