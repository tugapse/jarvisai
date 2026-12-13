"""ContextEnricher: puts a small, budgeted slice of project knowledge and long-term memory into
each agent payload, so the agent starts from what is already known instead of re-exploring.

The heavy lifting stays in tools (search_knowledge, get_component, read_doc, query_memory);
this only adds short pointers, recomputed when the task or the touched files change.
"""

import os
import threading
from typing import Any, Dict, Iterable, List, Optional, Tuple

import ai.functions as func
from ai.modules.knowledge.project_paths import display_path

FILE_TOOLS_READ = ("read_file", "read_files", "grep_file")
FILE_TOOLS_WRITE = ("write_file", "patch_file", "delete_file")
PRIORITY_MEMORY_TYPES = ("decision", "user_preference")


def _short(text: str, size: int) -> str:
    """Truncates text to a specified size, ensuring it ends with '...' if truncated."""
    text = " ".join((text or "").split())
    return text if len(text) <= size else text[:size - 3].rstrip() + "..."


def _first_sentence(text: str, size: int = 180) -> str:
    """Extracts the first complete sentence from text, or truncates if too long."""
    text = " ".join((text or "").split())
    cut = text.find(". ")
    if 0 < cut < size:
        return text[:cut + 1]
    return _short(text, size)


def paths_from_params(params: Dict[str, Any]) -> List[str]:
    """
    Extracts all file paths mentioned in a tool call's parameters dictionary.

    Args:
        params: The dictionary containing tool parameters.

    Returns:
        A list of unique, stripped file paths found in common path keys.
    """
    out: List[str] = []
    for key in ("path", "filepath", "file", "paths", "files"):
        val = (params or {}).get(key)
        if isinstance(val, str) and val.strip():
            out.append(val.strip())
        elif isinstance(val, (list, tuple)):
            out.extend(str(v).strip() for v in val if isinstance(v, str) and v.strip())
    return out


def touched_files(tool_results: Iterable[Dict[str, Any]], limit: int = 3) -> List[str]:
    """
    Identifies the most recent distinct files that were read or written by successful tool calls.

    Args:
        tool_results: An iterable of results from executed tools.
        limit: The maximum number of distinct files to return.

    Returns:
        A list of file paths, ordered from newest to oldest.
    """
    seen: List[str] = []
    for res in reversed(list(tool_results or [])):
        if res.get("tool") not in FILE_TOOLS_READ + FILE_TOOLS_WRITE:
            continue
        result = res.get("result")
        if isinstance(result, dict) and str(result.get("status", "SUCCESS")).upper() not in ("SUCCESS", "OK"):
            continue
        for p in paths_from_params(res.get("parameters") or {}):
            if p not in seen:
                seen.append(p)
            if len(seen) >= limit:
                return seen
    return seen


