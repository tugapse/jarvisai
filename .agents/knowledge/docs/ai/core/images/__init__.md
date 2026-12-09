# Image generation (`ai/core/images/__init__.py`)

This file serves as the entry point for image generation capabilities, managing the interaction with diffusion models like Z-Image and FLUX.2 via `stable-diffusion.cpp`.

## Look here to
- How to trigger an image generation request using the image module.
- Understand the process of swapping image models on the GPU.
- Find details on how the image generation process is isolated from the main server.

## Not here
- The specific implementation details of the diffusion models themselves.
- The logic for the LLM interaction, which is separate from image generation.

## How it works
### Image Generation Flow
1. A request is initiated to generate an image.
2. The system ensures the GPU is available, managing the loading and unloading of the image model (e.g., via `BrainHub.generate_image`).
3. The image model runs within a dedicated child process (`sd_worker`).
4. The result is returned, ensuring that a crash in the C++ worker process does not affect the main server.

## Changing it
No extension points: change the code directly.

## Contracts & pitfalls
- The Brain Server owns the GPU resource.
- Image models and the LLM must not share the GPU; the hub must unload one before loading the other.
- The image model runs in a child process (`sd_worker`) to ensure a crash in the C++ code does not crash the server.

## Configuration
No configuration.
