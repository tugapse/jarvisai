"""Thread bridge between the orchestrator (worker thread) and the chat UI (asyncio loop).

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
    """
    Retrieves a localized string using the provided key and optional keyword arguments.

    Args:
        key: The localization key to look up.
        **kwargs: Arguments to format into the string.

    Returns:
        The translated string.
    """
    return LocaleService.get_instance().get(f"agents.chat_ui.bridge.{key}", **kwargs)


class ChatIO(AgentIO):
    """
    AgentIO implementation used by the interactive chat UI.

    This class bridges communication between the worker thread (orchestrator)
    and the asynchronous UI loop, managing state updates, output rendering,
    and handling interactive permission requests.
    """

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
        Initializes the ChatIO bridge.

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
        """
        Processes an incoming AgentEvent, updates the shared state, writes output, and invalidates the UI.

        Args:
            event: The AgentEvent received from the orchestrator.
        """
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
        """
        Prints a tool call still waiting for its result (e.g. the turn was interrupted).

        This ensures that any pending tool call information is displayed before the thread
        might terminate or pause.
        """
        self.state.tool = ""
        text = self.formatter.flush()
        if text is not None:
            self.write(text)

    def on_token(self, token: str) -> None:
        """
        Handles the receipt of a single token from the LLM connector.

        This updates the token count in the state and triggers a UI redraw.

        Args:
            token: The string token received from the LLM.
        """
        if self.mirror is not None:
            self.mirror({"type": "token", "text": str(token)})
        self.state.tokens += 1
        self.state.turn_tokens += 1
        self.invalidate()

    # ---------------------------------------------------------------- permission

    def request_permission(self, tool: str, params: Dict[str, Any]) -> str:
        """
        Requests user permission for a tool call from the UI loop.

        This method blocks the worker thread until the UI loop resolves the permission request.

        Args:
            tool: The name of the tool being called.
            params: The parameters for the tool.

        Returns:
            A string indicating the permission result ('y', 'n', or 'a').
        """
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
        Ensures that all previously printed output is displayed on the screen before
        the permission prompt appears.

        If stdout is patched, it waits briefly to allow the background flushing thread
        to process buffered writes.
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
        """
        Cancels any pending permission request, effectively treating it as a denial.

        This unblocks the worker thread waiting on the permission future.
        """
        future = self._pending_permission
        if future is not None and not future.done():
            future.cancel()

    def request_user_input(self, agent: str, prompt: str) -> str:
        """
        Requests user input.

        Note: This method is currently unimplemented/unused as blocking_user_input is False.

        Args:
            agent: The agent requesting input.
            prompt: The prompt text to display to the user.

        Returns:
            An empty string as the input is not handled in this implementation.
        """
        # Never called: blocking_user_input is False.
        return ""