class ContextEnricher:
    """
    Manages the injection of relevant project knowledge and long-term memory snippets into
    an agent's payload before execution.

    This class caches results based on the agent, task, touched files, and staleness
    to avoid redundant lookups.
    """

    def __init__(self, knowledge: Any = None, ltm: Any = None, knowledge_top_k: int = 4,
                 max_chars: int = 1500, ltm_top_k: int = 4, ltm_min_relevance: float = 0.3):
        """
        Initializes the ContextEnricher with knowledge and memory stores.

        Args:
            knowledge: The KnowledgeStore instance to use for project context.
            ltm: The VectorMemory instance to use for long-term memory.
            knowledge_top_k: The maximum number of relevant components to include from knowledge.
            max_chars: The total character budget for all knowledge blocks combined.
            ltm_top_k: The maximum number of memories to include from long-term memory.
            ltm_min_relevance: The minimum similarity score required for a memory to be injected.
        """
        self.knowledge = knowledge
        self.ltm = ltm
        self.knowledge_top_k = max(0, int(knowledge_top_k))
        self.max_chars = max(200, int(max_chars))
        self.ltm_top_k = max(0, int(ltm_top_k))
        self.ltm_min_relevance = float(ltm_min_relevance)
        self._cache: Dict[Tuple, Dict[str, Any]] = {}
        self._lock = threading.Lock()

    @property
    def active(self) -> bool:
        """
        Checks if the enricher is configured to inject any context (knowledge or memory).

        Returns:
            True if knowledge or memory injection is active, False otherwise.
        """
        has_kb = bool(self.knowledge is not None and self.knowledge.has_sources() and self.knowledge_top_k)
        return has_kb or bool(self.ltm is not None and self.ltm_top_k)

    def enrich(self, payload: Dict[str, Any], agent: str, task: str, tool_results: Iterable[Dict[str, Any]] = (),
               allowed_sources: Optional[List[str]] = None) -> Dict[str, Any]:
        """
        Enriches the provided payload dictionary by adding relevant context blocks.

        This method updates the payload in place and returns the modified dictionary.

        Args:
            payload: The dictionary payload to be enriched.
            agent: The identifier for the agent performing the task.
            task: A description of the current task.
            tool_results: An iterable of results from recent tool executions.
            allowed_sources: An optional list of sources to restrict knowledge search to.

        Returns:
            The enriched payload dictionary.
        """
        task = (task or "").strip()
        if not task or not self.active:
            return payload
        files = touched_files(tool_results)
        stale = tuple(sorted(k for k in files if self.knowledge is not None and self._is_stale(k)))
        key = (agent, task, tuple(files), stale, tuple(allowed_sources) if allowed_sources is not None else None)
        with self._lock:
            blocks = self._cache.get(key)
        if blocks is None:
            blocks = {}
            try:
                blocks.update(self._knowledge_blocks(task, files, allowed_sources))
            except Exception as e:
                func.debug(f"ContextEnricher: knowledge lookup failed: {e}")
            try:
                memories = self._memory_block(task)
                if memories:
                    blocks["long_term_memory"] = memories
            except Exception as e:
                func.debug(f"ContextEnricher: memory lookup failed: {e}")
            with self._lock:
                if len(self._cache) > 64:
                    self._cache.clear()
                self._cache[key] = blocks
        payload.update(blocks)
        return payload

    def invalidate(self) -> None:
        """
        Clears the internal cache, forcing a recalculation of context on the next call.
        """
        with self._lock:
            self._cache.clear()

    # ------------------------------------------------------------------ blocks

    def _is_stale(self, path: str) -> bool:
        """
        Checks if a specific file path is marked as stale within the knowledge store.

        Args:
            path: The file path to check.

        Returns:
            True if the knowledge store indicates the file is stale, False otherwise.
        """
        key = self.knowledge.resolve_key(path)
        return bool(key and self.knowledge.is_stale(key))

    def _knowledge_blocks(self, task: str, files: List[str], allowed: Optional[List[str]]) -> Dict[str, Any]:
        """
        Generates the 'relevant_components' and 'related_to_touched_files' blocks based on task and file history.

        Args:
            task: The current task description.
            files: A list of files recently touched by the agent.
            allowed: Optional list of sources to restrict knowledge search.

        Returns:
            A dictionary containing 'relevant_components' and/or 'related_to_touched_files'.
        """
        kb = self.knowledge
        if kb is None or not kb.has_sources() or not self.knowledge_top_k:
            return {}
        budget = self.max_chars
        out: Dict[str, Any] = {}

        lines: List[str] = []
        for hit in kb.search(task, top_k=self.knowledge_top_k, sources=allowed):
            line = f"{display_path(hit['path'])} - {_first_sentence(hit.get('summary', ''))}"
            if hit.get("symbols"):
                line += f" [symbols: {', '.join(sym['name'] for sym in hit['symbols'])}]"
            if hit.get("sections"):
                line += f" [doc: {hit['sections'][0]['heading']}]"
            if hit.get("stale"):
                line += " (changed this session)"
            if len(line) > budget:
                break
            lines.append(line)
            budget -= len(line)
        if lines:
            out["relevant_components"] = lines

        related: List[str] = []
        for path in files:
            res = kb.neighbors(path, direction="both", sources=allowed)
            if not res:
                continue
            uses = [display_path(n["path"]) for n in res.get("uses", []) if n["relation"] != "references"][:5]
            used_by = [display_path(n["path"]) for n in res.get("used_by", []) if n["relation"] != "references"][:5]
            if not uses and not used_by:
                continue
            line = f"{display_path(res['path'])}: uses [{', '.join(uses)}]; used by [{', '.join(used_by)}]"
            line = _short(line, max(120, min(400, budget)))
            if len(line) > budget:
                break
            related.append(line)
            budget -= len(line)
        if related:
            out["related_to_touched_files"] = related
        return out

    def _memory_block(self, task: str) -> List[str]:
        """
        Generates the 'long_term_memory' block by querying the VectorMemory store.

        Args:
            task: The current task description used for memory retrieval.

        Returns:
            A list of formatted strings representing the most relevant memories.
        """
        if self.ltm is None or not self.ltm_top_k:
            return []
        try:
            # Memories about files that changed since are left out of the payload (query_memory still
            # finds them, marked as possibly outdated).
            hits = self.ltm.search(task, top_k=self.ltm_top_k * 2, min_relevance=self.ltm_min_relevance, skip_stale=True)
        except TypeError:
            hits = self.ltm.search(task, top_k=self.ltm_top_k * 2, min_relevance=self.ltm_min_relevance)
        hits.sort(key=lambda h: (h.get("type") in PRIORITY_MEMORY_TYPES, h.get("score", 0)), reverse=True)
        from ai.modules.vector_memory.vector_memory import memory_date
        lines = []
        for h in hits[:self.ltm_top_k]:
            label = h.get('type', 'memory')
            date = memory_date(h.get("created_at")) if h.get("created_at") else ""
            if date:
                label += f" · {date}"  # when two memories disagree, the newer one is current
            lines.append((f"[{h['project']}]" if h.get("project") else "") + f"[{label}] {_short(h.get('content', ''), 300)}")
        return lines