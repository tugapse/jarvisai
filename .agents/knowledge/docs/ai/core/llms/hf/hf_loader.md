# HFModelLoaderMixin (`src/ai/core/llms/hf/hf_loader.py`)

This mixin class encapsulates the logic for initializing and loading large language models from the Hugging Face Hub, managing quantization, device placement, and caching.

## Look here to
- Determine how to load a model using 4-bit or 8-bit quantization via BitsAndBytesConfig.
- Find the logic for applying custom keyword arguments to the tokenizer during loading.
- Understand the flow for loading an AWQ model versus a standard quantized model.
- See how PyTorch CUDA initialization is handled before model loading begins.

## Not here
- The definition of the `HFModelLoaderMixin` class itself (signatures/descriptions).
- The implementation details of `load_pretrained` ([ai/core/hf_cache.md]).
- The definition of `func.log` or `func.debug` ([ai/functions.md]).

## How it works
### Loading LLM Parameters and Initializing Environment
1. Call `super()._load_llm_params(kwargs=kwargs)` to handle base LLM parameter loading.
2. Call `self.init_pytorch_cuda()` to initialize PyTorch CUDA capabilities.
3. Set `self.torch_lib = torch`.
4. Log preparation start for `self.model_name`.
5. Initialize `load_kwargs` with `{"trust_remote_code": True}`.
6. Check `self.options.get("tokenizer_kwargs", {})` and merge overrides into `tokenizer_kwargs`.
7. Check `self.quantization_method`:
    a. If "awq", log selection and proceed to native AWQ loading path.
    b. If not "awq", check `self.quantization_bits` (4 or 8):
        i. Attempt to import `bitsandbytes` and create `BitsAndBytesConfig` based on the bit size.
        ii. If `ImportError` or other exceptions occur, log a warning/error and set `self.quantization_bits = 0` (fallback to non-quantized).
8. If `quantization_config` exists:
    a. Add `quantization_config` to `load_kwargs`.
    b. If `self.is_gpu_available()`, add `self.device_map` to `load_kwargs`.
    c. Log attempt to load with BNB config.
9. Else (no quantization config):
    a. If `quant_method` is "awq", log native AWQ loading.
    b. Otherwise, log standard loading.
    c. If `self.is_gpu_available()`, set `load_kwargs["torch_dtype"] = torch.bfloat16` and add `self.device_map`.
10. Load tokenizer using `load_pretrained(AutoTokenizer.from_pretrained, self.model_name, **tokenizer_kwargs)`.
11. Set `self.tokenizer.pad_token` to `self.tokenizer.eos_token` if `pad_token` is `None`.
12. If `self.is_gpu_available()`, call `torch.cuda.empty_cache()`.
13. Load model using `load_pretrained(AutoModelForCausalLM.from_pretrained, self.model_name, **load_kwargs)`.
14. Log successful model load.

## Changing it
### Modifying Quantization Bit Sizes
1. Update the logic within the `if self.quantization_bits in [4, 8]:` block to support new bit sizes (e.g., 2-bit).
2. Ensure the corresponding `BitsAndBytesConfig` parameters are correctly defined for the new size.
3. Verify that the `ImportError` fallback logic correctly handles the new bit size if `bitsandbytes` is unavailable.

### Changing Default GPU Loading Behavior
1. Modify the logic in the `else` block (when `quantization_config` is None) to change the default `torch_dtype` or `device_map` assignment when running on GPU.
2. If changing the default behavior, ensure `self.is_gpu_available()` checks are still respected.

## Contracts & pitfalls
- The code relies on `bitsandbytes` being available for 4-bit or 8-bit quantization; failure results in a fallback to non-quantized loading (`self.quantization_bits = 0`).
- The tokenizer's pad token is explicitly set to the EOS token if it is missing after loading.
- Model loading relies on `load_pretrained` ([ai/core/hf_cache.md]) to handle actual caching and downloading.
- The logic assumes that if `self.quantization_method` is "awq", the repository is pre-quantized for AWQ loading.

## Configuration
No configuration.
