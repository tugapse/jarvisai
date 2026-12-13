"""Who holds an engine's generation slot and who waits for it.

An engine that runs one generation at a time (llama.cpp behind one lock) wraps that lock with
``GenerationSlot.hold``: the slot then knows how many generations run and how many wait, and
tells its listeners on every change. The Brain Server shows this in ``ai ps``
("busy: 1 generating, 3 queued") instead of counting every open request as busy.
"""

import threading
from contextlib import contextmanager
from typing import Callable, List


class GenerationSlot:
    """
    Manages the state of a generation slot, tracking how many generations are
    currently running and how many are waiting for the slot to become free.

    It notifies registered listeners whenever the running or waiting counts change.
    """
    def __init__(self):
        """
        Initializes the GenerationSlot with zero running and waiting counts.
        """
        self._counts_lock = threading.Lock()
        self.running = 0
        self.waiting = 0
        self._listeners: List[Callable[[], None]] = []

    def subscribe(self, listener: Callable[[], None]) -> None:
        """
        Registers a listener function to be called whenever the slot's state changes.

        Args:
            listener: A callable function that accepts no arguments.
        """
        if listener not in self._listeners:
            self._listeners.append(listener)

    def unsubscribe(self, listener: Callable[[], None]) -> None:
        """
        Removes a previously registered listener function.

        Args:
            listener: The callable function to remove.
        """
        if listener in self._listeners:
            self._listeners.remove(listener)

    def _change(self, running: int = 0, waiting: int = 0) -> None:
        """
        Updates the internal running and waiting counts and notifies all subscribers.

        Args:
            running: The change in the running count (e.g., 1 for start, -1 for end).
            waiting: The change in the waiting count (e.g., 1 for queueing, -1 for acquisition).
        """
        with self._counts_lock:
            self.running = max(0, self.running + running)
            self.waiting = max(0, self.waiting + waiting)
        for listener in list(self._listeners):
            try:
                listener()
            except Exception:
                pass  # a display listener must never break a generation

    @contextmanager
    def hold(self, lock):
        """
        Acquires the provided lock for the duration of one generation, tracking the state.

        The slot increments the waiting count before attempting to acquire the lock,
        and decrements the waiting count and increments the running count upon successful acquisition.

        Args:
            lock: The threading.Lock object that controls access to the generation resource.

        Yields:
            None, while the lock is held.
        """
        self._change(waiting=1)
        try:
            lock.acquire()
        except BaseException:
            self._change(waiting=-1)
            raise
        self._change(waiting=-1, running=1)
        try:
            yield
        finally:
            lock.release()
            self._change(running=-1)