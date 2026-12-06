"""
Who holds an engine's generation slot and who waits for it.

An engine that runs one generation at a time (llama.cpp behind one lock) wraps that lock with
``GenerationSlot.hold``: the slot then knows how many generations run and how many wait, and
tells its listeners on every change. The Brain Server shows this in ``ai ps``
("busy: 1 generating, 3 queued") instead of counting every open request as busy.
"""

import threading
from contextlib import contextmanager
from typing import Callable, List


class GenerationSlot:
    def __init__(self):
        self._counts_lock = threading.Lock()
        self.running = 0
        self.waiting = 0
        self._listeners: List[Callable[[], None]] = []

    def subscribe(self, listener: Callable[[], None]) -> None:
        """Calls ``listener()`` (no arguments, any thread) after every change. Added once."""
        if listener not in self._listeners:
            self._listeners.append(listener)

    def unsubscribe(self, listener: Callable[[], None]) -> None:
        if listener in self._listeners:
            self._listeners.remove(listener)

    def _change(self, running: int = 0, waiting: int = 0) -> None:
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
        """Takes ``lock`` for one generation, counted as waiting until it is taken."""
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
