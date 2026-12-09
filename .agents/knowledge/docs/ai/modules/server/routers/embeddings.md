# Embeddings Router (`src/ai/modules/server/routers/embeddings.py`)

This file exposes a FastAPI endpoint for generating text embeddings, enforcing constraints on model usage and request size.

## Look here to
- How to change the maximum number of texts (`MAX_TEXTS`) or total characters (`MAX_CHARS`) allowed in an embedding request.
- Where to modify the default embedding model used if `payload.model` is omitted.
- How to handle or enforce the relay header (`x-jarvis-relayed`) when forwarding requests to a remote provider.
- How to change the error codes or messages returned when embeddings are unavailable or the request is too large.

## Not here
- The definition of the default embedding model (`DEFAULT_EMBEDDING_MODEL`): see [ai/modules/vector_memory/vector_memory.md](/ai/modules/vector_memory/vector_memory.md).
- The implementation details of the embedding model provider or the remote provider: see [ai/modules/vector_memory/vector_memory.md](/ai/modules/vector_memory/vector_memory.md).
- The overall structure of the Brain Server: see [ai/__init__.md](/ai/__init__.md).

## How it works
### Processing a standard embedding request
1. The endpoint receives an `EmbeddingRequest` payload via POST to `/api/v1/embeddings`.
2. It determines the `model` to use, defaulting to `DEFAULT_EMBEDDING_MODEL` unless specified in the payload.
3. It validates that the requested `model` is exactly `DEFAULT_EMBEDDING_MODEL`; otherwise, it raises a 400 error.
4. The input is normalized from a single string or a list of strings into a list of texts.
5. It checks if the number of texts exceeds `MAX_TEXTS` or if the total character count exceeds `MAX_CHARS`; if so, it raises a 413 error.
6. It attempts to retrieve an embedder using `get_embedder(model)`. If this fails due to an `ImportError`, it raises a 503 error.
7. If the retrieved `embedder` is a `RemoteEmbeddingProvider` and the `x-jarvis-relayed` header is present, it raises a 508 error to prevent infinite relay loops.
8. If it is a remote provider, it wraps it into a new `RemoteEmbeddingProvider` instance with `relayed=True`.
9. The `embedder.embed_many` method is called asynchronously within a threadpool using `run_in_threadpool`.
10. If `embedder.embed_many` raises a `RuntimeError`, a 502 error is returned.
11. The resulting vectors are formatted into the standard OpenAI-style response structure and returned.

## Changing it
### Restricting allowed embedding models
1. Modify the `DEFAULT_EMBEDDING_MODEL` constant in [ai/modules/vector_memory/vector_memory.md](/ai/modules/vector_memory/vector_memory.md) if you wish to change the default.
2. If you wish to allow other models, modify the validation logic inside the `embeddings` function to permit them, and update the corresponding error message.

### Adjusting request size limits
1. Change the value of `MAX_TEXTS` at the top of this file to alter the maximum number of inputs.
2. Change the value of `MAX_CHARS` at the top of this file to alter the maximum total character count.

## Contracts & pitfalls
- The endpoint strictly enforces that only `DEFAULT_EMBEDDING_MODEL` can be used; any other model specified in the payload results in a 400 error.
- The system relies on `get_embedder(model)` succeeding; failure results in a 503 error, indicating the model/provider is unavailable on the server.
- If the `x-jarvis-relayed` header is present on a request handled by a remote provider, the request is rejected with a 508 error to prevent infinite recursion.
- The response format must strictly adhere to `{"object": "list", "model": model, "data": [...]}`.

## Configuration
No configuration.
