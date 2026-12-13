"""Progress and time left for runs over many files (``ai knowledge build``, ``ai localize``).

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
    """
    Retrieves a localized string using a provided key.

    Args:
        key: The localization key to look up.
        **kwargs: Additional keyword arguments to pass to the localization service.

    Returns:
        The translated string.
    """
    return LocaleService.get_instance().get(f"services.progress_eta.{key}", **kwargs)


WAIT_SHOWN_FROM = 5.0      # seconds of waiting worth showing next to a file's time


@dataclass
class Step:
    """
    Represents the metrics for a single completed processing step (file).

    Attributes:
        seconds: The model's processing time for this file.
        waited: The wall time spent waiting before processing, not accounted for in model time.
        elapsed: The total wall time elapsed since the entire run began.
        done: The count of files successfully processed up to this point.
        total: The total number of files expected in the run.
        left: An estimate of the remaining time in seconds; None until the first file is done.
    """
    seconds: float          # the model's time for this file
    waited: float           # wall time before it that the model time doesn't explain
    elapsed: float          # since the run started
    done: int
    total: int
    left: Optional[float]   # seconds, None before the first file


class Progress:
    """
    Manages the state and tracking of a multi-step processing run.

    This class tracks the total number of items, the start time, and updates metrics
    as each item is processed.

    Attributes:
        total: The total number of items expected in the run.
        clock: The function used to retrieve the current time (defaults to time.time).
        started: The time the run began.
        last: The time the last step finished.
        done: The current count of completed steps.
    """
    def __init__(self, total: int, clock: Optional[Callable[[], float]] = None):
        """
        Initializes the progress tracker.

        Args:
            total: The total number of items to process.
            clock: An optional callable function to get the current time.
        """
        self.total = max(0, int(total or 0))
        self.clock = clock or time.time
        self.started = self.last = self.clock()
        self.done = 0

    def finish(self, seconds: float) -> Step:
        """
        Records the completion of one file, calculating all relevant metrics.

        Args:
            seconds: The time the model took to process this file.

        Returns:
            A Step object containing the detailed metrics for the finished file.
        """
        now = self.clock()
        seconds = max(0.0, float(seconds or 0))
        waited = max(0.0, (now - self.last) - seconds)
        self.last = now
        self.done += 1
        elapsed = now - self.started
        left = max(0, self.total - self.done)
        return Step(seconds, waited, elapsed, self.done, self.total, elapsed / self.done * left)


def duration(seconds: float) -> str:
    """
    Converts a duration in seconds into a human-readable string format (e.g., "12s", "4m05s", "1h20m").

    Args:
        seconds: The duration in seconds.

    Returns:
        A formatted string representing the duration.
    """
    seconds = int(round(max(0.0, seconds)))
    if seconds < 60:
        return f"{seconds}s"
    if seconds < 3600:
        return f"{seconds // 60}m{seconds % 60:02d}s"
    return f"{seconds // 3600}h{seconds % 3600 // 60:02d}m"


def render(step: Optional[Step]) -> str:
    """
    Generates the full status line string for a finished file.

    This includes the file's time, any significant waiting time, elapsed time, and estimated time left.

    Args:
        step: The Step object containing the metrics to render.

    Returns:
        A formatted string representing the progress line, or an empty string if no step is provided.
    """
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
    """
    Generates only the time left string for concise status displays (e.g., in a single-line activity view).

    Args:
        step: The Step object containing the metrics to render.

    Returns:
        A formatted string showing only the time remaining, or an empty string if the estimate is unavailable or negligible.
    """
    if step is None or not step.left or step.left < 1:
        return ""
    return _t("status.left", time=duration(step.left))