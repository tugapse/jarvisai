# LLM Model Initialization (`ai/core/llms/__init__.py`)

This file manages the initialization strategy for LLM models, specifically preventing CUDA context collisions by deferring model loading to the `ModelManager`.

## Look here to
- How to ensure only the correct LLM backend (e.g., GGUF vs. PyTorch) is initialized?
- Where is the lazy-loading mechanism for specific model classes implemented?
- What caused the previous CUDA context collision during model loading?

## Not here
- The specific implementation details of any individual LLM model class.
- The configuration settings for the `ModelManager`.

## How it works
### Initialization Flow
1. The file structure prevents eager import of all models.
2. The `ModelManager` is responsible for handling the lazy-loading of specific model classes upon request.

## Changing it
No extension points: change the code directly.

## Contracts & pitfalls
- Do not eagerly import all model classes, as this triggers CUDA context initialization prematurely.
- Rely on the `ModelManager` to handle the correct, lazy loading of the selected model type.

## Configuration
No configuration.
