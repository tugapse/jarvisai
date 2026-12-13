"""POST /api/v1/embeddings: text embeddings for long-term memory and knowledge search.

The Brain Server computes them with its embedding model; a relay server forwards them to its
Brain Server (see ``get_embedder``), so machines without a GPU never load the model. Open like
chat completions (trusted networks only); only the built-in embedding model is served, so a
client can't make the server download arbitrary models.
"""

from typing import List, Optional, Union

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    """
    Translates a localized string using the provided key and arguments.

    :param key: The localization key to look up.
    :param kwargs: Keyword arguments to format into the string.
    :return: The translated string.
    """
    return LocaleService.get_instance().get(f"modules.server.routers.embeddings.{key}", **kwargs)


router = APIRouter()

MAX_TEXTS = 512
MAX_CHARS = 2_000_000
RELAYED_HEADER = "x-jarvis-relayed"


class EmbeddingRequest(BaseModel):
    """
    Defines the structure for an incoming request to generate embeddings.

    :param input: The text to embed, which can be a single string or a list of strings.
    :param model: Optional identifier for the embedding model to use. Defaults to the built-in model.
    """
    input: Union[str, List[str]]
    model: Optional[str] = None


@router.post("/api/v1/embeddings")
async def embeddings(payload: EmbeddingRequest, request: Request):
    """
    Computes text embeddings in an OpenAI-style format.

    Expects a payload like: `{"input": str | [str]}` and returns: `{"data": [{"index": int, "embedding": list[float]}]}`.

    :param payload: The request body containing the input text(s) and optional model name.
    :param request: The incoming HTTP request object, used to check for relay headers.
    :raises HTTPException: If the model is restricted, the request is too large, or the embedding service is unavailable.
    :return: A dictionary containing the list of generated embeddings.
    """
    from ai.modules.vector_memory.vector_memory import (DEFAULT_EMBEDDING_MODEL, RemoteEmbeddingProvider,
                                                        get_embedder)
    model = payload.model or DEFAULT_EMBEDDING_MODEL
    if model != DEFAULT_EMBEDDING_MODEL:
        raise HTTPException(status_code=400, detail=_t("error.embedding_model_restricted", DEFAULT_EMBEDDING_MODEL=DEFAULT_EMBEDDING_MODEL))
    texts = [payload.input] if isinstance(payload.input, str) else list(payload.input)
    if not texts:
        return {"object": "list", "model": model, "data": []}
    if len(texts) > MAX_TEXTS or sum(len(t) for t in texts) > MAX_CHARS:
        raise HTTPException(status_code=413, detail=_t("error.request_too_large", MAX_TEXTS=MAX_TEXTS, MAX_CHARS=MAX_CHARS))
    try:
        embedder = get_embedder(model)
    except ImportError as e:
        raise HTTPException(status_code=503, detail=_t("error.embeddings_unavailable", e=e))
    if isinstance(embedder, RemoteEmbeddingProvider):
        if request.headers.get(RELAYED_HEADER):
            # A relay pointing at another relay (or at itself) would forward forever.
            raise HTTPException(status_code=508, detail=_t("error.embedding_relayed_twice"))
        embedder = RemoteEmbeddingProvider(embedder.base_url, model, relayed=True)
    try:
        vectors = await run_in_threadpool(embedder.embed_many, texts)
    except RuntimeError as e:
        raise HTTPException(status_code=502, detail=str(e))
    return {"object": "list", "model": model,
            "data": [{"object": "embedding", "index": i, "embedding": v} for i, v in enumerate(vectors)]}