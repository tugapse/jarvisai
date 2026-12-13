import os
import time
import re
import json
import hashlib
import importlib.util
import sys
import threading
from pathlib import Path
from typing import Any, List, Optional, Dict, Iterable
from abc import ABC, abstractmethod

import ai.functions as func
from ai.chat.chat import ChatRoles
from ai.core.hf_cache import load_pretrained
from ai.core.llms.base_llm import BaseModel
from ai.tools.memory.tools import MemoryTools
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    """Translates a localized string key using the LocaleService."""
    return LocaleService.get_instance().get(f"modules.vector_memory.vector_memory.{key}", **kwargs)


DEFAULT_EMBEDDING_MODEL = "all-MiniLM-L6-v2"

# Importance (1-10) per memory type, used unless LLM rating is enabled.
DEFAULT_IMPORTANCE: Dict[str, int] = {
    "decision": 8,
    "user_preference": 8,
    "reflection": 7,
    "fact": 6,
    "episode": 6,
    "distilled_observation": 5,
    "observation": 5,
    "communication": 4,
    "chat_turn": 3,
}

LTM_SCOPES = ("project", "session", "global")

# Kinds stated on purpose (remember): they are checked against similar memories when written, and a
# newer one supersedes the ones it updates. Their recency counts from when they were written.
DURABLE_KINDS = ("decision", "user_preference", "fact")
STATUS_ACTIVE = "active"
STATUS_SUPERSEDED = "superseded"
SIMILAR_MIN = 0.80     # similarity above which an existing memory is compared with a new one
DUPLICATE_MIN = 0.97   # without an LLM: similarity treated as the same memory
SHORT_ID_LEN = 8

STATUS_EXPIRED = "expired"
STATUS_FORGOTTEN = "forgotten"   # the user forgot it on purpose (ai memory forget, /memory forget)
INACTIVE_STATUSES = (STATUS_SUPERSEDED, STATUS_EXPIRED, STATUS_FORGOTTEN)

# Kinds compared with each other (when written, and by the consolidation): what the user stated,
# plus the reflections distilled from it.
CONSOLIDATE_KINDS = DURABLE_KINDS + ("reflection",)
CONFLICT_MIN = 0.75        # similarity that puts two memories in the same group for consolidation
MAX_GROUP = 8
_STATEMENT_RE = re.compile(r"^\s*(?:[-*\d.)]+\s*)?\**\s*(decision|user_preference|fact|reflection)\s*\**\s*:\s*(.+?)\s*$",
                           re.IGNORECASE)

# Days a memory of each kind lives without being recalled (0 or missing = forever). Decisions,
# preferences, facts and reflections never expire: they are only superseded.
DEFAULT_EXPIRE_DAYS: Dict[str, int] = {
    "chat_turn": 30,
    "communication": 30,
    "observation": 60,
    "distilled_observation": 60,
    "episode": 180,
}
STALE_PENALTY = 0.5        # score taken off a memory whose files changed since it was written
MAX_TRACKED_FILES = 20
MAX_HASHED_BYTES = 5 * 1024 * 1024

RELATION_SAME, RELATION_UPDATES, RELATION_UNRELATED = "same", "updates", "unrelated"
_RELATION_RE = re.compile(r"(\d+)\s*[:.)\-]\s*\**\s*(SAME|UPDATES|CONTRADICTS|UNRELATED)", re.IGNORECASE)


def short_id(memory_id: str) -> str:
    """The id shown to agents: 'm-' and the first characters of the full id."""
    return f"m-{str(memory_id or '')[:SHORT_ID_LEN]}"


def resolve_memory_path(path: str, root: Optional[str] = None) -> str:
    """Absolute path for a tool path ('@ROOT/src/a.py', relative or absolute)."""
    path = str(path or "").strip()
    if root is None:
        try:
            from ai.tools.base import get_project_root
            root = get_project_root()
        except Exception:
            root = os.getcwd()
    if path == "@ROOT":
        path = root
    elif path.startswith("@ROOT/"):
        path = os.path.join(root, path[len("@ROOT/"):])
    elif not os.path.isabs(os.path.expanduser(path)):
        path = os.path.join(root, path)
    return os.path.normpath(os.path.expanduser(path))


def file_fingerprint(path: str) -> Optional[str]:
    """A short hash of the file's content (size and mtime for very big files); None when it is gone."""
    try:
        stat = os.stat(path)
        if not os.path.isfile(path):
            return None
        if stat.st_size > MAX_HASHED_BYTES:
            return f"size:{stat.st_size}:{stat.st_mtime_ns}"
        digest = hashlib.sha1()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 16), b""):
                digest.update(chunk)
        return digest.hexdigest()[:16]
    except OSError:
        return None


def fingerprint_files(paths: Iterable[str], root: Optional[str] = None) -> Dict[str, str]:
    """{absolute path: fingerprint} of the files in ``paths`` that exist (at most MAX_TRACKED_FILES)."""
    out: Dict[str, str] = {}
    for raw in paths or []:
        if len(out) >= MAX_TRACKED_FILES:
            break
        path = resolve_memory_path(raw, root)
        if path in out:
            continue
        fingerprint = file_fingerprint(path)
        if fingerprint:
            out[path] = fingerprint
    return out


def changed_files(files_json: Any, cache: Optional[Dict[str, Optional[str]]] = None) -> List[str]:
    """Files of a memory (its 'files' metadata) whose content changed or that were deleted since."""
    try:
        files = json.loads(files_json) if isinstance(files_json, str) else dict(files_json or {})
    except (TypeError, ValueError):
        return []
    changed = []
    for path, fingerprint in files.items():
        if cache is not None and path in cache:
            current = cache[path]
        else:
            current = file_fingerprint(path)
            if cache is not None:
                cache[path] = current
        if current != fingerprint:
            changed.append(path)
    return changed


def memory_date(created_at: Any) -> str:
    """'YYYY-MM-DD' of a memory's creation time ('' when unknown)."""
    try:
        return time.strftime("%Y-%m-%d", time.localtime(float(created_at)))
    except (TypeError, ValueError, OverflowError, OSError):
        return ""


class EmbeddingProvider(ABC):
    """
    Abstract base class defining the interface for generating vector embeddings from text.
    """
    @abstractmethod
    def embed(self, text: str) -> List[float]:
        """
        Generates a numerical vector representation for the given text.

        :param text: The input string to be embedded.
        :return: A list of floats representing the embedding vector.
        """
        pass

    def embed_many(self, texts: List[str]) -> List[List[float]]:
        """Embeds several texts; providers may override with a batched implementation."""
        return [self.embed(t) for t in texts]


