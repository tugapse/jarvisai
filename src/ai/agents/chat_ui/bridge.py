"""
Thread bridge between the orchestrator (worker thread) and the chat UI (asyncio loop).

Committed output goes through ``write`` (the full-screen transcript, or a print
routed above the live area by ``patch_stdout`` in inline mode). Live state changes only mutate
``LiveState`` and invalidate the application. Permission requests block the
worker thread on a future resolved by the UI.
"""

import asyncio
import concurrent.futures
import sys
import time
from typing import Any, Callable, Dict, Optional

from ai.agents.agent_io import AgentEvent, AgentEventType, AgentIO, PERMISSION_NO
from ai.agents.chat_ui.renderer import LiveState, TranscriptFormatter, summarize_params
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    return LocaleService.get_instance().get(f"agents.chat_ui.bridge.{key}", **kwargs)


class ChatIO(AgentIO):
    """AgentIO implementation used by the interactive chat UI."""

    # A USER-targeted question ends the turn; the next chat message is the reply.
    blocking_user_input = False

    def __init__(
        self,
        state: LiveState,
        write: Callable[[str], None],
        invalidate: Callable[[], None],
        permission_handler: Optional[Callable[[str, Dict[str, Any]], "asyncio.Future"]] = None,
        loop: Optional[asyncio.AbstractEventLoop] = None,
    ):
        """
        Args:
            state: Shared live state rendered by the UI.
            write: Prints committed (ANSI) output.
            invalidate: Requests a UI redraw (must be thread-safe).
            permission_handler: Coroutine function ``(tool, params) -> 'y'|'n'|'a'`` run on the UI loop.
            loop: The UI event loop.
        """
        self.state = state
        self.write = write
        self.invalidate = invalidate
        self.permission_handler = permission_handler
        self.loop = loop
        self._pending_permission: Optional[concurrent.futures.Future] = None
        self.formatter = TranscriptFormatter()
        # Gets every event as a dict (the web run event shape), for the server link.
        self.mirror: Optional[Callable[[dict], None]] = None
        self.last_answer = ""  # text of the latest answer (not narration), shown again on exit

    # ---------------------------------------------------------------- events

    def emit(self, event: AgentEvent) -> None:
        state = self.state
        t = event.type
        if self.mirror is not None:
            self.mirror({"type": getattr(t, "value", str(t)), "agent": event.agent, "text": event.text,
                         "data": event.data or {}})

        if t == AgentEventType.STATUS:
            state.agent = event.agent or state.agent
            state.task = event.text
            state.iteration = event.data.get("iteration", state.iteration)
            state.max_iterations = event.data.get("max_iterations", state.max_iterations)
            pressure = event.data.get("context_pressure")
            if pressure is not None:
                state.context_pressure = pressure
        elif t == AgentEventType.LLM_REQUEST:
            state.agent = event.agent or state.agent
            state.tokens = 0
            state.turn_steps += 1
            state.phase = "thinking"
            state.tool = ""
        elif t == AgentEventType.TOOL_CALL:
            tool = event.data.get("tool", "?")
            args = summarize_params(tool, event.data.get("params", {}) or {})
            state.phase = f"running {tool}"
            state.tool = f"{tool}({args})" if args else tool
        elif t == AgentEventType.TOOL_RESULT:
            state.tool = ""
        elif t == AgentEventType.MESSAGE and not event.data.get("narration") and (event.text or "").strip():
            self.last_answer = event.text

        if t == AgentEventType.STATUS:
            text = self.formatter.status(event.agent or state.agent, event.text, event.data.get("phase", "")) if event.data.get("fresh") else None
        else:
            text = self.formatter.feed(event)
        if text is not None:
            self.write(text)
        self.invalidate()

    def flush(self) -> None:
        """Prints a tool call still waiting for its result (e.g. the turn was interrupted)."""
        self.state.tool = ""
        text = self.formatter.flush()
        if text is not None:
            self.write(text)

    def on_token(self, token: str) -> None:
        """Per-token callback from the LLM connector."""
        if self.mirror is not None:
            self.mirror({"type": "token", "text": str(token)})
        self.state.tokens += 1
        self.state.turn_tokens += 1
        self.invalidate()

    # ---------------------------------------------------------------- permission

    def request_permission(self, tool: str, params: Dict[str, Any]) -> str:
        if self.permission_handler is None or self.loop is None or self.state.cancelling:
            return PERMISSION_NO
        self.state.phase = _t("status.waiting_for_permission")
        self.state.tool = ""
        self._drain_output()
        future = asyncio.run_coroutine_threadsafe(self.permission_handler(tool, params), self.loop)
        self._pending_permission = future
        try:
            return future.result()
        except (concurrent.futures.CancelledError, Exception):
            return PERMISSION_NO
        finally:
            self._pending_permission = None
            self.state.phase = "working"

    @staticmethod
    def _drain_output() -> None:
        """
        Makes sure everything already printed (status, message) is on screen before
        the permission box shows. Under patch_stdout, writes are batched by a
        background thread that flushes every ``sleep_between_writes`` seconds.
        """
        stdout = sys.stdout
        try:
            stdout.flush()
        except Exception:
            return
        delay = getattr(stdout, "sleep_between_writes", None)
        if delay:
            time.sleep(delay + 0.1)

    def cancel_pending(self) -> None:
        """Unblocks a worker waiting on a permission answer (treated as a denial)."""
        future = self._pending_permission
        if future is not None and not future.done():
            future.cancel()

    def request_user_input(self, agent: str, prompt: str) -> str:
        # Never called: blocking_user_input is False.
        return ""
