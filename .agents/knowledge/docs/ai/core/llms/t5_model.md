# T5Model (`src/ai/core/llms/t5_model.py`)

This file implements the T5Model class, responsible for integrating and running Seq2Seq Hugging Face models for tasks like summarization or translation.

## Look here to
- How to load a T5 model with 4-bit or 8-bit quantization using `quantization_bits`.
- What to do if `GatedRepoError` occurs during model initialization for `T5Model`.
- How to pass generation parameters like `temperature` or `top_p` when calling `chat`.
- Where to find the logic for preparing conversation history into a single input string in `_prepare_input`.

## Not here
- The definition of the base class methods: `BaseModel` ([ai/core/llms/base_llm.md]).
- The mechanism for triggering events: `Events` ([ai/core/events.md]).
- The utility for loading pre-trained assets: `load_pretrained` ([ai/core/hf_cache.md]).

## How it works
### Model Initialization Flow
1. `T5Model.__init__` is called, setting up `self.model_name` and `self.quantization_bits`.
2. `_load_llm_params` is called to load the tokenizer and model.
3. `init_pytorch_cuda` is called to check for GPU availability.
4. Quantization configuration is checked: if `self.quantization_bits` is 4 or 8, `BitsAndBytesConfig` is created, potentially falling back if `bitsandbytes` is missing.
5. `load_pretrained` is used to load `AutoTokenizer` and then `AutoModelForSeq2SeqLM` using the determined `load_kwargs` (which includes quantization settings or `torch_dtype`/`device_map`).
6. Exceptions (`GatedRepoError`, `RepositoryNotFoundError`, `requests.exceptions.HTTPError`) are caught during loading, raising specific `RuntimeError`s or logging detailed failure messages.

### Chat Generation Flow
1. `T5Model.chat` is called with `messages` and optional `options`.
2. `_prepare_input` formats the `messages` list into a single string based on roles ("System", "User", "Jarvis Ai").
3. CUDA cache is cleared and garbage collected if GPU is available.
4. The input text is tokenized into `inputs` (PyTorch tensors).
5. Inputs are moved to the correct device (`self.model.device` or 'cuda').
6. `_generate_response` is called, which uses `self.model.generate` with parameters from `self.generation_defaults` merged with `options`.
7. The resulting tensor is decoded into `response_text`.
8. The response is yielded, and if the instance is an `Events` object, `STREAMING_FINISHED_EVENT` is triggered.

## Changing it
### Modifying Input Formatting for T5
1. Update the `labels` dictionary within `_prepare_input` to change how roles map to prefixes (e.g., changing "Jarvis Ai" to "AI").
2. Ensure any changes to the expected structure of `messages` are documented, as this affects how `_prepare_input` iterates over the list.

### Changing Quantization Behavior
1. Modify the logic inside `_load_llm_params` where `self.quantization_bits` is checked against `[4, 8]`.
2. If adding support for a new bit depth, update the `BitsAndBytesConfig` instantiation for that depth.
3. If the fallback logic needs adjustment, modify the `except ImportError` block to handle missing dependencies differently.

## Contracts & pitfalls
- The `chat` method does not stream token-by-token; it yields the full response at once, even if `stream=True`.
- The `_prepare_input` method relies on specific role strings ("system", "user", "assistant") being present in the message dictionary.
- Model loading failures raise `RuntimeError`s, which must be handled by the caller, as the model instance will be unusable.
- The `_generate_response` method assumes `inputs_on_device` contains `input_ids` and `attention_mask` after tokenization.

## Configuration
No configuration.
