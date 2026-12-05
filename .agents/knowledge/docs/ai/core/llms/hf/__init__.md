# Hugging Face LLM Integration (`src/ai/core/llms/hf/__init__.py`)

This file serves as the public entry point for the Hugging Face LLM integration package, exposing the core engine, model loader, and pipeline abstractions.

## Look here to
- Access the primary engine implementation for Hugging Face models.
- Use the dedicated model loading utility for Hugging Face models.
- Instantiate the high-level pipeline abstraction for HF models.

## Not here
- Detailed implementation of the engine logic: see [ai/core/llms/hf/hf_engine.md](/ai/core/llms/hf/hf_engine.md).
- Specifics on how models are loaded: see [ai/core/llms/hf/hf_loader.md](/ai/core/llms/hf/hf_loader.md).
- Pipeline execution flow details: see [ai/core/llms/hf/hf_pipeline.md](/ai/core/llms/hf/hf_pipeline.md).

## How it works
Definitions only: no runtime flow. This file imports and exposes the primary mixins for the HF engine, model loader, and pipeline components.

## Changing it
No extension points: change the code directly.

## Contracts & pitfalls
No special contracts.

## Configuration
No configuration.
