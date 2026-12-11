# Image generation router (`src/ai/modules/server/routers/images.py`)

This file exposes REST endpoints for image generation, handling both direct execution via a local model hub or relaying requests to a remote Brain Server.

## Look here to
- How to modify the parameters accepted for image generation requests (e.g., `seed`, `negative_prompt`).
- Where to adjust the timeout (`RELAY_TIMEOUT`) or relay header (`RELAYED_HEADER`) for remote calls.
- How to change the logic for handling `on_busy` policies during generation.
- Where to find the list of available image models via the `/models` endpoint.

## Not here
- The specific implementation details of image generation (e.g., sampling algorithms): found in [ai/core/images/sd_cpp_engine.md].
- The definition of image model configurations: found in [ai/core/images/image_config.md].
- The structure of the Brain Server or its relay endpoint: found in [ai/modules/server/brain_hub.md].

## How it works
### Getting Image Model Configurations
1. Request hits `image_models` GET endpoint.
2. `_hub` retrieves the `brain_hub` from the request state.
3. If `hub.relay_url` is set, `_relay` is called to fetch models from the remote Brain Server.
4. If no relay, `hub.list_image_models` is called via `asyncio.to_thread` to list local models.
5. The result is processed to mark the `DEFAULT_IMAGE_MODEL` and returned.

### Generating an Image (Relayed)
1. Request hits `generate` POST endpoint with `ImageRequest` payload.
2. `_hub` retrieves the `brain_hub`.
3. If `hub.relay_url` is set, the payload is prepared, and `_relay` is called to forward the POST request to the Brain Server.
4. The response from the Brain Server is returned directly.

### Generating an Image (Local Execution)
1. Request hits `generate` POST endpoint with `ImageRequest` payload.
2. `_hub` retrieves the `brain_hub`.
3. Input validation checks `response_format` and `on_busy` against defined policies.
4. `hub.generate_image` is called via `asyncio.to_thread`, passing the payload details and client context.
5. Exceptions (`ImageConfigError`, `ModelNotFoundError`, `ModelBusyError`, `ModelLoadError`, `ImageEngineError`) are caught and translated into appropriate HTTP exceptions.
6. A final dictionary containing generation metadata and base64 image data is constructed and returned.

## Changing it
### Changing the default image model
1. Modify the `DEFAULT_IMAGE_MODEL` constant in [ai/core/images/image_config.md].
2. Ensure the model key matches an entry returned by `hub.list_image_models`.

### Modifying generation parameters
1. Update the `ImageRequest` Pydantic model in this file to accept new fields.
2. If the new field requires specific logic, update the call to `hub.generate_image` in the local execution path.

## Contracts & pitfalls
- The `_relay` function strictly enforces that the `RELAYED_HEADER` must not be present twice to prevent infinite relay loops.
- The `generate` endpoint strictly enforces that `response_format` must be `None` or `"b64_json"`; other values result in a 400 error.
- When relaying, the request client host is used as the `client` identifier if `payload.client` is not provided.
- The Brain Server's HTTP status codes are passed through directly to the client, potentially masking internal errors if not handled by the relay logic.

## Configuration
RELAY_TIMEOUT: Controls the maximum time (1800.0 seconds) the relay waits for the Brain Server response.
RELAYED_HEADER: The header ("x-jarvis-relayed") used to track relay depth.
