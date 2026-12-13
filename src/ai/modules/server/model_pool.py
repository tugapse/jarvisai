"""The models the Brain Server keeps loaded at the same time, and what uses each one.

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
    """
    Represents a single model loaded into the system, tracking its usage and leases.

    Attributes:
        key: The unique identifier for the model.
        llm: The actual loaded LLM engine instance.
        loaded_at: Timestamp when the model was loaded.
        last_activity: Timestamp of the last interaction with the model.
        leases: A list of ModelLease objects currently using this model.
        legacy_agent_runs: Count of agent runs that used the model without a formal lease.
    """

    key: str
    llm: Any
    loaded_at: float
    last_activity: float
    leases: List[Any] = field(default_factory=list)  # ModelLease objects (chat and agent)
    legacy_agent_runs: int = 0  # runs counted through BrainHub.agent_running (no lease)

    @property
    def generations(self) -> int:
        """
        Calculates the number of active chat generations holding a lease on this model.
        """
        return sum(1 for lease in self.leases if lease.kind == LEASE_CHAT)

    @property
    def agent_runs(self) -> int:
        """
        Calculates the total number of agent runs and knowledge builds using this model,
        including those with formal leases and legacy runs.
        """
        return sum(1 for lease in self.leases if lease.kind == LEASE_AGENT) + self.legacy_agent_runs

    @property
    def busy(self) -> bool:
        """
        Returns True if the model is currently in use by any lease or legacy run.
        """
        return bool(self.leases) or self.legacy_agent_runs > 0

    @property
    def clients(self) -> List[str]:
        """
        Returns a list of unique client identifiers associated with the model's leases,
        in the order they first appeared.
        """
        return list(dict.fromkeys(lease.client for lease in self.leases if lease.client))

    def idle_seconds(self, now: float) -> float:
        """
        Calculates how many seconds have passed since the model's last activity.

        Args:
            now: The current time timestamp.

        Returns:
            The duration in seconds since last activity, guaranteed to be non-negative.
        """
        return max(0.0, now - self.last_activity)

    def generation_slot(self) -> Optional[Any]:
        """
        Retrieves the engine's GenerationSlot object if it exists and is relevant.

        Returns:
            The GenerationSlot object if it has a 'running' attribute, otherwise None.
        """
        slot = getattr(self.llm, "generation_slot", None) if self.llm is not None else None
        return slot if slot is not None and hasattr(slot, "running") else None

    def slot_usage(self) -> Optional[Dict[str, int]]:
        """
        Determines the current generation and queued usage when the engine runs one generation at a time.

        Returns:
            A dictionary {"generating": count, "queued": count} if the model has a generation slot,
            otherwise None. Queued counts every open chat that is not currently generating.
        """
        slot = self.generation_slot()
        if slot is None:
            return None
        generations = self.generations
        generating = min(int(slot.running), generations) if generations else int(slot.running)
        return {"generating": generating, "queued": max(0, generations - generating)}


class ModelPool:
    """
    Manages the collection of loaded models, maintaining them in Least Recently Used (LRU) order.

    This pool acts as a registry for loaded models, allowing efficient lookup and eviction
    based on usage patterns.
    """

    def __init__(self):
        self._models: "OrderedDict[str, LoadedModel]" = OrderedDict()

    def __len__(self) -> int:
        """
        Returns the total number of models currently loaded in the pool.
        """
        return len(self._models)

    def __contains__(self, key: str) -> bool:
        """
        Checks if a model with the given key is present in the pool.

        Args:
            key: The key of the model to check for.

        Returns:
            True if the key exists, False otherwise.
        """
        return key in self._models

    def __iter__(self) -> Iterator[LoadedModel]:
        """
        Iterates over the loaded models in Least Recently Used (LRU) order.

        Yields:
            LoadedModel instances starting from the oldest/least used.
        """
        return iter(list(self._models.values()))

    def get(self, key: Optional[str]) -> Optional[LoadedModel]:
        """
        Retrieves a model by its key, or returns None if the key is None or not found.

        Args:
            key: The key of the model to retrieve, or None to get the most recently used model.

        Returns:
            The LoadedModel instance, or None.
        """
        return self._models.get(key) if key else None

    def keys(self) -> List[str]:
        """
        Returns a list of all model keys, ordered from Most Recently Used (MRU) to Least Recently Used (LRU).
        """
        return list(reversed(self._models.keys()))

    def add(self, model: LoadedModel) -> None:
        """
        Adds a new model to the pool or updates an existing one, ensuring it is marked as MRU.

        Args:
            model: The LoadedModel instance to add.
        """
        self._models[model.key] = model
        self._models.move_to_end(model.key)

    def remove(self, key: str) -> Optional[LoadedModel]:
        """
        Removes a model from the pool by its key.

        Args:
            key: The key of the model to remove.

        Returns:
            The removed LoadedModel instance, or None if the key was not found.
        """
        return self._models.pop(key, None)

    def touch(self, key: str, now: float) -> None:
        """
        Marks a specific model as recently used (MRU).

        Args:
            key: The key of the model to update.
            now: The current time timestamp used to update last_activity.
        """
        model = self._models.get(key)
        if model is not None:
            model.last_activity = now
            self._models.move_to_end(key)

    @property
    def mru(self) -> Optional[LoadedModel]:
        """
        Returns the Most Recently Used (MRU) model in the pool, or None if the pool is empty.
        """
        return next(reversed(self._models.values()), None) if self._models else None

    @property
    def busy(self) -> bool:
        """
        Checks if any model currently loaded in the pool is actively in use.

        Returns:
            True if at least one model is busy, False otherwise.
        """
        return any(model.busy for model in self._models.values())

    def idle_lru(self, exclude=()) -> Optional[LoadedModel]:
        """
        Finds the Least Recently Used (LRU) model that is currently idle (not busy) and not in the exclusion list.

        Args:
            exclude: A tuple of model keys to ignore during the search.

        Returns:
            The idle, LRU model, or None if none is found.
        """
        return next((m for m in self._models.values() if not m.busy and m.key not in exclude), None)

    def busy_lru(self, exclude=()) -> Optional[LoadedModel]:
        """
        Finds the Least Recently Used (LRU) model that is currently busy and not in the exclusion list.

        Args:
            exclude: A tuple of model keys to ignore during the search.

        Returns:
            The busy, LRU model, or None if none is found.
        """
        return next((m for m in self._models.values() if m.busy and m.key not in exclude), None)

    def find_llm(self, llm: Any) -> Optional[LoadedModel]:
        """
        Searches the pool to find the LoadedModel instance associated with a specific LLM engine instance.

        Args:
            llm: The LLM engine instance to search for (by identity).

        Returns:
            The LoadedModel instance, or None if no match is found.
        """
        return next((m for m in self._models.values() if m.llm is llm), None) if llm is not None else None


def parse_max_models(value: Any, default: int) -> Optional[int]:
    """
    Parses configuration values intended for SERVER_MAX_LOADED_MODELS into a non-negative integer.

    It handles None, empty strings, booleans, floats (checking for integer status),
    integers, and strings that represent digits (with optional signs).

    Args:
        value: The raw configuration value.
        default: The value to return if parsing fails or the value is None/empty.

    Returns:
        An Optional[int] representing the maximum number of models, or None if the
        value is present but not a valid whole number representation.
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
    Attempts to free up memory resources held by unloaded engines.

    This function performs a garbage collection sweep and, if PyTorch is available and
    CUDA is active, it explicitly calls torch.cuda.empty_cache() to clear the CUDA cache.
    """
    gc.collect()
    torch = sys.modules.get("torch")
    try:
        if torch is not None and torch.cuda.is_available():
            torch.cuda.empty_cache()
    except Exception:
        pass