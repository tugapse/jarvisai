"""KnowledgeStore: the agent's structural knowledge of a code base.

It loads three kinds of sources (see sources.py):
- component JSON (``extract-knowledge`` contract, schema.py): summaries, symbols, dependency edges;
- symbol JSON (``extract-symbols`` contract, schema.py): a description of every class/method/function,
  merged into the component's symbol nodes and searchable one by one;
- Markdown docs (docs_loader.py): heading sections for semantic search, linked to components.

Everything lives in memory (graph + lexical index). When the vector engine is installed, a
ChromaDB collection per source adds semantic search; it is synced incrementally in a
background thread, and lexical search is used until it is ready (or when it is unavailable).
"""

import hashlib
import json
import math
import os
import re
import threading
import time
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

import ai.functions as func
from ai.modules.knowledge.docs_loader import DocChunk, parse_markdown
from ai.modules.knowledge.graph import KnowledgeGraph
from ai.modules.knowledge.schema import (
    ComponentDoc, GraphEdge, GraphNode, Symbol, code_first, file_key, looks_like_component, looks_like_symbols,
    parse_component, parse_symbols, path_key, relative_key,
)
from ai.modules.knowledge.sources import SourceSpec
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    """Translates a localized string key."""
    return LocaleService.get_instance().get(f"modules.knowledge.store.{key}", **kwargs)


SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build"}
STRUCTURAL = "defines"
RRF_K = 60
# Symbol fields copied to the graph node and returned by find_symbol (when not empty).
SYMBOL_DETAILS = ("description", "params", "returns", "raises", "side_effects", "calls", "docstring_drift")
VECTOR_CANDIDATES = 40


# --------------------------------------------------------------------------- records

@dataclass
class Component:
    """Represents a structural component extracted from a source file (e.g., a module or class definition)."""
    key: str
    source_id: str
    source_path: str
    doc_path: str
    name: str
    type: str
    summary: str
    nodes: List[GraphNode]
    edges: List[GraphEdge]
    env_vars: List[str]
    ext_deps: List[str]
    side_effects: bool
    content_hash: str


@dataclass
class DocRecord:
    """Represents a document loaded from Markdown, containing structured chunks."""
    key: str
    source_id: str
    rel_path: str
    title: str
    chunks: List[DocChunk]
    links: List[str]
    source_file_key: Optional[str]
    content_hash: str

    @property
    def headings(self) -> List[str]:
        """Returns a list of unique headings found in the document chunks, in order of appearance."""
        seen, out = set(), []
        for c in self.chunks:
            if c.heading not in seen:
                seen.add(c.heading)
                out.append(c.heading)
        return out


@dataclass
class SymbolSet:
    """The symbol reference of one source file (extract-symbols output)."""
    key: str             # file_key of the source file
    source_id: str
    source_path: str
    symbols: List[Symbol]
    content_hash: str


def symbol_text(sym: Symbol, source_path: str) -> str:
    """Generates the searchable text representation for a single symbol."""
    kind = f" ({sym.label})" if sym.label else ""
    return f"{sym.name}{kind} in {source_path}\n{sym.signature}\n{sym.description}".strip()


def first_sentence(text: str, size: int = 160) -> str:
    """Extracts the first complete sentence from a text, truncating if necessary."""
    text = " ".join((text or "").split())
    m = re.match(r"(.+?[.!?])(\s|$)", text)
    out = m.group(1) if m else text
    return out if len(out) <= size else out[:size - 3].rstrip() + "..."


@dataclass
class Item:
    """One searchable unit: a component summary or a doc chunk."""
    id: str
    source_id: str
    kind: str            # component | doc_section | symbol
    key: str             # component key or doc key
    text: str
    heading: str = ""
    content_hash: str = ""


@dataclass
class SourceState:
    """Holds the complete state of knowledge extracted from a single source."""
    spec: SourceSpec
    components: Dict[str, Component] = field(default_factory=dict)
    docs: Dict[str, DocRecord] = field(default_factory=dict)
    symbols: Dict[str, SymbolSet] = field(default_factory=dict)
    errors: List[str] = field(default_factory=list)
    # Names without extension shared by several files (card.component for .ts and .html): those
    # components are keyed by their full name (file_key) instead.
    clashes: Set[str] = field(default_factory=set)
    loaded_at: float = 0.0
    vector_ready: bool = False

    def items(self) -> List[Item]:
        """Generates a list of all searchable Item objects from the current state."""
        out: List[Item] = []
        for c in self.components.values():
            symbols = ", ".join(n.name for n in c.nodes if n.name)[:600]
            text = f"{c.name} ({c.type}) {c.source_path}\n{c.summary}\nDefines: {symbols}"
            out.append(Item(id=f"c::{c.key}", source_id=c.source_id, kind="component", key=c.key,
                            text=text, content_hash=c.content_hash))
        for d in self.docs.values():
            for i, ch in enumerate(d.chunks):
                text = f"{d.title} - {ch.heading}\n{ch.text}"
                out.append(Item(id=f"d::{d.key}::{i}", source_id=d.source_id, kind="doc_section", key=d.key,
                                text=text, heading=ch.heading, content_hash=_hash(text)))
        for ss in self.symbols.values():
            for sym in ss.symbols:
                text = symbol_text(sym, ss.source_path)
                out.append(Item(id=f"s::{ss.key}::{sym.name}", source_id=ss.source_id, kind="symbol", key=ss.key,
                                text=text, heading=sym.name, content_hash=_hash(text)))
        return out


def _hash(text: str) -> str:
    """Computes the SHA1 hash of a given string."""
    return hashlib.sha1(text.encode("utf-8", "ignore")).hexdigest()


# --------------------------------------------------------------------------- lexical search

