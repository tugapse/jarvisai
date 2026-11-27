## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| VectorMemory | /modules/vector_memory/vector_memory.py |

This component is the central service responsible for managing Long-Term Memory (LTM) within the AI agent. Its primary responsibility is to abstract the entire memory lifecycle: converting raw textual experiences into numerical embeddings, persisting these vectors in a database, retrieving relevant past information based on semantic similarity, and synthesizing these memories into actionable insights via an LLM.

It acts as a sophisticated service layer, sitting between the core agent logic and the underlying persistence mechanisms. It orchestrates specialized providers—such as [EmbeddingProvider](/modules/vector_memory/vector_memory.py#EmbeddingProvider), [LanguageModelProvider](/modules/vector_memory/vector_memory.py#LanguageModelProvider), and [VectorDBProvider](/modules/vector_memory/vector_memory.py#VectorDBProvider)—to handle specific tasks like embedding generation, LLM reasoning, and database interaction, respectively.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `EmbeddingProvider` | Class | Abstract base class defining the interface for generating vector embeddings from text. |
| `EmbeddingProvider.embed(text: str)` | Method | Generates a numerical vector representation for the given text. |
| `EmbeddingProvider.embed_many(texts: List[str])` | Method | Embeds several texts; providers may override with a batched implementation. |
| `LanguageModelProvider` | Class | Abstract base class defining the interface for interacting with a Language Model for tasks like importance rating and knowledge synthesis. |
| `LanguageModelProvider.rate_importance(text: str)` | Method | Asks the LLM to rate the importance of a piece of text on a scale of 1 to 10. |
| `LanguageModelProvider.summarize_and_reflect(memories: List[str])` | Method | Instructs the LLM to synthesize a list of concise, actionable insights from a collection of memories. |
| `VectorDBProvider` | Class | Abstract base class defining the interface for interacting with a Vector Database. |
| `VectorDBProvider.upsert(memory_id: str, vector: List[float], metadata: Dict[str, Any])` | Method | Stores a new memory vector and its associated metadata in the database. |
| `VectorDBProvider.query(vector: List[float], top_k: int, where: Optional[Dict[str, Any]] = None)` | Method | Searches the database for memories most similar to the given query vector. |
| `SentenceTransformerEmbeddingProvider` | Class | Implements `EmbeddingProvider` using the sentence-transformers library. |
| `SentenceTransformerEmbeddingProvider.__init__(model_name: str = DEFAULT_EMBEDDING_MODEL)` | Method | Initializes the embedding provider by loading the specified sentence transformer model. |
| `SentenceTransformerEmbeddingProvider.embed(text: str)` | Method | Encodes the input text into a high-dimensional vector. |
| `SentenceTransformerEmbeddingProvider.embed_many(texts: List[str])` | Method | Batched encoding (much faster than one call per text). |
| `LLMProvider` | Class | Implements `LanguageModelProvider` using a provided `BaseModel` (LLM). |
| `LLMProvider.__init__(llm: Optional[BaseModel])` | Method | Initializes the LLM provider with a specific LLM instance. |
| `LLMProvider.rate_importance(text: str)` | Method | Requests the LLM to score the importance of the provided text. |
| `LLMProvider.summarize_and_reflect(memories: List[str])` | Method | Uses the LLM to distill a list of concise insights from a set of raw memories. |
| `LLMProvider.send_raw_request(payload: Dict[str, Any], system_prompt: str = "")` | Method | Constructs and executes a raw request to the underlying LLM. |
| `ChromaDBProvider` | Class | Implements `VectorDBProvider` using ChromaDB for persistent vector storage. |
| `ChromaDBProvider.__init__(path: str, session_id: str = "default", collection_name: Optional[str] = None)` | Method | Initializes the ChromaDB client and collection. |
| `ChromaDBProvider.upsert(memory_id: str, vector: List[float], metadata: Dict[str, Any])` | Method | Inserts or replaces a memory record in the ChromaDB collection. |
| `ChromaDBProvider.query(vector: List[float], top_k: int, where: Optional[Dict[str, Any]] = None)` | Method | Queries the ChromaDB to find the top K most similar memories to the input vector. |
| `VectorMemory` | Class | Manages the entire lifecycle of long-term memory, including embedding, storage, retrieval, and knowledge synthesis (reflection). |
| `VectorMemory.__init__(session_id: str, llm: BaseModel | None = None, db_path: str = "./agent_ltm_db", recency_weight: float = 1.0, importance_weight: float = 1.0, relevance_weight: float = 1.0, scope_key: Optional[str] = None, llm_importance: bool = False)` | Method | Initializes the VectorMemory system components. |
| `VectorMemory.add_memory(content: str, source: str, memory_type: str = "observation", metadata: Optional[Dict[str, Any]] = None)` | Method | Processes new content, embeds it, scores it, and stores it in the vector database. |
| `VectorMemory.search(query: str, top_k: int = 5, types: Optional[Iterable[str]] = None, min_relevance: float = 0.0, touch: bool = True)` | Method | Retrieves and ranks memories based on relevance, importance, and recency. |
| `VectorMemory.retrieve_memories(query: str, top_k: int = 5, types: Optional[Iterable[str]] = None, min_relevance: float = 0.0)` | Method | Same as search() but returns only the memory texts. |
| `VectorMemory.trigger_reflection(lookback_k: int = 30)` | Method | Initiates the knowledge synthesis process. It retrieves recent memories and uses the LLM to distill them into high-level, permanent insights. |
| `resolve_ltm_scope(scope: Optional[str], session_id: str, workspace: Optional[str] = None)` | Function | Maps the LTM_SCOPE setting to the key that names the memory collection. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `VectorMemory` class orchestrates memory management. When `add_memory` is called, content is embedded via `get_embedder()`, scored (either statically via `DEFAULT_IMPORTANCE` or dynamically via `LLMProvider`), and persisted using `ChromaDBProvider`. Retrieval (`search`) first queries the database, then applies a composite scoring function combining semantic relevance, importance (weighted), and recency (weighted). The `trigger_reflection` method drives knowledge synthesis by fetching recent memories and feeding them to the `LLMProvider` for summarization, which results in new memories being added back into the system.
- **Side Effects:** The code heavily interacts with the filesystem by creating and reading/writing to the ChromaDB path (`./agent_ltm_db`) and by writing LLM outputs to a specific log file (`/logs/memory_output_active.md`). It also mutates the global state of the `_EMBEDDERS` cache and the `_CHROMA_CLIENTS` cache.
- **Error Handling:** `SentenceTransformerEmbeddingProvider` catches `ImportError` if `sentence-transformers` is missing. `LLMProvider` uses `try...except` blocks around LLM calls, defaulting to a score of 5 on failure. `ChromaDBProvider` handles potential exceptions during count/query operations by returning safe defaults (e.g., 0 or `[]`).

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `os`, `time`, `re`, `hashlib`, `threading`, `pathlib`, `typing`, `abc`, `sentence_transformers`, `chromadb`.
- **Internal:** [ai.functions](/ai/functions.py), [ai.chat.chat](/ai/chat/chat.py), [ai.core.hf_cache](/ai/core/hf_cache.py), [ai.core.llms.base_llm](/ai/core/llms/base_llm.py), [ai.modules.vector_memory.memory_tools](/ai/modules/vector_memory/memory_tools.py), [ai.direct](/ai/direct.py).