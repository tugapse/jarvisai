"""
The models the Brain Server keeps loaded at the same time, and what uses each one.

Pure bookkeeping: no locks, no engines. BrainHub owns the lock, decides what to load and
unload, and calls into this module to record it. Models are kept in use order: the least
recently used first, so the eviction candidate is always the first idle one.
"""

import gc
import sys
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Any, Dict, Iterator, List, Optional

ON_BUSY_WAIT = "wait"    # queue the swap until the current work finishes
ON_BUSY_FAIL = "fail"    # refuse the swap (ModelBusyError)
ON_BUSY_FORCE = "force"  # cancel the current work, then swap: only on an explicit user request
ON_BUSY_POLICIES = (ON_BUSY_WAIT, ON_BUSY_FAIL, ON_BUSY_FORCE)

LEASE_CHAT = "chat"    # one chat generation
LEASE_AGENT = "agent"  # one agent run or knowledge build: holds the model for its whole run


@dataclass(eq=False)
class LoadedModel:
    """One loaded chat model and the work that uses it now."""

    key: str
    llm: Any
    loaded_at: float
    last_activity: float
    leases: List[Any] = field(default_factory=list)  # ModelLease objects (chat and agent)
    legacy_agent_runs: int = 0  # runs counted through BrainHub.agent_running (no lease)

    @property
    def generations(self) -> int:
        """Chat generations holding a lease on this model."""
        return sum(1 for lease in self.leases if lease.kind == LEASE_CHAT)

    @property
    def agent_runs(self) -> int:
        """Agent runs and knowledge builds using this model."""
        return sum(1 for lease in self.leases if lease.kind == LEASE_AGENT) + self.legacy_agent_runs

    @property
    def busy(self) -> bool:
        return bool(self.leases) or self.legacy_agent_runs > 0

    @property
    def clients(self) -> List[str]:
        """Who the leases work for, in order, without repeats."""
        return list(dict.fromkeys(lease.client for lease in self.leases if lease.client))

    def idle_seconds(self, now: float) -> float:
        return max(0.0, now - self.last_activity)

    def generation_slot(self):
        """The engine's GenerationSlot, or None (an engine that doesn't run one at a time)."""
        slot = getattr(self.llm, "generation_slot", None) if self.llm is not None else None
        return slot if slot is not None and hasattr(slot, "running") else None

    def slot_usage(self) -> Optional[Dict[str, int]]:
        """
        ``{generating, queued}`` when the engine runs one generation at a time, else None.
        Queued counts every open chat that is not generating yet.
        """
        slot = self.generation_slot()
        if slot is None:
            return None
        generations = self.generations
        generating = min(int(slot.running), generations) if generations else int(slot.running)
        return {"generating": generating, "queued": max(0, generations - generating)}


class ModelPool:
    """The loaded models, least recently used first."""

    def __init__(self):
        self._models: "OrderedDict[str, LoadedModel]" = OrderedDict()

    def __len__(self) -> int:
        return len(self._models)

    def __contains__(self, key: str) -> bool:
        return key in self._models

    def __iter__(self) -> Iterator[LoadedModel]:
        """Least recently used first."""
        return iter(list(self._models.values()))

    def get(self, key: Optional[str]) -> Optional[LoadedModel]:
        return self._models.get(key) if key else None

    def keys(self) -> List[str]:
        """Most recently used first: the order clients and ``ai ps`` show."""
        return list(reversed(self._models.keys()))

    def add(self, model: LoadedModel) -> None:
        self._models[model.key] = model
        self._models.move_to_end(model.key)

    def remove(self, key: str) -> Optional[LoadedModel]:
        return self._models.pop(key, None)

    def touch(self, key: str, now: float) -> None:
        """Marks ``key`` as just used: it becomes the most recently used."""
        model = self._models.get(key)
        if model is not None:
            model.last_activity = now
            self._models.move_to_end(key)

    @property
    def mru(self) -> Optional[LoadedModel]:
        """The most recently used model, or None when the pool is empty."""
        return next(reversed(self._models.values()), None) if self._models else None

    @property
    def busy(self) -> bool:
        return any(model.busy for model in self._models.values())

    def idle_lru(self, exclude=()) -> Optional[LoadedModel]:
        """The least recently used model nothing uses now, or None."""
        return next((m for m in self._models.values() if not m.busy and m.key not in exclude), None)

    def busy_lru(self, exclude=()) -> Optional[LoadedModel]:
        """The least recently used model in use now, or None."""
        return next((m for m in self._models.values() if m.busy and m.key not in exclude), None)

    def find_llm(self, llm: Any) -> Optional[LoadedModel]:
        """The model whose engine instance is ``llm`` (by identity), or None."""
        return next((m for m in self._models.values() if m.llm is llm), None) if llm is not None else None


def parse_max_models(value: Any, default: int) -> Optional[int]:
    """
    SERVER_MAX_LOADED_MODELS as an int >= 0 (0 = no fixed limit), ``default`` when unset,
    or None when the value is not a whole number (the caller reports it and uses the default).
    """
    if value is None or value == "" or isinstance(value, bool):
        return default
    if isinstance(value, float):
        if not value.is_integer():
            return None
        value = int(value)
    if isinstance(value, int):
        return max(0, value)
    if isinstance(value, str):
        text = value.strip()
        if text.lstrip("+-").isdigit():
            return max(0, int(text))
        return None
    return default  # not a setting value at all (e.g. a test double)


def release_memory() -> None:
    """
    Frees what an unloaded engine left behind, so the next load sees the memory as free:
    a garbage collection, and the CUDA cache when torch is already in use (never imports it).
    """
    gc.collect()
    torch = sys.modules.get("torch")
    try:
        if torch is not None and torch.cuda.is_available():
            torch.cuda.empty_cache()
    except Exception:
        pass