_TOKEN_RE = re.compile(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+|\d+")
_STOP = {
    "the", "and", "for", "with", "this", "that", "from", "into", "are", "its", "is", "of", "to", "in", "on",
    "a", "an", "or", "by", "as", "be", "it", "at", "how", "what", "where", "which", "does", "do", "who",
    "um", "uma", "de", "da", "do", "das", "dos", "que", "onde", "como", "para", "em", "no", "na", "os", "as",
}


def _stem(word: str) -> str:
    """Very light plural folding ('invoices' -> 'invoice', 'classes' -> 'class')."""
    if len(word) > 4 and word.endswith("es") and word[-3] in "sxz":
        return word[:-2]
    if len(word) > 3 and word.endswith("s") and not word.endswith(("ss", "us", "is")):
        return word[:-1]
    return word


def tokenize(text: str) -> List[str]:
    """
    Tokenizes text into lower-case words. Splits camelCase and snake_case identifiers into individual words.
    """
    tokens: List[str] = []
    for raw in re.findall(r"[A-Za-z0-9_]+", text or ""):
        low = raw.lower()
        parts = [p.lower() for piece in raw.split("_") for p in _TOKEN_RE.findall(piece)]
        if len(parts) > 1 and len(low) > 2:
            tokens.append(low.replace("_", ""))
        for p in parts or [low]:
            if len(p) > 1 and p not in _STOP:
                tokens.append(_stem(p))
    return tokens


class LexicalIndex:
    """Small BM25 index over item texts for keyword searching."""

    def __init__(self, k1: float = 1.4, b: float = 0.75):
        """
        Initializes the LexicalIndex with BM25 parameters.

        Args:
            k1: The k1 parameter for BM25.
            b: The b parameter for BM25.
        """
        self.k1, self.b = k1, b
        self.items: List[Item] = []
        self._tf: List[Counter] = []
        self._len: List[int] = []
        self._df: Counter = Counter()
        self._avg = 1.0

    def build(self, items: List[Item]) -> None:
        """
        Builds the index structures (Term Frequency, Document Frequency, Average Length)
        from a list of Item objects.

        Args:
            items: The list of Item objects to index.
        """
        self.items = items
        self._tf = [Counter(tokenize(it.text)) for it in items]
        self._len = [sum(tf.values()) for tf in self._tf]
        self._df = Counter()
        for tf in self._tf:
            self._df.update(tf.keys())
        self._avg = (sum(self._len) / len(self._len)) if self._len else 1.0

    def search(self, query: str, allowed: Optional[Set[str]] = None, limit: int = 50) -> List[Tuple[int, float]]:
        """
        Searches the index using the BM25 algorithm.

        Args:
            query: The search string.
            allowed: Optional set of source IDs to restrict the search to.
            limit: The maximum number of results to return.

        Returns:
            A list of tuples containing (item_index, score), sorted by score descending.
        """
        terms = set(tokenize(query))
        if not terms or not self.items:
            return []
        n = len(self.items)
        scores: List[Tuple[int, float]] = []
        for i, tf in enumerate(self._tf):
            if allowed is not None and self.items[i].source_id not in allowed:
                continue
            s = 0.0
            for t in terms:
                f = tf.get(t)
                if not f:
                    continue
                idf = math.log(1 + (n - self._df[t] + 0.5) / (self._df[t] + 0.5))
                s += idf * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * self._len[i] / self._avg))
            if s > 0:
                scores.append((i, s))
        scores.sort(key=lambda x: x[1], reverse=True)
        return scores[:limit]


# --------------------------------------------------------------------------- vector search

class VectorIndex:
    """
    Manages the semantic search index (ChromaDB collection) for a single source.
    It handles incremental synchronization based on content hashes.
    """

    def __init__(self, db_path: str, spec: SourceSpec):
        """
        Initializes the VectorIndex, setting up the ChromaDB connection.

        Args:
            db_path: The directory path where ChromaDB collections are stored.
            spec: The SourceSpec defining the source.
        """
        from ai.modules.vector_memory.vector_memory import ChromaDBProvider, get_embedder
        name = "kb_" + hashlib.md5(f"{spec.id}|{spec.path}".encode()).hexdigest()[:20]
        self.db = ChromaDBProvider(path=db_path, collection_name=name)
        self.embedder = get_embedder()

    def sync(self, items: List[Item]) -> Tuple[int, int]:
        """
        Synchronizes the local items with the vector database.

        It deletes stale entries and upserts/updates items whose content hash has changed.

        Args:
            items: The current list of Item objects for this source.

        Returns:
            A tuple containing (number of items updated/added, number of items deleted).
        """
        existing = self.db.get()
        wanted = {it.id: it for it in items}
        stale = [i for i in existing if i not in wanted]
        todo = [it for it in items if existing.get(it.id, {}).get("hash") != it.content_hash]
        if stale:
            self.db.delete(ids=stale)
        for start in range(0, len(todo), 64):
            batch = todo[start:start + 64]
            vectors = self.embedder.embed_many([it.text for it in batch])
            self.db.upsert_many(
                ids=[it.id for it in batch],
                vectors=vectors,
                metadatas=[{"hash": it.content_hash, "kind": it.kind, "key": it.key} for it in batch],
            )
        return len(todo), len(stale)

    def query(self, vector: List[float], top_k: int) -> List[Tuple[str, float]]:
        """
        Queries the vector database with a given embedding vector.

        Args:
            vector: The embedding vector of the query.
            top_k: The number of nearest neighbors to retrieve.

        Returns:
            A list of tuples containing (item_id, score).
        """
        return [(r["id"], r["score"]) for r in self.db.query(vector, top_k)]


# --------------------------------------------------------------------------- store

