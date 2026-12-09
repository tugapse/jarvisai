# ImageConfig (`ai/core/images/image_config.py`)

This file defines the structure and validation logic for image generation model configurations, handling how model assets are referenced and how user requests are translated into worker job parameters.

## Look here to
- validate if a given dictionary structure conforms to an image model configuration
- determine the required model paths (e.g., `diffusion_model_path`) for an image generation job
- see how user request parameters like `size`, `steps`, and `cfg_scale` are merged with model defaults
- understand the constraints on reference images (`ref_images`) before they are passed to the worker
- find the logic for resolving model file specifications (local path vs. Hugging Face download)

## Not here
- The actual execution or running of the image generation process itself
- The definition of the worker process that consumes the job dictionary
- The list of all available model names (only the default is defined here)

## How it works
### Validating an Image Model Configuration
1. Call `is_image_config(config_data)` to check if `model_type` is in `IMAGE_MODEL_TYPES`.
2. If valid, `ImageModelConfig.from_dict` validates the structure: checks for required `model_properties.files`, ensures all file keys are in `FILE_KEYS`, and validates `loras` structure and strength types.
3. It validates that `prompt_template` and `ref_prompt_template` contain the `{prompt}` placeholder if they are present.
4. The resulting `ImageModelConfig` object is created.

### Building a Worker Job from Request and Config
1. `build_job` starts by extracting and validating the prompt, applying `prompt_template` or `ref_prompt_template` if `raw_prompt` is false.
2. It calculates `width` and `height` by calling `parse_size` on the request's `size` and then applying `_side` to ensure dimensions are multiples of 16.
3. It extracts and validates numerical parameters (`n`, `steps`, `cfg_scale`, `seed`) from the request, falling back to `config.defaults`.
4. It validates `vae_tiling` against `VAE_TILING_VALUES`.
5. It calls `check_ref_images(refs)` if `ref_images` are present to validate base64 format and size.
6. A final job dictionary is constructed containing the processed prompt, dimensions, and parameters.

### Resolving Model Files
1. `resolve_file` checks if the `spec` is a string; if so, it treats it as a local path and verifies its existence using `os.path.isfile`.
2. If `spec` is a dictionary, it assumes a Hugging Face reference and uses `huggingface_hub.hf_hub_download` to fetch and cache the file.

## Changing it
### Changing the allowed model types
1. Modify the `IMAGE_MODEL_TYPES` tuple in `ai/core/images/image_config.py`.
2. Update the logic in `is_image_config` if necessary to handle new types.

### Adjusting dimension constraints
1. Modify `MIN_SIDE`, `MAX_SIDE`, or `SIDE_STEP` constants in `ai/core/images/image_config.py`.
2. If changing `SIDE_STEP`, ensure downstream components expecting 16-pixel block alignment are aware.

### Modifying default generation parameters
1. Update the `defaults` dictionary within a specific model configuration when loading it via `ImageModelConfig.from_dict`.
2. Alternatively, update the `defaults` dictionary within the `ImageModelConfig` instance passed to `build_job`.

## Contracts & pitfalls
- `FILE_KEYS` and `ENGINE_OPTION_KEYS` are strict: any unknown key in model properties will raise an `ImageConfigError`.
- `_side` function enforces that all dimensions are multiples of 16, which is a hard requirement for the underlying diffusion model.
- `build_job` requires a non-empty prompt; an empty prompt will raise an `ImageConfigError`.
- `check_ref_images` strictly validates that reference images are PNG, JPEG, or WebP and adhere to size limits.
- `ImageModelConfig.from_dict` requires that if `files` are present, at least one of `model_path` or `diffusion_model_path` must exist.

## Configuration
No configuration.
