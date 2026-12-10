"""
Progress and time left for runs over many files (``ai knowledge build``, ``ai localize``).

What each finished file shows, with fixed meanings:

- the file's time: what the model took for it, plus the time spent waiting before it (e.g. for a
  slot on a busy server) when that wait is noticeable;
- elapsed: the wall time since the run started;
- left: one estimate, elapsed / files finished * files left. It averages model time and waits
  alike, so it settles as the run goes.
"""

import time
from dataclasses import dataclass
from typing import Callable, Optional

from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    return LocaleService.get_instance().get(f"services.progress_eta.{key}", **kwargs)


WAIT_SHOWN_FROM = 5.0      # seconds of waiting worth showing next to a file's time


@dataclass
class Step:
    seconds: float          # the model's time for this file
    waited: float           # wall time before it that the model time doesn't explain
    elapsed: float          # since the run started
    done: int
    total: int
    left: Optional[float]   # seconds, None before the first file


class Progress:
    def __init__(self, total: int, clock: Optional[Callable[[], float]] = None):
        self.total = max(0, int(total or 0))
        self.clock = clock or time.time
        self.started = self.last = self.clock()
        self.done = 0

    def finish(self, seconds: float) -> Step:
        """Records a finished file (done or failed) and its model time."""
        now = self.clock()
        seconds = max(0.0, float(seconds or 0))
        waited = max(0.0, (now - self.last) - seconds)
        self.last = now
        self.done += 1
        elapsed = now - self.started
        left = max(0, self.total - self.done)
        return Step(seconds, waited, elapsed, self.done, self.total, elapsed / self.done * left)


def duration(seconds: float) -> str:
    """12s, 4m05s, 1h20m."""
    seconds = int(round(max(0.0, seconds)))
    if seconds < 60:
        return f"{seconds}s"
    if seconds < 3600:
        return f"{seconds // 60}m{seconds % 60:02d}s"
    return f"{seconds // 3600}h{seconds % 3600 // 60:02d}m"


def render(step: Optional[Step]) -> str:
    """The time part of a finished file's line: '12.3s · elapsed 4m05s · ~6m10s left'."""
    if step is None:
        return ""
    text = f"{step.seconds:.1f}s"
    if step.waited >= WAIT_SHOWN_FROM:
        text += " " + _t("status.waited", time=duration(step.waited))
    text += " · " + _t("status.elapsed", time=duration(step.elapsed))
    if step.left and step.left >= 1:
        text += " · " + _t("status.left", time=duration(step.left))
    return text


def render_left(step: Optional[Step]) -> str:
    """Just the time left, for one-line activity texts (``ai ps``)."""
    if step is None or not step.left or step.left < 1:
        return ""
    return _t("status.left", time=duration(step.left))