class LanguageModelProvider(ABC):
    """
    Abstract base class defining the interface for interacting with a Language Model
    for tasks like importance rating and knowledge synthesis.
    """
    @abstractmethod
    def rate_importance(self, text: str) -> int:
        """
        Asks the LLM to rate the importance of a piece of text on a scale of 1 to 10.

        :param text: The text content to be rated.
        :return: An integer representing the importance score.
        """
        pass

    @abstractmethod
    def summarize_and_reflect(self, memories: List[str]) -> List[str]:
        """
        Instructs the LLM to synthesize a list of concise, actionable insights from a collection of memories.

        :param memories: A list of raw memory strings to analyze.
        :return: A list of synthesized insight strings.
        """
        pass


class VectorDBProvider(ABC):
    """
    Abstract base class defining the interface for interacting with a Vector Database.
    """
    @abstractmethod
    def upsert(self, memory_id: str, vector: List[float], metadata: Dict[str, Any]):
        """
        Stores a new memory vector and its associated metadata in the database.

        :param memory_id: A unique identifier for the memory.
        :param vector: The numerical embedding vector.
        :param metadata: A dictionary containing descriptive information about the memory.
        """
        pass

    @abstractmethod
    def query(self, vector: List[float], top_k: int, where: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        """
        Searches the database for memories most similar to the given query vector.

        :param vector: The query embedding vector.
        :param top_k: The maximum number of results to return.
        :param where: Optional metadata filter.
        :return: A list of dictionaries, each containing the ID, score, and metadata of a retrieved memory.
        """
        pass


class SentenceTransformerEmbeddingProvider(EmbeddingProvider):
    """
    Implements EmbeddingProvider using the sentence-transformers library.
    """
    def __init__(self, model_name: str = DEFAULT_EMBEDDING_MODEL):
        """
        Sets up the provider; the model itself loads on the first embed (see ``model``), so a
        command that never embeds (e.g. ``ai knowledge build``) doesn't pay the ~3 s import.

        :param model_name: The name of the sentence transformer model to use.
        :raises ImportError: If sentence-transformers is not installed.
        """
        if not _module_available("sentence_transformers"):
            raise ImportError("sentence-transformers is not installed. Run: ai install (Long Term Memory).")
        self.model_name = model_name
        self._model = None
        self._model_lock = threading.Lock()

    @property
    def model(self):
        """The SentenceTransformer, loaded the first time it is needed."""
        if self._model is None:
            with self._model_lock:
                if self._model is None:
                    from sentence_transformers import SentenceTransformer
                    func.log(f"Loading embedding model: {self.model_name}")
                    self._model = load_pretrained(SentenceTransformer, self.model_name,
                                                  default_org="sentence-transformers")
        return self._model

    def embed(self, text: str) -> List[float]:
        """
        Encodes the input text into a high-dimensional vector.

        :param text: The text string to embed.
        :return: The resulting embedding vector as a list of floats.
        """
        return self.model.encode(text).tolist()

    def embed_many(self, texts: List[str]) -> List[List[float]]:
        """Batched encoding (much faster than one call per text)."""
        if not texts:
            return []
        return [v.tolist() for v in self.model.encode(list(texts), batch_size=32)]


def _module_available(name: str) -> bool:
    """True when ``name`` can be imported, without importing it."""
    if name in sys.modules:
        return True
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ValueError):
        return False


class RemoteEmbeddingProvider(EmbeddingProvider):
    """
    Embeddings computed by a Brain Server (``POST /api/v1/embeddings``), so a machine without a GPU
    never loads the embedding model. The vectors are the same model's, so a database built with
    local embeddings stays valid.
    """

    BATCH = 128
    TIMEOUT = 120
    CONNECT_TIMEOUT = 5.0

    def __init__(self, base_url: str, model_name: str = DEFAULT_EMBEDDING_MODEL, relayed: bool = False):
        """``relayed``: a server forwarding a client's request (marked so a loop of relays stops)."""
        self.base_url = base_url.rstrip("/")
        self.model_name = model_name
        self.relayed = relayed

    def embed(self, text: str) -> List[float]:
        return self.embed_many([text])[0]

    def embed_many(self, texts: List[str]) -> List[List[float]]:
        texts = list(texts)
        vectors: List[List[float]] = []
        for start in range(0, len(texts), self.BATCH):
            vectors.extend(self._request(texts[start:start + self.BATCH]))
        return vectors

    def _request(self, texts: List[str]) -> List[List[float]]:
        import httpx
        url = f"{self.base_url}/api/v1/embeddings"
        try:
            response = httpx.post(url, json={"model": self.model_name, "input": texts},
                                  timeout=httpx.Timeout(self.TIMEOUT, connect=self.CONNECT_TIMEOUT),
                                  headers={"X-Jarvis-Relayed": "1"} if self.relayed else None)
        except (httpx.ConnectError, httpx.ConnectTimeout) as e:
            local = self._local_fallback()
            if local is None:
                raise RuntimeError(_t("warn.embedding_server_unreachable", base_url=self.base_url, e=e)) from e
            func.out(_t("warn.embedding_server_unreachable_fallback", base_url=self.base_url, __name__=type(e).__name__, texts=len(texts)), level="WARNING")
            return local.embed_many(texts)
        except httpx.HTTPError as e:
            raise RuntimeError(_t("warn.embedding_server_unreachable", base_url=self.base_url, e=e)) from e
        if response.status_code != 200:
            try:
                detail = response.json().get("detail")
            except Exception:
                detail = response.text[:200]
            raise RuntimeError(_t("error.embedding_server_refused", base_url=self.base_url, status_code=response.status_code, detail=detail))
        data = sorted(response.json().get("data") or [], key=lambda d: d.get("index", 0))
        if len(data) != len(texts):
            raise RuntimeError(_t("error.embedding_server_mismatch", base_url=self.base_url, data=len(data), texts=len(texts)))
        return [d["embedding"] for d in data]


    def _local_fallback(self) -> Optional[EmbeddingProvider]:
        """
        With RELAY_FALLBACK_ENABLED, the same embedding model on this machine (its vectors match the
        server's), used while the server cannot be reached; else None.
        """
        try:
            from ai.config import ProgramConfig, ProgramSetting
            from ai.modules.server.relay_fallback import parse_bool
            config = ProgramConfig.get_current()
            if config is None or not parse_bool(config.get(ProgramSetting.RELAY_FALLBACK_ENABLED, False)):
                return None
        except Exception:
            return None
        return get_embedder(self.model_name, remote_url=None)