class KnowledgeStore:
    """
    In-memory knowledge base over one or more sources (component JSON and/or Markdown docs).
    Thread-safe; all public methods accept ``sources`` (a list of source ids) to restrict visibility.
    """

    def __init__(self, db_path: Optional[str] = None, use_vectors: bool = False, background: bool = True):
        """
        Initializes the KnowledgeStore.

        Args:
            db_path: Directory for the ChromaDB collections (required when use_vectors is True).
            use_vectors: If True, semantic (embedding) indexes are built in addition to the lexical one.
            background: If True, vector indexes are synced in a background thread (False: synchronously, for tests).
        """
        from ai.tools.knowledge.tools import KnowledgeTools

        self.db_path = db_path
        self.use_vectors = bool(use_vectors and db_path)
        self.background = background
        self._lock = threading.RLock()
        self._sources: Dict[str, SourceState] = {}
        self._vectors: Dict[str, VectorIndex] = {}
        self._stale: Set[str] = set()
        self._stale_lock = threading.Lock()
        self.graph = KnowledgeGraph()
        self._components: Dict[str, Component] = {}
        self._names: Dict[str, str] = {}             # component key or shared bare name -> component key
        self._same_name: Dict[str, List[str]] = {}   # bare name -> keys of the files that share it
        self._docs_by_key: Dict[str, List[DocRecord]] = defaultdict(list)
        self._docs_by_component: Dict[str, List[DocRecord]] = defaultdict(list)
        self._doc_component: Dict[Tuple[str, str], Optional[str]] = {}
        self._symbols_by_component: Dict[str, List[Symbol]] = {}
        self._symbol_component: Dict[Tuple[str, str], str] = {}
        self._symbol_node: Dict[Tuple[str, str], str] = {}
        self._items: List[Item] = []
        self._item_by_id: Dict[str, Item] = {}
        self._lex = LexicalIndex()
        self.service = None  # KnowledgeService (set by KnowledgeModule): builds and registers knowledge
        self.tools = KnowledgeTools(self)

    # ------------------------------------------------------------------ sources

    def has_sources(self) -> bool:
        """Checks if any sources have been loaded into the store."""
        with self._lock:
            return bool(self._sources)

    def source_ids(self) -> List[str]:
        """Returns a list of all currently loaded source IDs."""
        with self._lock:
            return list(self._sources)

    def list_sources(self) -> List[Dict[str, Any]]:
        """
        Provides a summary list of all loaded sources, including counts of components, docs,
        and semantic index readiness.

        Returns:
            A list of dictionaries, each summarizing a source.
        """
        with self._lock:
            return [{
                "id": s.spec.id,
                "path": s.spec.path,
                "kind": s.spec.kind,
                "components": len(s.components),
                "docs": len(s.docs),
                "sections": sum(len(d.chunks) for d in s.docs.values()),
                "symbols": sum(len(ss.symbols) for ss in s.symbols.values()),
                "errors": len(s.errors),
                "semantic": s.vector_ready,
                "stale": len([k for k in self._stale if k in s.components]),
            } for s in self._sources.values()]

    def has_source_path(self, path: str) -> bool:
        """Checks if any loaded source corresponds to the given absolute path."""
        path = os.path.normpath(os.path.abspath(path))
        with self._lock:
            return any(s.spec.path == path for s in self._sources.values())

    def add_source(self, spec: SourceSpec, reload: bool = False) -> Dict[str, Any]:
        """
        Loads (or reloads) a source directory or file based on the provided SourceSpec.

        Args:
            spec: The SourceSpec defining the source ID, path, and kind.
            reload: If True, forces a reload even if the source exists.

        Returns:
            A summary dictionary for the loaded source.

        Raises:
            FileNotFoundError: If the specified path does not exist.
        """
        if not os.path.exists(spec.path):
            raise FileNotFoundError(_t("error.knowledge_source_not_found", path=spec.path))
        with self._lock:
            if spec.id in self._sources and not reload and self._sources[spec.id].spec.path == spec.path:
                return self._source_summary(self._sources[spec.id])

        state = SourceState(spec=spec)
        files = [spec.path] if os.path.isfile(spec.path) else self._walk(spec.path)
        root = os.path.dirname(spec.path) if os.path.isfile(spec.path) else spec.path
        for file_path in files:
            self._load_file(state, file_path, root)
        state.loaded_at = time.time()

        with self._lock:
            self._sources[spec.id] = state
            self._rebuild()
        self._schedule_vector_sync(spec.id)
        summary = self._source_summary(state)
        func.log(f"Knowledge: source '{spec.id}' loaded ({summary['components']} components, "
                 f"{summary['docs']} docs, {summary['errors']} skipped) from {spec.path}")
        return summary

    def ingest_documents(self, source_id: str, documents: Iterable[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Feeds documents directly (e.g., from a server API or tool output), merging them into ``source_id``.

        Each document must conform to one of the known contracts: component JSON, symbol JSON, or Markdown.

        Args:
            source_id: The ID of the source state to ingest into.
            documents: An iterable of document dictionaries.

        Returns:
            A summary dictionary of the changes made to the source.
        """
        with self._lock:
            state = self._sources.get(source_id)
            if state is None:
                state = SourceState(spec=SourceSpec(id=source_id, path=f"memory://{source_id}", kind="auto"))
            else:
                state = SourceState(spec=state.spec, components=dict(state.components), docs=dict(state.docs),
                                    symbols=dict(state.symbols), errors=list(state.errors), clashes=set(state.clashes))
        for i, doc in enumerate(documents or []):
            if not isinstance(doc, dict):
                state.errors.append(_t("error.document_not_object", i=i))
                continue
            if looks_like_component(doc):
                self._add_component(state, doc, origin=f"document {i}")
            elif looks_like_symbols(doc):
                self._add_symbols(state, doc, origin=f"document {i}")
            elif doc.get("content") is not None and doc.get("path"):
                self._add_doc(state, str(doc["content"]), path_key(doc["path"]), str(doc["path"]))
            else:
                state.errors.append(_t("error.document_type_mismatch", i=i))
        state.loaded_at = time.time()
        with self._lock:
            self._sources[source_id] = state
            self._rebuild()
        self._schedule_vector_sync(source_id)
        return self._source_summary(state)

    def remove_source(self, source_id: str) -> bool:
        """
        Removes a source entirely from the knowledge base and its vector index.

        Args:
            source_id: The ID of the source to remove.

        Returns:
            True if the source was found and removed, False otherwise.
        """
        with self._lock:
            if source_id not in self._sources:
                return False
            del self._sources[source_id]
            self._vectors.pop(source_id, None)
            self._rebuild()
            return True

    @staticmethod
    def _source_summary(state: SourceState) -> Dict[str, Any]:
        """Generates a summary dictionary for a given SourceState."""
        return {"id": state.spec.id, "components": len(state.components), "docs": len(state.docs),
                "symbols": sum(len(ss.symbols) for ss in state.symbols.values()), "errors": len(state.errors)}

    @staticmethod
    def _walk(root: str) -> List[str]:
        """
        Recursively walks a directory, collecting paths to JSON and Markdown files.

        Args:
            root: The starting directory path.

        Returns:
            A list of full file paths found.
        """
        out = []
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS and not d.startswith("."))
            for name in sorted(filenames):
                if name.lower().endswith((".json", ".md", ".markdown")):
                    out.append(os.path.join(dirpath, name))
        return out

    def _load_file(self, state: SourceState, file_path: str, root: str) -> None:
        """
        Loads content from a single file path and processes it based on the source kind.

        Args:
            state: The SourceState object to update.
            file_path: The absolute path of the file.
            root: The root directory of the source.
        """
        kind = state.spec.kind
        lower = file_path.lower()
        try:
            if lower.endswith(".json") and kind in ("auto", "knowledge", "symbols"):
                with open(file_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if looks_like_component(data) and kind != "symbols":
                    self._add_component(state, data, origin=file_path)
                elif looks_like_symbols(data) and kind != "knowledge":
                    self._add_symbols(state, data, origin=file_path)
                elif kind == "knowledge":
                    state.errors.append(_t("error.file_not_component", file_path=file_path))
                elif kind == "symbols":
                    state.errors.append(_t("error.file_not_symbol", file_path=file_path))
            elif lower.endswith((".md", ".markdown")) and kind in ("auto", "docs"):
                with open(file_path, "r", encoding="utf-8", errors="replace") as f:
                    text = f.read()
                self._add_doc(state, text, relative_key(file_path, root), os.path.relpath(file_path, root))
        except Exception as e:
            state.errors.append(f"{file_path}: {e}")
            func.debug(f"Knowledge: skipped {file_path}: {e}")

    def _add_component(self, state: SourceState, data: Dict[str, Any], origin: str) -> None:
        """Processes JSON data into a Component object and adds it to the state."""
        try:
            doc: ComponentDoc = parse_component(data)
        except Exception as e:
            state.errors.append(f"{origin}: {str(e).splitlines()[0]}")
            return
        c = doc.component
        key = self._component_key(state, c.source_path)
        if not key:
            state.errors.append(_t("error.empty_source_path", origin=origin))
            return
        state.components[key] = Component(
            key=key,
            source_id=state.spec.id,
            source_path=c.source_path.lstrip("/"),
            doc_path=c.doc_path.lstrip("/"),
            name=c.name or key.rsplit("/", 1)[-1],
            type=c.type or "module",
            summary=(doc.vector_memory.semantic_summary or "").strip(),
            nodes=list(doc.graph_nodes),
            edges=list(doc.graph_edges),
            env_vars=list(doc.metadata.environment_variables),
            ext_deps=list(doc.metadata.external_dependencies),
            side_effects=bool(doc.metadata.has_side_effects),
            content_hash=_hash(json.dumps(data, sort_keys=True, default=str)),
        )

    @staticmethod
    def _add_symbols(state: SourceState, data: Dict[str, Any], origin: str) -> None:
        """Processes JSON data into SymbolSet objects and adds them to the state."""
        try:
            doc = parse_symbols(data)
        except Exception as e:
            state.errors.append(f"{origin}: {str(e).splitlines()[0]}")
            return
        key = file_key(doc.source_path)
        if not key:
            state.errors.append(_t("error.empty_source_path", origin=origin))
            return
        seen, symbols = set(), []
        for sym in doc.symbols:
            if sym.name not in seen:   # the model sometimes repeats an entry
                seen.add(sym.name)
                symbols.append(sym)
        state.symbols[key] = SymbolSet(key=key, source_id=state.spec.id, source_path=key, symbols=symbols,
                                       content_hash=_hash(json.dumps(data, sort_keys=True, default=str)))

    @staticmethod
    def _component_key(state: SourceState, source_path: str) -> str:
        """
        Determines the canonical key for a component based on path conventions, handling name clashes.

        If a bare name (e.g., 'card.component') is shared across multiple files (e.g., .ts and .html),
        the first file encountered is keyed by the bare name, and subsequent files are keyed by their full file_key.

        Args:
            state: The current SourceState.
            source_path: The path of the component being processed.

        Returns:
            The unique key for the component.
        """
        base, full = path_key(source_path), file_key(source_path)
        if not base:
            return ""
        if base in state.clashes:
            return full
        existing = state.components.get(base)
        if existing is None or file_key(existing.source_path) == full:
            return base
        state.clashes.add(base)
        del state.components[base]
        existing.key = file_key(existing.source_path)
        state.components[existing.key] = existing
        return full

    @staticmethod
    def _add_doc(state: SourceState, text: str, key: str, rel_path: str) -> None:
        """Processes raw Markdown text into a DocRecord and adds it to the state."""
        if not key:
            return
        parsed = parse_markdown(text, doc_key=key)
        if not parsed.chunks:
            return
        state.docs[key] = DocRecord(
            key=key, source_id=state.spec.id, rel_path=rel_path.replace("\\", "/"), title=parsed.title,
            chunks=parsed.chunks, links=parsed.links, source_file_key=parsed.source_file_key,
            content_hash=_hash(text),
        )

    # ------------------------------------------------------------------ indexes

    def _rebuild(self) -> None:
        """
        Rebuilds all internal knowledge structures: the KnowledgeGraph, lexical index,
        and internal mapping dictionaries, based on the current state of all sources.
        (Must be called while holding the lock).
        """
        graph = KnowledgeGraph()
        components: Dict[str, Component] = {}
        for state in self._sources.values():
            for key, comp in state.components.items():
                components.setdefault(key, comp)
        # A bare name shared by several files (card.component) still finds one: code first.
        same_name: Dict[str, List[str]] = defaultdict(list)
        for key, comp in components.items():
            base = path_key(comp.source_path)
            if base != key:
                same_name[base].append(key)
        for keys in same_name.values():
            keys.sort(key=code_first)
        names = {base: keys[0] for base, keys in same_name.items() if base not in components}
        names.update({k: k for k in components})

        for key, comp in components.items():
            graph.add_node(key, kind="component", name=comp.name, type=comp.type, path=comp.source_path,
                           source=comp.source_id)
            for n in comp.nodes:
                name = n.name or n.id.split("#", 1)[-1]
                if not name:
                    continue
                sid = f"{key}#{name}"
                graph.add_node(sid, kind="symbol", name=name, label=n.label, signature=n.signature, component=key)
                graph.add_relation(key, STRUCTURAL, sid)
            for e in comp.edges:
                full = file_key(e.target)
                target = names.get(full) or names.get(path_key(full)) or path_key(full)
                if target and target != key:
                    graph.add_relation(key, (e.relation or "depends_on").lower(), target)

        # Symbol references: one node per symbol under its component (a node the component JSON
        # already made gets the details). Files without a component get their own node.
        symbols_by_component: Dict[str, List[Symbol]] = defaultdict(list)
        symbol_component: Dict[Tuple[str, str], str] = {}
        symbol_node: Dict[Tuple[str, str], str] = {}   # (owner, symbol name) -> graph node id
        for state in self._sources.values():
            for skey, ss in state.symbols.items():
                comp_key = names.get(skey) or names.get(path_key(skey))
                owner = comp_key or f"file:{skey}"
                symbol_component[(state.spec.id, skey)] = owner
                if owner in symbols_by_component:
                    continue   # first source wins, like components
                if not comp_key:
                    graph.add_node(owner, kind="file", name=skey.rsplit("/", 1)[-1], path=ss.source_path,
                                   source=ss.source_id)
                symbols_by_component[owner] = ss.symbols
                for sym in ss.symbols:
                    sid = f"{owner}#{sym.name}"
                    symbol_node[(owner, sym.name)] = sid
                    fields = {k: getattr(sym, k) for k in ("label", "signature", "parent") + SYMBOL_DETAILS
                              if getattr(sym, k)}
                    graph.add_node(sid, kind="symbol", name=sym.name, component=owner, **fields)
                    graph.add_relation(owner, STRUCTURAL, sid)

        docs_by_key: Dict[str, List[DocRecord]] = defaultdict(list)
        docs_by_component: Dict[str, List[DocRecord]] = defaultdict(list)
        doc_component: Dict[Tuple[str, str], Optional[str]] = {}
        for state in self._sources.values():
            for dkey, doc in state.docs.items():
                comp_key = self._match(dkey, names) or (
                    self._match(doc.source_file_key, names) if doc.source_file_key else None)
                doc_component[(state.spec.id, dkey)] = comp_key
                docs_by_key[dkey].append(doc)
                if comp_key:
                    docs_by_component[comp_key].append(doc)
                else:
                    graph.add_node(dkey, kind="doc", name=doc.title, path=doc.rel_path, source=doc.source_id)

        def node_for(k: str) -> str:
            return self._match(k, names) or path_key(k)

        for state in self._sources.values():
            for dkey, doc in state.docs.items():
                src = doc_component.get((state.spec.id, dkey)) or dkey
                for link in doc.links:
                    dst = node_for(link)
                    if dst != src:
                        graph.add_relation(src, "references", dst)

        items: List[Item] = []
        for state in self._sources.values():
            items.extend(state.items())

        self.graph = graph
        self._components = components
        self._names = names
        self._same_name = dict(same_name)
        self._docs_by_key = docs_by_key
        self._docs_by_component = docs_by_component
        self._doc_component = doc_component
        self._symbols_by_component = dict(symbols_by_component)
        self._symbol_component = symbol_component
        self._symbol_node = symbol_node
        self._items = items
        self._item_by_id = {it.id + "@" + it.source_id: it for it in items}
        self._lex.build(items)

    @staticmethod
    def _match(key: Optional[str], names: Dict[str, str]) -> Optional[str]:
        """
        Attempts to resolve a key (path or bare name) to a canonical component key.

        It prioritizes matching the full key, then the path-only key, and finally
        checks for partial matches based on name structure.

        Args:
            key: The key to resolve.
            names: The dictionary mapping bare/path names to canonical keys.

        Returns:
            The canonical key if found, otherwise None.
        """
        if not key:
            return None
        for k in dict.fromkeys((key, path_key(key))):
            if k in names:
                return names[k]
            best = None
            for name in names:
                if k.endswith("/" + name) or name.endswith("/" + k):
                    if best is None or len(name) > len(best):
                        best = name
            if best is not None:
                return names[best]
        return None

    def _schedule_vector_sync(self, source_id: str) -> None:
        """Schedules the vector index synchronization, either in a background thread or synchronously."""
        if not self.use_vectors:
            return
        if self.background:
            threading.Thread(target=self._vector_sync, args=(source_id,), name=f"kb-sync-{source_id}",
                             daemon=True).start()
        else:
            self._vector_sync(source_id)

    def _vector_sync(self, source_id: str) -> None:
        """
        Performs the actual synchronization of the vector index for a given source ID.
        """
        with self._lock:
            state = self._sources.get(source_id)
            if state is None:
                return
            state.vector_ready = False
            items = state.items()
            spec = state.spec
        try:
            index = self._vectors.get(source_id) or VectorIndex(self.db_path, spec)
            added, removed = index.sync(items)
            with self._lock:
                if self._sources.get(source_id) is state:
                    self._vectors[source_id] = index
                    state.vector_ready = True
            func.log(f"Knowledge: semantic index for '{source_id}' ready ({added} embedded, {removed} removed).")
        except ImportError as e:
            func.log(f"Knowledge: semantic search unavailable ({e}); using keyword search.", level="WARN")
            self.use_vectors = False
        except Exception as e:
            func.error(_t("error.semantic_index_failed", source_id=source_id, e=e))

    # ------------------------------------------------------------------ lookups

    def _allowed(self, sources: Optional[Iterable[str]]) -> Optional[Set[str]]:
        """Returns the set of allowed source IDs, or None if no restriction is applied."""
        return None if sources is None else set(sources)

    def _visible_components(self, allowed: Optional[Set[str]]) -> Dict[str, Component]:
        """Filters components based on the allowed source IDs."""
        if allowed is None:
            return self._components
        return {k: c for k, c in self._components.items() if c.source_id in allowed}

    def _visible_docs(self, docs: List[DocRecord], allowed: Optional[Set[str]]) -> List[DocRecord]:
        """Filters documents based on the allowed source IDs."""
        return [d for d in docs if allowed is None or d.source_id in allowed]

    def resolve_key(self, path: str, sources: Optional[Iterable[str]] = None) -> Optional[str]:
        """
        Maps a user/agent path (e.g., 'src/ai/agents/memory_manager.py', '@ROOT/...', 'memory_manager')
        to the canonical key of a known component or doc.

        Args:
            path: The input path string.
            sources: Optional list of source IDs to restrict the search.

        Returns:
            The canonical key string, or None if no match is found.
        """
        full = file_key(path)
        if not full:
            return None
        allowed = self._allowed(sources)
        with self._lock:
            visible = self._visible_components(allowed)
            names = {k: v for k, v in self._names.items() if v in visible}
            for k, docs in self._docs_by_key.items():
                if self._visible_docs(docs, allowed):
                    names.setdefault(k, k)
            # Full name first ('card.component.html'), then without the extension.
            for q in dict.fromkeys((full, path_key(full))):
                if q in names:
                    return names[q]
                suffix = [k for k in names if q.endswith("/" + k)]
                if suffix:
                    return names[max(suffix, key=len)]
                tail = sorted((k for k in names if k.endswith("/" + q)), key=len)
                if tail:
                    return names[tail[0]]
            return None

    def _component_view(self, comp: Component) -> Dict[str, Any]:
        """Generates a basic view dictionary for a Component object."""
        return {"path": comp.source_path, "name": comp.name, "type": comp.type, "source": comp.source_id,
                "stale": comp.key in self._stale}

    def _display(self, key: str) -> str:
        """Retrieves the human-readable path associated with a canonical key."""
        comp = self._components.get(key)
        if comp:
            return comp.source_path
        node = self.graph.get_node(key) or {}
        return node.get("path") or key

    def _symbol_cards(self, key: str) -> List[Dict[str, Any]]:
        """
        Generates a list of summary cards for all symbols defined within a component.

        Args:
            key: The canonical key of the component.

        Returns:
            A list of symbol summary dictionaries.
        """
        out = []
        for sid in self.graph.get_neighbors(key, STRUCTURAL):
            attrs = self.graph.get_node(sid) or {}
            if not attrs.get("name"):
                continue
            card = {"name": attrs["name"], "kind": attrs.get("label", ""), "signature": attrs.get("signature", "")}
            if attrs.get("description"):
                card["description"] = first_sentence(attrs["description"])
            out.append(card)
        return out

    def get_component(self, path: str, sources: Optional[Iterable[str]] = None) -> Optional[Dict[str, Any]]:
        """
        Retrieves the full knowledge record for a component or document identified by a path.

        If the path resolves to a document, it returns document details; otherwise, it returns
        the full component structure including symbols and dependencies.

        Args:
            path: The path to resolve.
            sources: Optional list of source IDs to restrict visibility.

        Returns:
            A dictionary containing the full knowledge record, or None if not found.
        """
        key = self.resolve_key(path, sources)
        if not key:
            return None
        allowed = self._allowed(sources)
        with self._lock:
            comp = self._visible_components(allowed).get(key)
            docs = self._visible_docs(self._docs_by_component.get(key, []) or self._docs_by_key.get(key, []), allowed)
            if comp is None:
                if not docs:
                    return None
                d = docs[0]
                return {"path": d.rel_path, "kind": "doc", "title": d.title, "sections": d.headings,
                        "references": [self._display(k) for k in self.graph.get_neighbors(key, "references")],
                        "referenced_by": [self._display(k) for k in self.graph.get_incoming(key, "references")]}
            view = self._component_view(comp)
            view.update({
                "summary": comp.summary,
                "symbols": self._symbol_cards(key),
                "uses": sorted({self._display(d) for r, d in self.graph.edges_out(key) if r != STRUCTURAL}),
                "used_by": sorted({self._display(s) for r, s in self.graph.edges_in(key) if r != STRUCTURAL}),
                "environment_variables": comp.env_vars,
                "external_dependencies": comp.ext_deps,
                "has_side_effects": comp.side_effects,
            })
            if docs:
                view["doc"] = {"path": docs[0].rel_path, "sections": docs[0].headings}
            siblings = [self._display(k) for k in self._same_name.get(path_key(comp.source_path), []) if k != key]
            if siblings:
                view["same_name"] = siblings
            if view["stale"]:
                view["note"] = "This file was modified in this session; the knowledge may be outdated."
            return view

    def find_symbol(self, name: str, sources: Optional[Iterable[str]] = None, limit: int = 10) -> List[Dict[str, Any]]:
        """
        Searches for a specific symbol (class, function, method) across all indexed sources.

        The search prioritizes exact matches, then case-insensitive/partial matches.

        Args:
            name: The name of the symbol to find.
            sources: Optional list of source IDs to restrict the search.
            limit: The maximum number of results to return.

        Returns:
            A list of dictionaries, each describing a found symbol.
        """
        name = (name or "").strip()
        if not name:
            return []
        short = name.rsplit(".", 1)[-1]
        allowed = self._allowed(sources)
        with self._lock:
            visible = self._visible_components(allowed)
            exact, loose = [], []
            for nid, attrs in self.graph.nodes().items():
                if attrs.get("kind") != "symbol":
                    continue
                owner = attrs.get("component")
                if owner in visible:
                    path = visible[owner].source_path
                else:
                    node = self.graph.get_node(owner) or {}
                    if node.get("kind") != "file" or (allowed is not None and node.get("source") not in allowed):
                        continue
                    path = node.get("path", "")
                sym = attrs.get("name", "")
                entry = {"symbol": sym, "kind": attrs.get("label", ""), "signature": attrs.get("signature", ""),
                         "path": path}
                entry.update({k: attrs[k] for k in SYMBOL_DETAILS if attrs.get(k)})
                if sym == name or sym == short or sym.endswith("." + short):
                    exact.append(entry)
                elif short.lower() in sym.lower():
                    loose.append(entry)
            return (exact + loose)[:limit]

    def neighbors(self, path: str, direction: str = "both", relation: Optional[str] = None,
                  sources: Optional[Iterable[str]] = None) -> Optional[Dict[str, Any]]:
        """
        Retrieves graph neighbors (dependencies or dependents) for a given component or document.

        Args:
            path: The path to resolve the key for.
            direction: 'out' (uses), 'in' (used_by), or 'both'.
            relation: Optional specific relation type to filter by (e.g., 'depends_on').
            sources: Optional list of source IDs to restrict visibility.

        Returns:
            A dictionary containing 'uses' and/or 'used_by' lists, or None if the key is not found.
        """
        key = self.resolve_key(path, sources)
        if not key:
            return None
        rel = relation.lower() if relation else None
        keep = (lambda r: r == rel) if rel else (lambda r: r != STRUCTURAL)
        with self._lock:
            out: Dict[str, Any] = {"path": self._display(key)}
            if direction in ("out", "both"):
                out["uses"] = [{"relation": r, "path": self._display(d)} for r, d in self.graph.edges_out(key) if keep(r)]
            if direction in ("in", "both"):
                out["used_by"] = [{"relation": r, "path": self._display(s)} for r, s in self.graph.edges_in(key) if keep(r)]
            return out

    def read_doc(self, path: str, section: Optional[str] = None, sources: Optional[Iterable[str]] = None,
                 max_chars: int = 4000) -> Optional[Dict[str, Any]]:
        """
        Reads documentation for a component, either providing an overview or the text of a specific section.

        Args:
            path: The path to resolve the key for.
            section: The heading of the section to retrieve. If None, returns an overview.
            sources: Optional list of source IDs to restrict visibility.
            max_chars: The maximum number of characters to return for the section text.

        Returns:
            A dictionary containing path, title, sections, and either 'overview' or 'text'.
        """
        key = self.resolve_key(path, sources)
        if not key:
            return None
        allowed = self._allowed(sources)
        with self._lock:
            docs = self._visible_docs(self._docs_by_component.get(key, []) or self._docs_by_key.get(key, []), allowed)
            if not docs:
                return None
            doc = docs[0]
            if not section:
                first = doc.chunks[0].text if doc.chunks else ""
                return {"path": doc.rel_path, "title": doc.title, "sections": doc.headings,
                        "overview": first[:1200]}
            wanted = section.strip().lower()
            parts = [c for c in doc.chunks if wanted in c.heading.lower()]
            if not parts:
                return {"path": doc.rel_path, "title": doc.title, "sections": doc.headings,
                        "error": f"No section matching '{section}'."}
            text, heading = "", parts[0].heading
            for c in parts:
                if c.heading != heading:
                    break
                text += (" " if text else "") + c.text
            return {"path": doc.rel_path, "section": heading, "text": text[:max_chars],
                    "truncated": len(text) > max_chars}

    def mark_stale(self, path: str) -> bool:
        """
        Flags a component as possibly outdated because its source file was modified by the agent.

        Args:
            path: The path to the component.

        Returns:
            True if the component was successfully flagged as stale, False otherwise.
        """
        key = self.resolve_key(path)
        if not key:
            return False
        with self._stale_lock:
            self._stale.add(key)
        return True

    def clear_stale(self, path: str) -> bool:
        """
        Removes the outdated flag from a component, indicating its knowledge has been regenerated.

        Args:
            path: The path to the component.

        Returns:
            True if the component was found and its stale flag was removed, False otherwise.
        """
        key = self.resolve_key(path)
        if not key:
            return False
        with self._stale_lock:
            found = key in self._stale
            self._stale.discard(key)
        return found

    def stale_keys(self) -> List[str]:
        """Returns a sorted list of all keys currently marked as stale."""
        with self._stale_lock:
            return sorted(self._stale)

    def is_stale(self, key: str) -> bool:
        """Checks if a specific component key is marked as stale."""
        return key in self._stale

    # ------------------------------------------------------------------ search

    def _vector_hits(self, query: str, allowed: Optional[Set[str]]) -> List[Item]:
        """
        Queries all available vector indexes for the given query embedding and aggregates results.

        Args:
            query: The text query to embed and search against.
            allowed: Optional set of source IDs to restrict the search.

        Returns:
            A list of Item objects sorted by semantic relevance score.
        """
        with self._lock:
            ready = [(sid, idx) for sid, idx in self._vectors.items()
                     if self._sources.get(sid) and self._sources[sid].vector_ready and (allowed is None or sid in allowed)]
        if not ready:
            return []
        try:
            vector = ready[0][1].embedder.embed(query)
        except Exception as e:
            func.debug(f"Knowledge: query embedding failed: {e}")
            return []
        hits: List[Tuple[float, Item]] = []
        for sid, idx in ready:
            try:
                for item_id, score in idx.query(vector, VECTOR_CANDIDATES):
                    it = self._item_by_id.get(item_id + "@" + sid)
                    if it:
                        hits.append((score, it))
            except Exception as e:
                func.debug(f"Knowledge: vector query on '{sid}' failed: {e}")
        hits.sort(key=lambda x: x[0], reverse=True)
        return [it for _, it in hits]

    def _group_key(self, it: Item) -> str:
        """Determines the canonical key (component, file, or doc) associated with an Item."""
        if it.kind == "component":
            return it.key
        if it.kind == "symbol":
            return self._symbol_component.get((it.source_id, it.key)) or f"file:{it.key}"
        return self._doc_component.get((it.source_id, it.key)) or f"doc:{it.key}"

    @staticmethod
    def _snippet(text: str, query: str, size: int = 240) -> str:
        """
        Generates a short, context-aware snippet from the text based on query term locations.

        Args:
            text: The source text.
            query: The search query.
            size: The desired length of the snippet.

        Returns:
            A formatted snippet string.
        """
        terms = [t for t in tokenize(query) if len(t) > 2]
        low = text.lower()
        pos = min([p for p in (low.find(t) for t in terms) if p >= 0], default=0)
        start = max(0, pos - size // 3)
        snippet = text[start:start + size].strip()
        return ("..." if start > 0 else "") + snippet + ("..." if start + size < len(text) else "")

    def search(self, query: str, top_k: int = 5, sources: Optional[Iterable[str]] = None) -> List[Dict[str, Any]]:
        """
        Performs a hybrid search combining keyword (BM25) and semantic (Vector) retrieval.

        Results are fused using Reciprocal Rank Fusion (RRF) and then grouped by the
        containing component/file/document, providing a holistic view of the best matches.

        Args:
            query: The search query string.
            top_k: The maximum number of top-level groups to return.
            sources: Optional list of source IDs to restrict the search.

        Returns:
            A list of dictionaries, each representing a top-ranked knowledge unit.
        """
        if not query or not query.strip():
            return []
        allowed = self._allowed(sources)
        with self._lock:
            lex = [self._lex.items[i] for i, _ in self._lex.search(query, allowed)]
        vec = self._vector_hits(query, allowed)

        fused: Dict[str, float] = defaultdict(float)
        by_id: Dict[str, Item] = {}
        for ranking in (lex, vec):
            for rank, it in enumerate(ranking):
                uid = it.id + "@" + it.source_id
                fused[uid] += 1.0 / (RRF_K + rank + 1)
                by_id[uid] = it
        if not fused:
            return []

        groups: Dict[str, Dict[str, Any]] = {}
        with self._lock:
            for uid, score in sorted(fused.items(), key=lambda x: x[1], reverse=True):
                it = by_id[uid]
                gk = self._group_key(it)
                g = groups.get(gk)
                if g is None:
                    g = groups[gk] = {"score": score, "sections": [], "symbols": [], "_extra": 0.0}
                    comp = self._components.get(gk)
                    if comp and (allowed is None or comp.source_id in allowed):
                        g.update({"path": comp.source_path, "kind": "component", "name": comp.name,
                                  "type": comp.type, "summary": comp.summary, "source": comp.source_id,
                                  "stale": comp.key in self._stale})
                    elif it.kind == "symbol":
                        g.update({"path": it.key, "kind": "file", "name": it.key.rsplit("/", 1)[-1],
                                  "type": "file", "summary": "", "source": it.source_id,
                                  "stale": path_key(it.key) in self._stale})
                    else:
                        docs = self._docs_by_key.get(it.key, [])
                        doc = next((d for d in docs if d.source_id == it.source_id), docs[0] if docs else None)
                        g.update({"path": doc.rel_path if doc else it.key, "kind": "doc",
                                  "name": doc.title if doc else it.key, "type": "doc",
                                  "summary": (doc.chunks[0].text[:300] if doc and doc.chunks else ""),
                                  "source": it.source_id, "stale": False})
                elif not g["_extra"]:
                    g["_extra"] = score * 0.3  # one corroborating hit counts; many weak ones do not
                if it.kind == "doc_section" and len(g["sections"]) < 2 and \
                        all(s["heading"] != it.heading for s in g["sections"]):
                    g["sections"].append({"heading": it.heading, "snippet": self._snippet(it.text.split("\n", 1)[-1], query)})
                elif it.kind == "symbol" and len(g["symbols"]) < 3:
                    attrs = self.graph.get_node(self._symbol_node.get((gk, it.heading), "")) or {}
                    sym = {"name": it.heading, "kind": attrs.get("label", "")}
                    desc = attrs.get("description") or it.text.split("\n", 2)[-1]
                    if desc:
                        sym["description"] = first_sentence(desc, 200)
                    g["symbols"].append(sym)

        ranked = sorted(groups.values(), key=lambda g: g["score"] + g["_extra"], reverse=True)[:max(1, top_k)]
        top = ranked[0]["score"] + ranked[0]["_extra"] if ranked else 1.0
        for g in ranked:
            g["score"] = round((g["score"] + g.pop("_extra")) / top, 3)
            if not g["symbols"]:
                del g["symbols"]
        return ranked

    def stats(self) -> Dict[str, Any]:
        """Returns a dictionary containing current statistics about the knowledge base contents."""
        with self._lock:
            return {"sources": len(self._sources), "components": len(self._components),
                    "docs": sum(len(v) for v in self._docs_by_key.values()),
                    "symbols": sum(len(v) for v in self._symbols_by_component.values()), "items": len(self._items),
                    "graph": repr(self.graph)}