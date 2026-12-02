## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| VectorMemory | /ai/modules/vector_memory/vector_memory.py |

This component is the central orchestrator for managing Long-Term Memory (LTM) within the application. It is responsible for the entire memory lifecycle: converting raw textual inputs into numerical vectors via embedding, persisting these vectors and associated metadata into a database, retrieving relevant memories based on semantic similarity, and synthesizing high-level insights from past experiences.

It acts as a high-level service layer within the application architecture. It coordinates specialized providers—such as [EmbeddingProvider](/ai/modules/vector_memory/vector_memory.md) implementations, [LanguageModelProvider](/ai/modules/vector_memory/vector_memory.md) implementations, and [VectorDBProvider](/ai/modules/vector_memory/vector_memory.md) implementations—to perform its core functions like `search` and `trigger_reflection`.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `EmbeddingProvider` | Class | Abstract base class defining the interface for generating vector embeddings from text. |
| `EmbeddingProvider.embed` | Method | Generates a numerical vector representation for the given text. |
| `EmbeddingProvider.embed_many` | Method | Embeds several texts; providers may override with a batched implementation. |
| `LanguageModelProvider` | Class | Abstract base class defining the interface for interacting with a Language Model for tasks like importance rating and knowledge synthesis. |
| `LanguageModelProvider.rate_importance` | Method | Asks the LLM to rate the importance of a piece of text on a scale of 1 to 10. |
| `LanguageModelProvider.summarize_and_reflect` | Method | Instructs the LLM to synthesize a list of concise, actionable insights from a collection of memories. |
| `VectorDBProvider` | Class | Abstract base class defining the interface for interacting with a Vector Database. |
| `VectorDBProvider.upsert` | Method | Stores a new memory vector and its associated metadata in the database. |
| `VectorDBProvider.query` | Method | Searches the database for memories most similar to the given query vector. |
| `SentenceTransformerEmbeddingProvider` | Class | Implements `EmbeddingProvider` using the sentence-transformers library. |
| `SentenceTransformerEmbeddingProvider.__init__` | Method | Initializes the embedding provider by loading the specified sentence transformer model. |
| `SentenceTransformerEmbeddingProvider.embed` | Method | Encodes the input text into a high-dimensional vector. |
| `SentenceTransformerEmbeddingProvider.embed_many` | Method | Batched encoding (much faster than one call per text). |
| `LLMProvider` | Class | Implements `LanguageModelProvider` using a provided `BaseModel` (LLM). |
| `LLMProvider.__init__` | Method | Initializes the LLM provider with a specific LLM instance. |
| `LLMProvider.rate_importance` | Method | Requests the LLM to score the importance of the provided text. |
| `LLMProvider.summarize_and_reflect` | Method | Uses the LLM to distill a list of concise insights from a set of raw memories. |
| `LLMProvider.send_raw_request` | Method | Constructs and executes a raw request to the underlying LLM. |
| `LLMProvider._execute_llm_call` | Method | Handles the actual execution of the LLM call, managing file output and error handling. |
| `ChromaDBProvider` | Class | Implements `VectorDBProvider` using ChromaDB for persistent vector storage. |
| `ChromaDBProvider.__init__` | Method | Initializes the ChromaDB client and collection. |
| `ChromaDBProvider.upsert` | Method | Inserts or replaces a memory record in the ChromaDB collection. |
| `ChromaDBProvider.upsert_many` | Method | Batched upsert. |
| `ChromaDBProvider.count` | Method | Number of records in the collection. |
| `ChromaDBProvider.query` | Method | Queries the ChromaDB to find the top K most similar memories to the input vector. |
| `ChromaDBProvider.get` | Method | Returns `{id: metadata}` for the given ids / filter (all records when both are None). |
| `ChromaDBProvider.update_metadata` | Method | Replaces the metadata of existing records. |
| `ChromaDBProvider.delete` | Method | Deletes records by id and/or metadata filter. |
| `VectorMemory` | Class | Manages the entire lifecycle of long-term memory, including embedding, storage, retrieval, and knowledge synthesis (reflection). |
| `VectorMemory.__init__` | Method | Initializes the VectorMemory system components. |
| `VectorMemory._importance` | Method | Determines the importance score for a memory, either via LLM or default settings. |
| `VectorMemory.add_memory` | Method | Processes new content, embeds it, scores it, and stores it in the vector database. |
| `VectorMemory._type_filter` | Method | Generates a metadata filter dictionary based on a list of memory types. |
| `VectorMemory.search` | Method | Retrieves and ranks memories based on relevance, importance, and recency. |
| `VectorMemory.retrieve_memories` | Method | Same as `search()` but returns only the memory texts. |
| `VectorMemory.trigger_reflection` | Method | Initiates the knowledge synthesis process. It retrieves recent memories and uses the LLM to distill them into high-level, permanent insights. |
| `VectorMemory._calculate_recency_score` | Method | Calculates a score based on how long ago a memory was last accessed, using an exponential decay model. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `VectorMemory` class orchestrates memory operations. `add_memory` calculates an importance score (either via LLM or static default) and embeds the content using `get_embedder()`. It then persists the vector and metadata via `ChromaDBProvider.upsert`. `search` performs a vector similarity query on `ChromaDBProvider`, then applies a weighted scoring function combining relevance (from DB), importance (from metadata), and recency (calculated internally). `trigger_reflection` retrieves recent memories and passes them to `LLMProvider.summarize_and_reflect` to generate new, high-level insights which are then added back into memory.
- **Side Effects:** The component interacts with the filesystem (via `ChromaDBProvider` for persistent storage) and the network (via `LLMProvider` when calling external LLMs). It also mutates internal state (`self.new_memories`).
- **Error Handling:** `LLMProvider` catches exceptions during LLM execution, logging the error via `ai.functions.error` and returning an empty string. `VectorMemory.search` handles potential database query failures gracefully.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `os`, `time`, `re`, `hashlib`, `threading`, `pathlib`, `typing`, `abc`, `sentence_transformers`, `chromadb`.
- **Internal:** [ai.functions](/ai/functions.md), [ai.chat.chat](/ai/chat/chat.md), [ai.core.hf_cache](/ai/core/hf_cache.md), [ai.core.llms.base_llm](/ai/core/llms/base_llm.md), [ai.modules.vector_memory.memory_tools](/ai/modules/vector_memory/memory_tools.md), [ai.direct](/ai/direct.md).