def embedding_url() -> Optional[str]:
    """
    The Brain Server that computes embeddings: VECTOR_EMBEDDING_URL, else SERVER_RELAY_URL (a relay
    machine has no GPU of its own). None, or VECTOR_EMBEDDING_URL "local", means this machine.
    """
    try:
        from ai.config import ProgramConfig, ProgramSetting
        config = ProgramConfig.get_current()
        explicit = config.get(ProgramSetting.VECTOR_EMBEDDING_URL)
        relay = config.get(ProgramSetting.SERVER_RELAY_URL)
    except Exception:
        return None
    if isinstance(explicit, str) and explicit.strip():
        return None if explicit.strip().lower() == "local" else explicit.strip()
    return relay.strip() if isinstance(relay, str) and relay.strip() else None


_EMBEDDERS: Dict[Any, EmbeddingProvider] = {}
_EMBEDDERS_LOCK = threading.Lock()


def get_embedder(model_name: str = DEFAULT_EMBEDDING_MODEL, remote_url: Optional[str] = "auto") -> EmbeddingProvider:
    """
    Returns a shared embedding provider for ``model_name`` (the model is loaded once per process).
    With a Brain Server for embeddings (``remote_url``, by default ``embedding_url()``), it asks
    that server instead of loading the model here; ``remote_url=None`` forces this machine.

    The cache is keyed by the provider class too, so tests that patch the class get a fresh mock.
    """
    url = embedding_url() if remote_url == "auto" else remote_url
    if url:
        key = (RemoteEmbeddingProvider, model_name, url.rstrip("/"))
        factory = lambda: RemoteEmbeddingProvider(url, model_name)
    else:
        key = (SentenceTransformerEmbeddingProvider, model_name)
        factory = lambda: SentenceTransformerEmbeddingProvider(model_name)
    with _EMBEDDERS_LOCK:
        if key not in _EMBEDDERS:
            _EMBEDDERS[key] = factory()
        return _EMBEDDERS[key]


class LLMProvider(LanguageModelProvider):
    """
    Implements LanguageModelProvider using a provided BaseModel (LLM).
    Handles prompting, rating, and knowledge synthesis via LLM calls.
    """
    def __init__(self, llm: Optional[BaseModel]):
        """
        Initializes the LLM provider with a specific LLM instance.

        :param llm: An optional instance of BaseModel to perform LLM operations.
        """
        self.llm = llm

    def rate_importance(self, text: str) -> int:
        """
        Requests the LLM to score the importance of the provided text.

        :param text: The text content to rate.
        :return: The integer importance score, defaulting to 5 on failure.
        """
        prompt = {
            "instruction": "Rate the importance of this information for long-term retention (1-10). Respond with only an integer.",
            "task_context": text
        }
        response = self.send_raw_request(prompt, system_prompt="/no_think Response must be a single integer.")
        try:
            match = re.search(r'\d+', response)
            return max(1, min(10, int(match.group(0)))) if match else 5
        except Exception:
            return 5

    def summarize_and_reflect(self, memories: List[str]) -> List[str]:
        """
        Uses the LLM to distill a list of concise insights from a set of raw memories.

        :param memories: A list of raw memory strings.
        :return: A list of synthesized, bulleted insight strings.
        """
        memories_str = "\n".join(f"- {m}" for m in memories)
        prompt = {
            "instruction": (
                "Analyze these memories of past work. Extract durable insights: decisions taken, "
                "facts about the project or the user, preferences, and lessons learned (what worked, what failed). "
                "Ignore conversational filler and anything already obvious. "
                "Output a bulleted list of concise, self-contained insights."
            ),
            "task_context": memories_str
        }
        response = self.send_raw_request(prompt, system_prompt="You are a memory synthesis engine. Output only the list.")
        return [line.strip().lstrip('-*').strip() for line in response.split('\n') if line.strip().startswith(('-', '*'))]

    def judge_relations(self, new: str, existing: List[str]) -> List[str]:
        """
        How a new memory relates to each existing one: 'same', 'updates' (the new one changes,
        corrects or contradicts it) or 'unrelated'. Unparsed answers count as 'unrelated'.
        """
        listed = "\n".join(f"{i}. {text}" for i, text in enumerate(existing, 1))
        prompt = {
            "instruction": (
                "A NEW memory is about to be saved. For each numbered EXISTING memory, say how the new one "
                "relates to it:\n"
                "SAME - it says the same thing (maybe in other words).\n"
                "UPDATES - it is about the same subject but changes, corrects or contradicts it, so the "
                "existing memory is now out of date.\n"
                "UNRELATED - another subject, or both can be true at the same time.\n"
                "Answer with one line per existing memory, like '1: UPDATES'. Nothing else."
            ),
            "task_context": f"NEW:\n{new}\n\nEXISTING:\n{listed}",
        }
        response = self.send_raw_request(prompt, system_prompt="/no_think You compare memories. Output only the lines.")
        relations = [RELATION_UNRELATED] * len(existing)
        for number, verdict in _RELATION_RE.findall(response or ""):
            index = int(number) - 1
            if 0 <= index < len(existing):
                verdict = verdict.lower()
                relations[index] = RELATION_SAME if verdict == "same" else (
                    RELATION_UPDATES if verdict in ("updates", "contradicts") else RELATION_UNRELATED)
        return relations

    def consolidate_group(self, entries: List[Dict[str, Any]]) -> List["tuple[str, str]"]:
        """
        Rewrites memories about one subject as the fewest statements true now. ``entries`` have
        kind, date and content. Returns (kind, text) pairs ([] when the answer can't be used).
        """
        listed = "\n".join(f"{i}. [{e.get('kind')} · {e.get('date') or 'unknown date'}] {e.get('content')}"
                           for i, e in enumerate(entries, 1))
        prompt = {
            "instruction": (
                "These memories are about the same subject. Rewrite them as the FEWEST statements that are true now.\n"
                "Rules:\n"
                "- When they conflict, the newer one (later date) wins.\n"
                "- What the user stated (decision, user_preference, fact) outranks reflection (the assistant's own summaries).\n"
                "- Keep every detail that is still true. Never invent anything.\n"
                "- A memory that is still correct and not repeated elsewhere: copy it unchanged.\n"
                "Output one line per statement: 'KIND: text', KIND being decision, user_preference, fact or reflection. "
                "Nothing else."
            ),
            "task_context": listed,
        }
        response = self.send_raw_request(prompt, system_prompt="/no_think You consolidate memories. Output only the lines.")
        out = []
        for line in (response or "").splitlines():
            match = _STATEMENT_RE.match(line)
            if match and match.group(2).strip():
                out.append((match.group(1).lower(), match.group(2).strip()))
        return out

    def send_raw_request(self, payload: Dict[str, Any], system_prompt: str = "") -> str:
        """
        Constructs and executes a raw request to the underlying LLM.

        :param payload: Dictionary containing the instruction and context for the LLM.
        :param system_prompt: The system-level instruction to guide the LLM's behavior.
        :return: The raw string response received from the LLM.
        """
        messages = [
            BaseModel.create_message(ChatRoles.SYSTEM, system_prompt),
            BaseModel.create_message(ChatRoles.USER,
                f"CONTEXT:\n{payload.get('task_context')}\n\n"
                f"INSTRUCTION:\n{payload.get('instruction')}"
            )
        ]
        return self._execute_llm_call(messages).strip()

    def _execute_llm_call(self, messages: List[Dict[str, str]]) -> str:
        """
        Handles the actual execution of the LLM call, managing file output and error handling.

        :param messages: The list of messages to send to the LLM.
        :return: The content read from the output file, or an empty string on failure.
        """
        if not self.llm:
            return ""

        import uuid
        from ai.agents.llm_connector import llm_call_lock
        from ai.direct import ask  # lazy: ai.direct imports modules that import this one

        # Own file per call and the model's agent call lock: several agent runs may consolidate
        # memory at the same time on one model.
        output_filename = f"{func.get_root_directory()}/logs/memory_output_{uuid.uuid4().hex[:8]}.md"
        system = next((m.get("content", "") for m in messages if m.get("role") == ChatRoles.SYSTEM), None)
        try:
            with llm_call_lock(self.llm):
                if system is not None:
                    self.llm.system_prompt = system
                ask(
                    self.llm,
                    messages,
                    hide_think_anim=True,
                    print_output=False,
                    output_filename=output_filename,
                    write_to_file=True,
                    stream=True
                )

            if os.path.exists(output_filename):
                with open(output_filename, "r", encoding="utf-8") as f:
                    content = f.read()
                return content
            return ""

        except Exception as e:
            func.error(_t("error.llm_execution_failed", e=e))
            return ""
        finally:
            try:
                os.remove(output_filename)
            except OSError:
                pass


