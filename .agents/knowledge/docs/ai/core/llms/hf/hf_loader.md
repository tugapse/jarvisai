# HFModelLoaderMixin (`src/ai/core/llms/hf/hf_loader.py`)

This mixin class encapsulates the logic for loading language models and tokenizers from the Hugging Face Hub, managing quantization, device mapping, and caching.

## Look here to
- How to configure 4-bit or 8-bit quantization using `BitsAndBytesConfig` for model loading.
- Where to modify the default `tokenizer_kwargs` when loading a model from the Hub.
- How to ensure the model loads correctly when `bitsandbytes` is unavailable.
- What parameters control the device mapping (`self.device_map`) during model loading.

## Not here
- The definition of the base LLM parameters or the PyTorch CUDA initialization: handled by `super()._load_llm_params(kwargs=kwargs)`.
- The specific implementation of caching logic: handled by `ai/core/hf_cache.py` (`load_pretrained`).
- Logging utilities: provided by `ai/functions.py` (`func.log`, `func.debug`).

## How it works
### Loading LLM Parameters and Initializing Environment
1. `_load_llm_params` calls `super()._load_llm_params(kwargs=kwargs)` to set up base parameters.
2. `self.init_pytorch_cuda()` is called to initialize PyTorch CUDA.
3. `func.log` logs the intent to load the model.
4. Tokenizer loading prepares `tokenizer_kwargs` by merging defaults with overrides from `self.options.get("tokenizer_kwargs", {})`.
5. Quantization method (`self.quantization_method`) is checked:
    - If "awq", no BNB config is created.
    - If "awq" is not selected, and `self.quantization_bits` is 4 or 8, it attempts to import `bitsandbytes` and creates a `BitsAndBytesConfig` (4-bit uses `nf4` and `bfloat16`; 8-bit uses `load_in_8bit=True`).
    - If `bitsandbytes` fails to import or an exception occurs, `self.quantization_bits` is set to 0, and loading proceeds without BNB config.
6. If `quantization_config` exists, `load_kwargs` is updated with it, and `device_map` is added if GPU is available.
7. If no quantization config, `load_kwargs` is updated with `torch_dtype=torch.bfloat16` and `device_map` if GPU is available.
8. `self.tokenizer` is loaded using `load_pretrained(AutoTokenizer.from_pretrained, ...)` with `tokenizer_kwargs`.
9. The tokenizer's pad token is set to its EOS token if it is `None`.
10. If GPU is available, `torch.cuda.empty_cache()` is called.
11. `self.model` is loaded using `load_pretrained(AutoModelForCausalLM.from_pretrained, ...)` with the final `load_kwargs`.

## Changing it
### Changing Quantization Strategy
1. Modify `self.quantization_method` or `self.quantization_bits` in the calling context.
2. If changing to a new quantization type, update the logic within the `if quant_method == "awq":` block or the `if self.quantization_bits in [4, 8]:` block.
3. If introducing a new BNB configuration, ensure the necessary imports (`bitsandbytes`, `transformers`) are available or handle the `ImportError` fallback gracefully.

### Modifying Tokenizer Loading Behavior
1. Adjust the default `tokenizer_kwargs` in the code.
2. If you need to change how user-provided overrides affect the tokenizer, modify the merging logic: `tokenizer_kwargs.update(overrides)`.

## Contracts & pitfalls
- The code assumes `self.is_gpu_available()` correctly reflects hardware status.
- If `bitsandbytes` is not installed, the system silently falls back to non-quantized loading by setting `self.quantization_bits = 0`.
- The tokenizer's pad token is explicitly set to the EOS token if it is missing after loading.
- Model loading relies on `load_pretrained` from `ai/core/hf_cache.py` to handle caching and retrieval.

## Configuration
No configuration.
