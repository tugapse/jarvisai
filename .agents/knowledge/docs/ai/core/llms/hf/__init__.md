# Hugging Face LLM Integration (`ai/core/llms/hf/__init__.py`)

This file serves as the package initializer, exposing the core components—the engine, model loader, and pipeline abstractions—for interacting with Hugging Face models.

## Look here to
- Access the main engine implementation for Hugging Face models
- Use the specific model loading mechanism for HF models
- Utilize the pipeline abstraction layer for HF models

## Not here
- The detailed implementation of the HF engine logic ([ai/core/llms/hf/hf_engine.md](/ai/core/llms/hf/hf_engine.md)).
- How models are loaded from disk or remote sources ([ai/core/llms/hf/hf_loader.md](/ai/core/llms/hf/hf_loader.md)).
- The specific execution flow of a pipeline ([ai/core/llms/hf/hf_pipeline.md](/ai/core/llms/hf/hf_pipeline.md)).

## How it works
Definitions only: no runtime flow. This file imports and exposes `HFEngineMixin`, `HFModelLoaderMixin`, and `HFPipelineMixin` from their respective modules within the package.

## Changing it
No extension points: change the code directly.

## Contracts & pitfalls
No special contracts.

## Configuration
No configuration.