_CHROMA_CLIENTS: Dict[str, Any] = {}
_CHROMA_LOCK = threading.Lock()


def get_chroma_client(path: str):
    """Returns one shared PersistentClient per database path."""
    try:
        import chromadb
    except ImportError as e:
        raise ImportError(_t("error.chroma_db_not_installed")) from e
    path = os.path.abspath(path)
    with _CHROMA_LOCK:
        if path not in _CHROMA_CLIENTS:
            os.makedirs(path, exist_ok=True)
            _CHROMA_CLIENTS[path] = chromadb.PersistentClient(path=path)
        return _CHROMA_CLIENTS[path]


def scope_collection_name(scope_key: str) -> str:
    """Name of the ChromaDB collection holding the memories of an LTM scope (see resolve_ltm_scope)."""
    return f"s_{hashlib.md5(scope_key.encode()).hexdigest()}"


class ChromaDBProvider(VectorDBProvider):
    """
    Implements VectorDBProvider using ChromaDB for persistent vector storage.
    """
    def __init__(self, path: str, session_id: str = "default", collection_name: Optional[str] = None):
        """
        Initializes the ChromaDB client and collection.

        :param path: The directory path where the ChromaDB data will be stored.
        :param session_id: Scope key used to derive the collection name (when collection_name is not given).
        :param collection_name: Explicit collection name.
        :raises ImportError: If chromadb is not installed.
        """
        self.client = get_chroma_client(path)
        metadata = {"hnsw:space": "cosine"}
        if not collection_name:
            collection_name = scope_collection_name(session_id)
            metadata["scope_key"] = session_id  # tells which project a memory collection belongs to
        self.collection_name = collection_name
        func.log(f"Initializing ChromaDB: {collection_name}")
        self.collection = self.client.get_or_create_collection(name=collection_name, metadata=metadata)

    def upsert(self, memory_id: str, vector: List[float], metadata: Dict[str, Any]):
        """
        Inserts or replaces a memory record in the ChromaDB collection.

        :param memory_id: The unique ID of the memory.
        :param vector: The embedding vector.
        :param metadata: The associated metadata dictionary.
        """
        self.collection.upsert(ids=[memory_id], embeddings=[vector], metadatas=[metadata])

    def upsert_many(self, ids: List[str], vectors: List[List[float]], metadatas: List[Dict[str, Any]]):
        """Batched upsert."""
        if ids:
            self.collection.upsert(ids=ids, embeddings=vectors, metadatas=metadatas)

    def count(self) -> int:
        """Number of records in the collection."""
        try:
            return self.collection.count()
        except Exception:
            return 0

    def query(self, vector: List[float], top_k: int, where: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        """
        Queries the ChromaDB to find the top K most similar memories to the input vector.

        :param vector: The query embedding vector.
        :param top_k: The number of top results to retrieve.
        :param where: Optional metadata filter (Chroma ``where`` syntax).
        :return: A list of dictionaries containing ID, similarity score, and metadata for each result.
        """
        total = self.count()
        if total == 0:
            return []
        kwargs: Dict[str, Any] = {"query_embeddings": [vector], "n_results": max(1, min(top_k, total))}
        if where:
            kwargs["where"] = where
        results = self.collection.query(**kwargs)
        if not results or not results['ids'] or not results['ids'][0]:
            return []

        output = []
        distances = results.get('distances')
        for i in range(len(results['ids'][0])):
            similarity = 1.0 - distances[0][i] if distances else 0.0
            output.append({'id': results['ids'][0][i], 'score': similarity, 'metadata': results['metadatas'][0][i]})
        return output

    def get(self, ids: Optional[List[str]] = None, where: Optional[Dict[str, Any]] = None) -> Dict[str, Dict[str, Any]]:
        """Returns ``{id: metadata}`` for the given ids / filter (all records when both are None)."""
        kwargs: Dict[str, Any] = {"include": ["metadatas"]}
        if ids is not None:
            kwargs["ids"] = ids
        if where:
            kwargs["where"] = where
        res = self.collection.get(**kwargs)
        return {i: (m or {}) for i, m in zip(res.get("ids", []), res.get("metadatas", []) or [])}

    def get_vectors(self, where: Optional[Dict[str, Any]] = None):
        """(ids, embeddings, metadatas) of the records matching ``where`` (all when None)."""
        kwargs: Dict[str, Any] = {"include": ["embeddings", "metadatas"]}
        if where:
            kwargs["where"] = where
        res = self.collection.get(**kwargs)
        embeddings = res.get("embeddings")
        embeddings = [] if embeddings is None else [list(e) for e in embeddings]
        return list(res.get("ids", [])), embeddings, [m or {} for m in (res.get("metadatas") or [])]

    def update_metadata(self, ids: List[str], metadatas: List[Dict[str, Any]]):
        """Replaces the metadata of existing records."""
        if ids:
            self.collection.update(ids=ids, metadatas=metadatas)

    def delete(self, ids: Optional[List[str]] = None, where: Optional[Dict[str, Any]] = None):
        """Deletes records by id and/or metadata filter."""
        if not ids and not where:
            return
        kwargs: Dict[str, Any] = {}
        if ids:
            kwargs["ids"] = ids
        if where:
            kwargs["where"] = where
        self.collection.delete(**kwargs)


def resolve_ltm_scope(scope: Optional[str], session_id: str, workspace: Optional[str] = None) -> str:
    """
    Maps the LTM_SCOPE setting to the key that names the memory collection.

- ``project`` (default): one memory per workspace folder, shared by all its sessions.
- ``session``: one memory per session (the old behaviour).
- ``global``: one memory for everything.
    """
    scope = (scope or "project").strip().lower()
    if scope == "session":
        return f"session:{session_id}"
    if scope == "global":
        return "global"
    if not workspace:
        from ai.tools.base import working_directory
        workspace = working_directory()
    return f"project:{os.path.abspath(workspace)}"


class VectorMemory:
    """
    Manages the entire lifecycle of long-term memory, including embedding, storage,
    retrieval, and knowledge synthesis (reflection).
    """
    def __init__(
        self,
        session_id: str,
        llm: BaseModel | None = None,
        db_path: str = "./agent_ltm_db",
        recency_weight: float = 1.0,
        importance_weight: float = 1.0,
        relevance_weight: float = 1.0,
        scope_key: Optional[str] = None,
        llm_importance: bool = False,
        collection_name: Optional[str] = None,
        expire_days: Optional[Dict[str, Any]] = None,
    ):
        """
        Initializes the VectorMemory system components.

        :param session_id: The current session id (stored with each memory).
        :param llm: An optional LLM instance used for reflection (and rating, when llm_importance is on).
        :param db_path: Path to the persistent vector database storage.
        :param recency_weight: Weight applied to the recency score during retrieval.
        :param importance_weight: Weight applied to the importance score during retrieval.
        :param relevance_weight: Weight applied to the similarity score during retrieval.
        :param scope_key: Key naming the collection (see resolve_ltm_scope). Defaults to the session id.
        :param llm_importance: Ask the LLM to rate each memory instead of using DEFAULT_IMPORTANCE.
        :param collection_name: Open this existing collection instead of the scope's (whose key is unknown).
        :param expire_days: Days each memory kind lives without being recalled, over DEFAULT_EXPIRE_DAYS (0 = forever).
        """
        self.session_id = session_id
        self.expire_days = dict(DEFAULT_EXPIRE_DAYS)
        for kind, days in (expire_days or {}).items() if isinstance(expire_days, dict) else []:
            try:
                self.expire_days[str(kind)] = max(0, int(days))
            except (TypeError, ValueError):
                continue
        self.scope_key = scope_key or session_id
        self.db = ChromaDBProvider(path=db_path, session_id=self.scope_key, collection_name=collection_name)
        self.embedder = get_embedder()
        self.llm = LLMProvider(llm=llm) if llm else None
        self.llm_importance = llm_importance

        self.recency_weight = recency_weight
        self.importance_weight = importance_weight
        self.relevance_weight = relevance_weight
        self.new_memories = 0  # memories added since the last reflection
        self.tools = MemoryTools(self)

    def _importance(self, content: str, memory_type: str) -> int:
        """Determines the importance score for a memory, using LLM if configured."""
        if self.llm and self.llm_importance:
            return self.llm.rate_importance(content)
        return DEFAULT_IMPORTANCE.get(memory_type, 5)

    def add_memory(self, content: str, source: str, memory_type: str = "observation", metadata: Optional[Dict[str, Any]] = None,
                   vector: Optional[List[float]] = None, files: Optional[Iterable[str]] = None) -> Optional[str]:
        """
        Processes new content, embeds it, scores it, and stores it in the vector database.

        :param content: The raw text content of the memory.
        :param source: Where the content originated (e.g., 'chat', 'observation').
        :param memory_type: Categorization of the memory (see DEFAULT_IMPORTANCE).
        :param metadata: Extra scalar metadata to store.
        :param vector: The content's embedding, when the caller already has it.
        :param files: Files the memory is about: their fingerprints are kept, and the memory is shown as
                      possibly outdated once one of them changes.
        :return: The memory id, or None when nothing was stored.
        """
        if not content or not str(content).strip():
            return None
        content = str(content).strip()

        importance = self._importance(content, memory_type)
        vector = vector if vector is not None else self.embedder.embed(content)
        memory_id = hashlib.sha256(content.encode()).hexdigest()
        now = time.time()

        record = {
            "content": content,
            "source": source,
            "type": memory_type,
            "session_id": self.session_id or "",
            "created_at": now,
            "last_accessed_at": now,
            "importance": importance,
            "status": STATUS_ACTIVE,
        }
        for k, v in (metadata or {}).items():
            if isinstance(v, (str, int, float, bool)):
                record[k] = v
        if files:
            fingerprints = fingerprint_files(files)
            if fingerprints:
                record["files"] = json.dumps(fingerprints)

        self.db.upsert(memory_id=memory_id, vector=vector, metadata=record)
        self.new_memories += 1
        func.log(f"Memory Archived [{memory_type}]: {content[:40]}... (ID: {memory_id[:8]})")
        return memory_id

    # ---------------------------------------------------------------- keeping memories current

    def remember(self, content: str, kind: str = "fact", source: str = "AGENT",
                 replaces: Optional[Iterable[str]] = None, metadata: Optional[Dict[str, Any]] = None,
                 may_supersede: bool = True) -> Dict[str, Any]:
        """
        Stores a fact stated on purpose, keeping memory current:

        - the memories named in ``replaces`` (ids or short ids) are superseded by the new one;
        - similar active memories of the durable kinds are compared with it (by the LLM when there
          is one, else only near-identical text counts): the ones it updates are superseded, and
          when it only repeats one, nothing new is stored.

        Superseded memories are kept (marked), never deleted. ``may_supersede=False`` (reflections:
        the assistant's own summaries) only skips repeats and never supersedes anything.

        :return: {"id", "stored", "superseded": [ids], "duplicate_of", "unknown": [refs]}.
        """
        content = str(content or "").strip()
        if not content:
            return {"id": None, "stored": False, "superseded": [], "duplicate_of": None, "unknown": []}
        vector = self.embedder.embed(content)
        new_id = hashlib.sha256(content.encode()).hexdigest()
        refs = [str(r).strip() for r in (replaces or []) if str(r or "").strip()]
        explicit, unknown = self.resolve_ids(refs)
        explicit = [i for i in explicit if i != new_id]

        try:
            existing = self.db.get(ids=[new_id]).get(new_id)
        except Exception:
            existing = None
        if existing is not None and existing.get("status") not in INACTIVE_STATUSES and not explicit:
            # The very same text is already remembered (a superseded copy is stored again: it is current once more).
            self._touch([new_id])
            return {"id": new_id, "stored": False, "superseded": [], "duplicate_of": new_id, "unknown": unknown}

        candidates = [c for c in self._similar_active(vector) if c["id"] not in explicit and c["id"] != new_id]
        relations = self._relations(content, candidates)
        same = next((c for c, r in zip(candidates, relations) if r == RELATION_SAME), None)
        updated = [c["id"] for c, r in zip(candidates, relations) if r == RELATION_UPDATES] if may_supersede else []
        if not may_supersede:
            explicit = []

        if same is not None and not explicit and not updated:
            self._touch([same["id"]])
            return {"id": same["id"], "stored": False, "superseded": [], "duplicate_of": same["id"], "unknown": unknown}

        stored_id = self.add_memory(content, source=source, memory_type=kind, metadata=metadata, vector=vector)
        old = list(dict.fromkeys(explicit + updated + ([same["id"]] if same is not None else [])))
        superseded = self.supersede([i for i in old if i != stored_id], stored_id)
        return {"id": stored_id, "stored": True, "superseded": superseded, "duplicate_of": None, "unknown": unknown}

    def _similar_active(self, vector: List[float], kinds: Iterable[str] = CONSOLIDATE_KINDS, limit: int = 5) -> List[Dict[str, Any]]:
        """Active memories of ``kinds`` similar to ``vector`` (similarity >= SIMILAR_MIN), closest first."""
        try:
            hits = self.db.query(vector=vector, top_k=limit * 2, where=self._type_filter(kinds))
        except Exception as e:
            func.debug(f"VectorMemory: similarity check failed: {e}")
            return []
        out = []
        for hit in hits:
            meta = hit.get("metadata") or {}
            if meta.get("status") in INACTIVE_STATUSES or hit.get("score", 0.0) < SIMILAR_MIN:
                continue
            out.append({"id": hit.get("id"), "content": meta.get("content", ""), "score": hit.get("score", 0.0)})
        return out[:limit]

    def _relations(self, content: str, candidates: List[Dict[str, Any]]) -> List[str]:
        """Determines the relationship between the new content and a list of candidate memories."""
        if not candidates:
            return []
        if self.llm is not None:
            try:
                return self.llm.judge_relations(content, [c["content"] for c in candidates])
            except Exception as e:
                func.debug(f"VectorMemory: could not compare memories with the LLM: {e}")
        return [RELATION_SAME if c["score"] >= DUPLICATE_MIN else RELATION_UNRELATED for c in candidates]

    def resolve_ids(self, refs: Iterable[str]) -> "tuple[List[str], List[str]]":
        """(full ids found, refs not found) for full ids, short ids ('m-1a2b3c4d') or id prefixes."""
        found: List[str] = []
        unknown: List[str] = []
        refs = [str(r).strip() for r in refs if str(r or "").strip()]
        if not refs:
            return found, unknown
        try:
            all_ids = list(self.db.get().keys())
        except Exception:
            all_ids = []
        for ref in refs:
            prefix = ref[2:] if ref.lower().startswith("m-") else ref
            matches = [i for i in all_ids if i.startswith(prefix)] if prefix else []
            if len(matches) == 1:
                if matches[0] not in found:
                    found.append(matches[0])
            else:
                unknown.append(ref)
        return found, unknown

    def supersede(self, old_ids: Iterable[str], new_id: Optional[str]) -> List[str]:
        """Marks ``old_ids`` as superseded by ``new_id``. Returns the ids that were marked."""
        old_ids = [i for i in old_ids if i]
        if not old_ids:
            return []
        try:
            current = self.db.get(ids=old_ids)
        except Exception as e:
            func.debug(f"VectorMemory: could not read memories to supersede: {e}")
            return []
        now = time.time()
        ids, metas = [], []
        for memory_id in old_ids:
            meta = current.get(memory_id)
            if meta is None:
                continue
            ids.append(memory_id)
            metas.append({**meta, "status": STATUS_SUPERSEDED, "superseded_by": new_id or "", "superseded_at": now})
        if ids:
            self.db.update_metadata(ids, metas)
            func.log(f"Memory superseded: {', '.join(short_id(i) for i in ids)} by {short_id(new_id or '')}")
        return ids

    # ---------------------------------------------------------------- management (ai memory, /memory)

    def _record(self, memory_id: str, meta: Dict[str, Any], now: Optional[float] = None) -> Dict[str, Any]:
        """Formats a raw memory metadata dictionary into a standardized record for display/use."""
        status = meta.get("status") or STATUS_ACTIVE
        if status == STATUS_ACTIVE and self._expired(meta, now):
            status = STATUS_EXPIRED
        return {
            "id": memory_id,
            "content": meta.get("content", ""),
            "type": meta.get("type", ""),
            "source": meta.get("source", ""),
            "status": status,
            "created_at": meta.get("created_at"),
            "last_accessed_at": meta.get("last_accessed_at"),
            "superseded_by": meta.get("superseded_by") or "",
            "stale": [os.path.basename(p) for p in changed_files(meta["files"])] if meta.get("files") else [],
        }

    def list_memories(self, kinds: Optional[Iterable[str]] = None, include_inactive: bool = False,
                      limit: Optional[int] = None) -> List[Dict[str, Any]]:
        """Memories, newest first (active ones only unless ``include_inactive``)."""
        records = self.db.get(where=self._type_filter(kinds))
        now = time.time()
        out = [self._record(i, m, now) for i, m in records.items()]
        if not include_inactive:
            out = [r for r in out if r["status"] == STATUS_ACTIVE]
        out.sort(key=lambda r: float(r.get("created_at") or 0), reverse=True)
        return out[:limit] if limit else out

    def get_memory(self, ref: str) -> Optional[Dict[str, Any]]:
        """One memory by id or short id, whatever its status."""
        found, _ = self.resolve_ids([ref])
        if not found:
            return None
        meta = self.db.get(ids=found[:1]).get(found[0])
        return self._record(found[0], meta) if meta is not None else None

    def forget(self, refs: Iterable[str], delete: bool = False) -> "tuple[List[str], List[str]]":
        """
        Marks memories as forgotten (no longer recalled, kept), or deletes them. Returns
        (ids handled, refs not found).
        """
        found, unknown = self.resolve_ids(refs)
        if not found:
            return [], unknown
        if delete:
            self.db.delete(ids=found)
            return found, unknown
        current = self.db.get(ids=found)
        now = time.time()
        ids = list(current)
        self.db.update_metadata(ids, [{**current[i], "status": STATUS_FORGOTTEN, "forgotten_at": now} for i in ids])
        return ids, unknown

    def restore(self, refs: Iterable[str]) -> "tuple[List[str], List[str]]":
        """Makes memories current again (undoes superseded / expired / forgotten). Returns (ids, refs not found)."""
        found, unknown = self.resolve_ids(refs)
        if not found:
            return [], unknown
        current = self.db.get(ids=found)
        now = time.time()
        ids = list(current)
        self.db.update_metadata(ids, [{**current[i], "status": STATUS_ACTIVE, "superseded_by": "",
                                       "last_accessed_at": now} for i in ids])
        return ids, unknown

    # ---------------------------------------------------------------- consolidation

    def conflict_groups(self, kinds: Iterable[str] = CONSOLIDATE_KINDS, min_similarity: float = CONFLICT_MIN,
                        max_group: int = MAX_GROUP) -> List[List[Dict[str, Any]]]:
        """
        Groups of active memories about the same subject (similarity >= ``min_similarity``), the
        candidates for consolidation: each group has at least two memories, oldest first.
        """
        import numpy as np

        ids, vectors, metas = self.db.get_vectors(where=self._type_filter(kinds))
        now = time.time()
        keep = [k for k, m in enumerate(metas)
                if (m.get("status") or STATUS_ACTIVE) == STATUS_ACTIVE and not self._expired(m, now)]
        if len(keep) < 2:
            return []
        matrix = np.array([vectors[k] for k in keep], dtype=float)
        norms = np.linalg.norm(matrix, axis=1, keepdims=True)
        matrix = matrix / np.where(norms == 0, 1, norms)
        similarity = matrix @ matrix.T

        parent = list(range(len(keep)))

        def find(i):
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i

        for i in range(len(keep)):
            for j in range(i + 1, len(keep)):
                if similarity[i, j] >= min_similarity:
                    parent[find(j)] = find(i)
        clusters: Dict[int, List[int]] = {}
        for i in range(len(keep)):
            clusters.setdefault(find(i), []).append(i)

        groups = []
        for members in clusters.values():
            if len(members) < 2:
                continue
            records = [self._record(ids[keep[i]], metas[keep[i]], now) for i in members]
            records.sort(key=lambda r: float(r.get("created_at") or 0))
            groups.append(records[-max_group:])   # the newest ones, when a group is very large
        groups.sort(key=lambda g: -len(g))
        return groups

    def consolidate(self, max_groups: int = 10, dry_run: bool = False) -> Dict[str, Any]:
        """
        Resolves each group of similar memories (see conflict_groups) with one LLM call: the group
        is rewritten as the fewest statements true now; members that are not kept as they are get
        superseded by the new statements. An answer with more statements than memories, or none,
        leaves the group alone. ``dry_run`` asks the LLM but changes nothing.

        :return: {"groups", "changed", "stored", "superseded", "details": [{"before", "after"}]}.
        """
        report: Dict[str, Any] = {"groups": 0, "changed": 0, "stored": 0, "superseded": 0, "details": []}
        if self.llm is None:
            raise RuntimeError("Consolidation needs a model.")
        groups = self.conflict_groups()[:max_groups]
        report["groups"] = len(groups)
        for group in groups:
            entries = [{"kind": r["type"], "date": memory_date(r["created_at"]), "content": r["content"]} for r in group]
            try:
                statements = self.llm.consolidate_group(entries)
            except Exception as e:
                func.debug(f"VectorMemory: consolidation of a group failed: {e}")
                continue
            if not statements or len(statements) > len(group):
                continue
            by_text = {self._norm(r["content"]): r for r in group}
            kept_ids, new_texts = set(), []
            for kind, text in statements:
                same = by_text.get(self._norm(text))
                if same is not None:
                    kept_ids.add(same["id"])
                else:
                    new_texts.append((kind if kind in CONSOLIDATE_KINDS else self._main_kind(group), text))
            old = [r for r in group if r["id"] not in kept_ids]
            if not old:
                continue   # everything still holds as it is
            report["changed"] += 1
            report["details"].append({"before": [f"[{r['type']}] {r['content']}" for r in group],
                                      "after": [f"[{k}] {t}" for k, t in statements]})
            if dry_run:
                continue
            new_ids = [self.add_memory(text, source="CONSOLIDATION", memory_type=kind) for kind, text in new_texts]
            new_ids = [i for i in new_ids if i]
            report["stored"] += len(new_ids)
            successor = new_ids[0] if new_ids else (next(iter(kept_ids)) if kept_ids else "")
            report["superseded"] += len(self.supersede([r["id"] for r in old if r["id"] not in new_ids], successor))
        if report["changed"] and not dry_run:
            func.log(f"Memory consolidated: {report['changed']} group(s), {report['superseded']} superseded.")
        return report

    @staticmethod
    def _norm(text: str) -> str:
        """Normalizes text by removing punctuation and whitespace for comparison."""
        return re.sub(r"[\s.]+", " ", str(text or "")).strip().lower()

    @staticmethod
    def _main_kind(group: List[Dict[str, Any]]) -> str:
        """The kind for a merged statement the LLM gave no valid kind: what the user stated wins."""
        kinds = [r["type"] for r in group]
        for kind in ("decision", "user_preference", "fact"):
            if kind in kinds:
                return kind
        return "reflection"

    def _expired(self, meta: Dict[str, Any], now: Optional[float] = None) -> bool:
        """The memory's kind has a lifetime and it was not recalled within it."""
        days = self.expire_days.get(meta.get("type") or "", 0)
        if not days:
            return False
        last = meta.get("last_accessed_at", meta.get("created_at"))
        try:
            return ((now or time.time()) - float(last)) > days * 86400
        except (TypeError, ValueError):
            return False

    def expire_old(self) -> int:
        """
        Marks as expired the memories whose kind has a lifetime (expire_days) and that were not
        recalled within it. They are kept, not deleted. Returns how many were marked.
        """
        kinds = [k for k, d in self.expire_days.items() if d]
        if not kinds:
            return 0
        try:
            records = self.db.get(where=self._type_filter(kinds))
        except Exception as e:
            func.debug(f"VectorMemory: could not list memories to expire: {e}")
            return 0
        now = time.time()
        ids, metas = [], []
        for memory_id, meta in records.items():
            if meta.get("status") in INACTIVE_STATUSES or not self._expired(meta, now):
                continue
            ids.append(memory_id)
            metas.append({**meta, "status": STATUS_EXPIRED, "expired_at": now})
        if ids:
            self.db.update_metadata(ids, metas)
            func.log(f"Memory: {len(ids)} old memor{'y' if len(ids) == 1 else 'ies'} expired.")
        return len(ids)

    def _touch(self, ids: List[str]) -> None:
        """Updates the last_accessed_at timestamp for a list of memory IDs."""
        try:
            current = self.db.get(ids=ids)
            now = time.time()
            self.db.update_metadata(list(current), [{**m, "last_accessed_at": now} for m in current.values()])
        except Exception as e:
            func.debug(f"VectorMemory: could not update access time: {e}")

    @staticmethod
    def _type_filter(types: Optional[Iterable[str]]) -> Optional[Dict[str, Any]]:
        """Creates a ChromaDB filter dictionary based on a list of memory types."""
        types = [t for t in (types or []) if t]
        if not types:
            return None
        if len(types) == 1:
            return {"type": types[0]}
        return {"type": {"$in": list(types)}}

    def search(self, query: str, top_k: int = 5, types: Optional[Iterable[str]] = None,
               min_relevance: float = 0.0, touch: bool = True, include_superseded: bool = False,
               skip_stale: bool = False) -> List[Dict[str, Any]]:
        """
        Retrieves and ranks memories based on relevance, importance, and recency.

        :param query: Text used to search for relevant memories.
        :param top_k: The number of final, ranked memories to return.
        :param types: Only return memories of these types.
        :param min_relevance: Drop candidates whose semantic similarity is below this value.
        :param touch: Update last_accessed_at of the returned memories.
        :param include_superseded: Also return memories a newer one has superseded (and expired ones).
        :param skip_stale: Leave out memories whose files changed since they were written (otherwise
                           they come last-ish, with 'stale' naming the changed files).
        :return: Dicts with id, content, type, source, importance, created_at, relevance and score, best first.
        """
        if not query:
            return []

        query_vector = self.embedder.embed(query)
        results = self.db.query(vector=query_vector, top_k=top_k * 4, where=self._type_filter(types))

        ranked = []
        now = time.time()
        fingerprints: Dict[str, Optional[str]] = {}
        for res in results:
            meta = res.get('metadata') or {}
            relevance = res.get('score', 0.0)
            if relevance < min_relevance:
                continue
            if not include_superseded and (meta.get("status") in INACTIVE_STATUSES or self._expired(meta, now)):
                continue
            stale = changed_files(meta["files"], fingerprints) if meta.get("files") else []
            if stale and skip_stale:
                continue
            # A decision or preference is as current as when it was written: being recalled often
            # must not keep an old one ahead of the newer one that replaced or refined it.
            if meta.get("type") in DURABLE_KINDS:
                when = meta.get('created_at', meta.get('last_accessed_at', time.time()))
            else:
                when = meta.get('last_accessed_at', meta.get('created_at', time.time()))
            recency = self._calculate_recency_score(when)
            importance = float(meta.get('importance', 5)) / 10.0
            final_score = (
                self.recency_weight * recency +
                self.importance_weight * importance +
                self.relevance_weight * relevance
            ) - (STALE_PENALTY if stale else 0.0)
            ranked.append({
                "id": res.get("id"),
                "content": meta.get("content", ""),
                "type": meta.get("type", ""),
                "source": meta.get("source", ""),
                "importance": meta.get("importance", 5),
                "created_at": meta.get("created_at"),
                "status": meta.get("status", STATUS_ACTIVE),
                "stale": [os.path.basename(p) for p in stale],
                "relevance": round(relevance, 3),
                "score": round(final_score, 3),
                "_meta": meta,
            })

        ranked.sort(key=lambda x: x["score"], reverse=True)
        top = ranked[:top_k]

        if touch and top:
            now = time.time()
            try:
                ids = [r["id"] for r in top if r.get("id")]
                metas = [{**r["_meta"], "last_accessed_at": now} for r in top if r.get("id")]
                self.db.update_metadata(ids, metas)
            except Exception as e:
                func.debug(f"VectorMemory: could not update access time: {e}")

        for r in top:
            r.pop("_meta", None)
        return top

    def retrieve_memories(self, query: str, top_k: int = 5, types: Optional[Iterable[str]] = None,
                          min_relevance: float = 0.0) -> List[str]:
        """
        Same as search() but returns only the memory texts.

        :param query: The user query used to search for relevant memories.
        :param top_k: The number of final, ranked memories to return.
        :param types: Only return memories of these types.
        :param min_relevance: Drop candidates whose semantic similarity is below this value.
        :return: A list of the top K most relevant memory contents (strings).
        """
        return [r["content"] for r in self.search(query, top_k=top_k, types=types, min_relevance=min_relevance)]

    def trigger_reflection(self, lookback_k: int = 30) -> int:
        """
        Initiates the knowledge synthesis process. It retrieves recent memories and
        uses the LLM to distill them into high-level, permanent insights.

        :param lookback_k: The number of recent memories to pull for synthesis.
        :return: The number of insights stored.
        """
        if not self.llm:
            return 0

        recent = self.retrieve_memories("current context and recent interactions", top_k=lookback_k)

        if len(recent) < 5:
            return 0

        insights = self.llm.summarize_and_reflect(recent)
        stored = 0
        for insight in insights:
            # An insight that only repeats what is remembered is not stored again (it would come back
            # with more weight than the fact); a reflection never supersedes what the user stated.
            result = self.remember(insight, kind="reflection", source="SELF_REFLECTION", may_supersede=False)
            stored += 1 if result.get("stored") else 0

        self.new_memories = 0
        func.log(f"Reflection Complete: {stored} new insight(s) of {len(insights)}.")
        return stored

    @staticmethod
    def _calculate_recency_score(last_accessed_at: float, decay_factor: float = 0.99) -> float:
        """
        Calculates a score based on how long ago a memory was last accessed,
        using an exponential decay model.

        :param last_accessed_at: The Unix timestamp of the last access.
        :param decay_factor: The factor determining the rate of decay (closer to 1 means slower decay).
        :return: A recency score between 0 and 1.
        """
        hours = max(0.0, (time.time() - last_accessed_at) / 3600)
        return decay_factor ** hours