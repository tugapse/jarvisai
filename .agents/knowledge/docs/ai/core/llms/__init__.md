# LLM Model Initialization (`ai/core/llms/__init__.py`)

This file manages the initialization strategy for language models, specifically preventing CUDA context collisions by deferring model loading to the `ModelManager`.

## Look here to
- How to ensure only the correct model type (e.g., GGUF vs. PyTorch) is loaded?
- Where is the logic to prevent CUDA context collisions during model loading?
- How does the `ModelManager` handle the lazy-loading of specific model classes?

## Not here
- The specific signatures or descriptions of individual model classes.
- The implementation details of the `ModelManager` itself.

## How it works
### Model Loading Strategy
1. The initialization process avoids eager imports of all models to prevent CUDA context collisions.
2. The `ModelManager` is responsible for handling the lazy-loading of specific model classes based on runtime selection.

## Changing it
No extension points: change the code directly.

## Contracts & pitfalls
- Do not eagerly import all model classes, as this can cause CUDA context collisions if PyTorch-based models are loaded when a GGUF model is selected.
- The `ModelManager` must correctly handle the lazy-loading of model classes.

## Configuration
No configuration.
