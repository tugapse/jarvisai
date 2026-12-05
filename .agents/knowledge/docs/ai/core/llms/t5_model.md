# T5Model (`src/ai/core/llms/t5_model.py`)

This file implements the `T5Model` class, which integrates T5-type (encoder-decoder / Seq2Seq) Hugging Face models for tasks like summarization or translation.

## Look here to
- How to load a T5 model using specific quantization bits (4-bit or 8-bit).
- What to do if Hugging Face model access is gated (GatedRepoError).
- How to format a list of conversation messages into the single input string required by T5.
- How to pass generation parameters like `temperature` or `top_p` during a chat call.
- How to check if GPU resources are available before attempting model loading or inference.

## Not here
- The core definition of `BaseModel` or its required initialization parameters ([ai/core/llms/base_llm.md](/ai/core/llms/base_llm.md)).
- The mechanism for handling API retries ([ai/core/llms/api_retry.md](/ai/core/llms/api_retry.md)).
- The definition of events like `STREAMING_FINISHED_EVENT` ([ai/core/events.md](/ai/core/events.md)).
- The implementation details of caching pretrained models ([ai/core/hf_cache.md](/ai/core/hf_cache.md)).

## How it works
### Initialization Flow
1. `T5Model.__init__` is called, setting up `self.model_name`, `self.quantization_bits`, and `self.generation_defaults`.
2. `_load_llm_params` is called to load the model and tokenizer.
3. `init_pytorch_cuda` is called to check for GPU availability.
4. `load_pretrained` is used to load `AutoTokenizer.from_pretrained` and `AutoModelForSeq2SeqLM.from_pretrained` based on quantization settings.
5. Errors like `GatedRepoError` or `RepositoryNotFoundError` are caught, raising specific `RuntimeError`s or logging access instructions.

### Chat Generation Flow
1. `chat` is called with `messages` and optional `options`.
2. `_prepare_input` converts the `messages` list into a single formatted string, respecting the `system_prompt`.
3. If GPU is available, CUDA cache is cleared and garbage collection runs.
4. The input text is tokenized using `self.tokenizer`, ensuring the correct device placement (`inputs_on_device`).
5. `_generate_response` is called, passing the tokenized inputs and merged generation options.
6. `self.model.generate` executes the inference, and the resulting tensor is decoded by `self.tokenizer.decode`.
7. The final response text is yielded.

### Pulling Model Flow
1. `pull` is called with a `model_name`.
2. It attempts to load both `AutoTokenizer` and `AutoModelForSeq2SeqLM` using `load_pretrained`.
3. Success logs a message; failure logs an error.

## Changing it
### Adjusting Quantization Strategy
1. Modify the logic within `_load_llm_params` to support new quantization bit values (e.g., 2-bit).
2. Update the `BitsAndBytesConfig` instantiation logic inside `_load_llm_params` to match the new bit depth requirements.
3. Ensure `self.quantization_bits` is correctly set or reset if the required libraries (`bitsandbytes`) are missing.

### Modifying Input Formatting
1. Change the `labels` dictionary within `_prepare_input` to alter how roles are presented (e.g., change "Jarvis Ai" to "AI").
2. Update the logic in `_prepare_input` to handle new message roles that might be passed in the `messages` list.

## Contracts & pitfalls
- The `chat` method does not yield token-by-token output; it returns the full response in one yield, despite the `stream` parameter default.
- Model loading relies on `ai.core.hf_cache.load_pretrained` to manage local storage; failure here results in a `RuntimeError`.
- If `bitsandbytes` is not installed, quantization falls back to non-quantized loading, which might consume more VRAM.
- The `_prepare_input` function strictly expects roles to be 'system', 'user', or 'assistant' (case-insensitive) to be formatted correctly.

## Configuration
No configuration.
