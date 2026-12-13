"""Interactive agent chat built on prompt_toolkit.

Full-screen layout (default on a terminal): the terminal switches to its alternate screen while
the chat runs and is restored as it was on exit. The header stays at the top, the input and the
status bar at the bottom, and the conversation scrolls in between (pgup/pgdn, mouse wheel):

    ╭─ ✻ JARVIS agent ─────────────────────────────╮
    │  model · pipeline · session · cwd     [robot]│                    <- header
    │  › what the bot says                         │
    ╰──────────────────────────────────────────────╯
    ...conversation (messages, tool calls)...                            <- transcript
    ✻ MASTER thinking… (12s · step 3/300)                                <- live area
    ╭──────────────────────────────────────────────╮
    │ > _                                          │                     <- input / approval panel
    ╰──────────────────────────────────────────────╯
     model · session · pipeline · ctx %          hints                   <- status bar

Inline layout (TUI_FULLSCREEN false, or no terminal; finished output scrolls into the normal
terminal scrollback):

    ...committed output (messages, tool calls) printed above...
    ✻ MASTER thinking… (12s · step 3/300 · 412 tok · esc to interrupt)   <- live area
      ⎿  current task / running tool
    ╭──────────────────────────────────────────────╮
    │ > _                                          │                     <- input
    ╰──────────────────────────────────────────────╯
     model · session · pipeline · ctx %          hints                   <- status bar

The orchestrator runs in a daemon worker thread; see ``bridge.ChatIO``.
"""

import asyncio
import os
import re
import threading
import time
import traceback
import uuid
from typing import Any, Dict, Iterable, List, Optional

from prompt_toolkit.application import Application
from prompt_toolkit.application.current import get_app_session
from prompt_toolkit.completion import Completer, Completion
from prompt_toolkit.document import Document
from prompt_toolkit.filters import Condition
from prompt_toolkit.formatted_text import ANSI
from prompt_toolkit.history import FileHistory, History, InMemoryHistory
from prompt_toolkit.key_binding import KeyBindings
from prompt_toolkit.layout import ConditionalContainer, FloatContainer, Float, HSplit, Layout, Window
from prompt_toolkit.layout.controls import FormattedTextControl
from prompt_toolkit.layout.dimension import Dimension
from prompt_toolkit.layout.menus import CompletionsMenu
from prompt_toolkit.patch_stdout import patch_stdout
from prompt_toolkit.styles import Style
from prompt_toolkit.widgets import Frame, TextArea

import ai.functions as func
from ai.agents.agent_io import PERMISSION_ALWAYS, PERMISSION_NO, PERMISSION_YES
from ai.agents.chat_ui.bridge import ChatIO
from ai.agents.chat_ui import renderer as R
from ai.agents.chat_ui.commands import COMMANDS, pipeline_shortcuts
from ai.agents.chat_ui.header import Header, HeaderStatus
from ai.agents.chat_ui.screen import KeepScreenOutput, alt_screen, capture_output, fullscreen_setting, is_interactive
from ai.agents.chat_ui.transcript import Transcript, TranscriptControl
from ai.chat.chat import PrefixCompleter
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    """Translates a key from the locale service."""
    return LocaleService.get_instance().get(f"agents.chat_ui.app.{key}", **kwargs)


MAX_ATTACHMENT_BYTES = 100_000
PERMISSION_GRACE_SECONDS = 0.4  # answers typed this soon after the panel opens are ignored
_MENTION_RE = re.compile(r"(?<!\S)@(\S+)")
_ANSI = re.compile(r"\x1b\[[0-9;]*m")
# Permission answers between the web's words and the orchestrator's codes.
_DECISIONS = {"yes": PERMISSION_YES, "no": PERMISSION_NO, "always": PERMISSION_ALWAYS}
_DECISION_NAMES = {code: name for name, code in _DECISIONS.items()}


class AgentChatCompleter(Completer):
    """Completes /commands at the start of the input and @file mentions anywhere."""

    def __init__(self, commands: Dict[str, Any]):
        """
        Initializes the completer.

        Args:
            commands: A dictionary of available commands.
        """
        self.commands = commands
        self._files = PrefixCompleter([])

    def get_completions(self, document: Document, complete_event) -> Iterable[Completion]:
        """
        Generates completions based on the current text in the input buffer.

        Args:
            document: The current document in the input area.
            complete_event: The event indicating completion is requested.

        Yields:
            Completion objects for matching commands or files.
        """
        text = document.text_before_cursor
        if not text.strip() and complete_event.completion_requested:
            # Ctrl+Space on an empty prompt: show the commands.
            for name, cmd in self.commands.items():
                yield Completion(name, start_position=-len(text), display_meta=cmd.help)
            return
        if text.startswith("/") and " " not in text:
            for name, cmd in self.commands.items():
                if name.startswith(text):
                    yield Completion(name, start_position=-len(text), display_meta=cmd.help)
            return
        word = document.get_word_before_cursor(WORD=True)
        if word.startswith("@"):
            yield from self._files._file_completion(word[1:])


def expand_mentions(text: str, max_bytes: int = MAX_ATTACHMENT_BYTES) -> str:
    """
    Appends the contents of @mentioned files that exist on disk.

    Args:
        text: The input string potentially containing file mentions.
        max_bytes: The maximum size in bytes for a file to be attached.

    Returns:
        The original text appended with file contents if any files were found and attached.
    """
    blocks: List[str] = []
    seen = set()
    for match in _MENTION_RE.finditer(text):
        path = match.group(1).rstrip(".,;:!?)")
        if path in seen or not os.path.isfile(path):
            continue
        seen.add(path)
        try:
            size = os.path.getsize(path)
            if size > max_bytes:
                blocks.append(f"File: {path}\n(too large to attach: {size} bytes; read it with a tool if needed)")
                continue
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                blocks.append(f"File: {path}\nContent:\n{f.read()}")
        except OSError as e:
            blocks.append(f"File: {path}\n(could not read: {e})")
    if not blocks:
        return text
    return text + "\n\n--- Attached Files ---\n" + "\n---\n".join(blocks)


class AgentChatApp:
    """Interactive multi-turn chat with the agent orchestrator."""

    def __init__(self, prog, pipeline: str = "default.json", session_id: Optional[str] = None,
                 directory_manager=None, history: Optional[History] = None, full_access: bool = False,
                 fullscreen: Optional[bool] = None, share: bool = False):
        """
        Initializes the AgentChatApp.

        Args:
            prog: The program object containing configuration.
            pipeline: The name of the pipeline configuration file.
            session_id: Optional unique identifier for the chat session.
            directory_manager: Manager for file system operations.
            history: Optional history object for the input area.
            full_access: Whether the agent has full system access.
            fullscreen: Whether the UI should run in full-screen mode.
            share: Whether to enable sharing with a web UI.
        """
        self.prog = prog
        self.fullscreen = fullscreen_enabled(prog) if fullscreen is None else bool(fullscreen)
        self.transcript = Transcript()
        self.header = Header("agent")
        self.screen_stream = None      # where the alternate-screen switch is written (default: the terminal)
        self.capture_native_stderr = True
        self.full_access = bool(full_access)
        self.pipeline = pipeline
        self.directory_manager = directory_manager
        self.session_id = session_id or str(uuid.uuid4())

        self.state = R.LiveState()
        self.loop: Optional[asyncio.AbstractEventLoop] = None
        self.worker: Optional[threading.Thread] = None
        self.permission: Optional[tuple] = None
        self._permission_future: Optional[asyncio.Future] = None
        self._hint = ""
        self._hint_until = 0.0
        self._turn_seq = 0
        self._active_turn: Optional[int] = None
        self._detached: Optional[threading.Thread] = None
        self._waiting_message: Optional[str] = None
        self._loading_model: Optional[str] = None
        self._compacting = False
        self._permission_selected = 0
        self._permission_shown = 0.0
        self._turn_reason: Optional[str] = None
        self._turn_ended = 0.0
        self._turn_elapsed = 0.0
        self._turn_steps = 0
        # Shared with the local server, so the web UI can watch and drive this chat (server_link.py).
        self.share = bool(share)
        self.link = None
        self._web_messages: list = []     # messages from the web not started yet (their turn's origin)
        self._permission_request: Optional[str] = None

        # Built-in commands plus the shortcuts pipelines declare ("command": "/name").
        self.commands = {**COMMANDS, **pipeline_shortcuts(directory_manager)}

        self.io = ChatIO(self.state, self.write, self.invalidate, self._ask_permission)
        self.io.mirror = self._mirror
        self.orchestrator = self._build_orchestrator(pipeline)

        self.input = TextArea(
            multiline=True,
            wrap_lines=True,
            prompt=ANSI(f"{R.GREY}>{R.RESET} "),
            completer=AgentChatCompleter(self.commands),
            complete_while_typing=True,
            history=history or self._make_history(),
            height=self._input_height,
            dont_extend_height=True,
            read_only=Condition(lambda: self.permission is not None),
        )
        self.app = self._build_application()

    # ---------------------------------------------------------------- setup

    def _build_orchestrator(self, pipeline: str):
        """
        Builds and configures the agent orchestrator based on the specified pipeline.

        Args:
            pipeline: The name of the pipeline configuration.

        Returns:
            The initialized orchestrator instance.
        """
        from ai.agents.agent import build_orchestrator

        orchestrator = build_orchestrator(self.prog, pipeline, io=self.io, directory_manager=self.directory_manager)
        orchestrator.llm_connector.on_token = self.io.on_token
        orchestrator.full_access = getattr(self, "full_access", False)
        return orchestrator

    def _make_history(self) -> History:
        """
        Creates a history object, preferring FileHistory if a directory manager is available,
        otherwise falling back to InMemoryHistory.

        Returns:
            A History object.
        """
        try:
            from ai.services.directory_manager import DirectoryManager
            dm = self.directory_manager or DirectoryManager()
            path = os.path.join(dm.get_user_directory(), "agent_chat_history")
            os.makedirs(os.path.dirname(path), exist_ok=True)
            return FileHistory(path)
        except Exception:
            return InMemoryHistory()

    def _input_height(self) -> Dimension:
        """
        Determines the minimum and maximum height for the input area based on completion state.

        Returns:
            A Dimension object specifying height constraints.
        """
        # Leave room for the completion menu below the cursor while completing.
        if self.input.buffer.complete_state:
            return Dimension(min=8, max=12)
        return Dimension(min=1, max=10)

    def _build_application(self) -> Application:
        """
        Constructs the prompt_toolkit Application instance defining the layout, controls, and key bindings.

        Returns:
            The configured prompt_toolkit Application.
        """
        busy = Condition(lambda: self.state.busy)
        in_permission = Condition(lambda: self.permission is not None)

        live = ConditionalContainer(
            Window(FormattedTextControl(self._live_text), dont_extend_height=True, wrap_lines=True),
            filter=busy | in_permission,
        )
        status = Window(FormattedTextControl(self._status_text), height=1)
        if self.fullscreen:
            body = HSplit([
                Window(FormattedTextControl(self._header_text), height=self._header_height),
                Window(TranscriptControl(self.transcript)),
                ConditionalContainer(
                    Window(FormattedTextControl(self._live_text), dont_extend_height=True, wrap_lines=True),
                    filter=busy & ~in_permission,
                ),
                ConditionalContainer(
                    Window(FormattedTextControl(self._permission_text), dont_extend_height=True),
                    filter=in_permission,
                ),
                ConditionalContainer(Frame(self.input), filter=~in_permission),
                status,
            ])
        else:
            # Stretchable spacer: absorbs the free rows below the cursor so the input box
            # and status bar stay pinned to the bottom of the terminal. Collapses to zero
            # once output fills the screen (or when the terminal can't report its cursor row).
            spacer = Window(height=Dimension(min=0, weight=1), dont_extend_height=False)
            body = HSplit([
                spacer,
                live,
                ConditionalContainer(Frame(self.input), filter=~in_permission),
                status,
            ])
        root = FloatContainer(
            content=body,
            floats=[Float(xcursor=True, ycursor=True, content=CompletionsMenu(max_height=8, scroll_offset=1))],
        )

        app = Application(
            layout=Layout(root, focused_element=self.input),
            # The chat owns the alternate screen (see run_async): the app must not leave it.
            output=KeepScreenOutput(get_app_session().output) if self.fullscreen else None,
            key_bindings=self._key_bindings(busy, in_permission),
            style=Style.from_dict({
                "frame.border": "#666666",
                "completion-menu": "bg:#303030 #dddddd",
                "completion-menu.completion.current": "bg:#5f87af #ffffff",
                "completion-menu.meta.completion": "bg:#262626 #888888",
            }),
            full_screen=self.fullscreen,
            erase_when_done=not self.fullscreen,
            refresh_interval=0.1,
            min_redraw_interval=0.03,
            mouse_support=self.fullscreen,  # wheel scrolls the conversation (shift+drag selects text)
        )
        # A lone Esc means "interrupt". Terminals send Alt+Enter as "\x1b\r" in a single
        # write, so a short wait for a following key is enough to tell them apart.
        app.timeoutlen = 0.05
        app.ttimeoutlen = 0.1
        return app

    def _key_bindings(self, busy, in_permission) -> KeyBindings:
        """
        Defines the key bindings for the chat interface.

        Args:
            busy: Condition checking if the agent is busy.
            in_permission: Condition checking if a permission prompt is active.

        Returns:
            A KeyBindings object.
        """
        kb = KeyBindings()
        typing = ~in_permission

        @kb.add("enter", filter=typing)
        def _submit(event):
            """Submits the text in the input buffer."""
            buf = self.input.buffer
            if buf.complete_state and buf.complete_state.current_completion:
                self._apply_completion(buf, buf.complete_state.current_completion)
                return
            text = buf.text
            if not text.strip():
                return
            buf.append_to_history()
            buf.reset()
            self.submit(text)

        @kb.add("c-space", filter=typing)
        def _complete(event):
            """Triggers completion suggestions (Ctrl+Space)."""
            # Ctrl+Space opens the suggestions (prompt_toolkit's default starts an emacs
            # selection instead, which looks like the prompt froze).
            buf = self.input.buffer
            if buf.complete_state:
                buf.complete_next()
            else:
                buf.start_completion(select_first=False)

        @kb.add("tab", filter=typing & Condition(lambda: self.input.buffer.complete_state is not None))
        def _tab(event):
            """Applies the currently selected completion using Tab."""
            buf = self.input.buffer
            state = buf.complete_state
            completion = state.current_completion or (state.completions[0] if state.completions else None)
            if completion is not None:
                self._apply_completion(buf, completion)

        @kb.add("c-j", filter=typing)
        @kb.add("escape", "enter", filter=typing)
        def _newline(event):
            """Inserts a newline character."""
            self.input.buffer.insert_text("\n")

        @kb.add("escape", filter=busy & typing)
        def _interrupt(event):
            """Interrupts the currently running agent turn."""
            self.interrupt()

        @kb.add("c-c")
        def _ctrl_c(event):
            """Handles Ctrl+C: answers permission denial or interrupts busy state, or exits if idle."""
            if self.permission is not None:
                self._answer_permission(PERMISSION_NO)
                self.interrupt()
            elif self.state.busy:
                self.interrupt()
            else:
                # Idle: exit right away. Keep an unsent draft in history (↑ recalls it).
                if self.input.buffer.text.strip():
                    self.input.buffer.append_to_history()
                self.exit()

        @kb.add("c-d", filter=typing)
        def _ctrl_d(event):
            """Clears the input buffer (Ctrl+D)."""
            if not self.input.buffer.text:
                self.exit()
            else:
                self.input.buffer.delete()

        # Permission prompt
        @kb.add("y", filter=in_permission)
        def _yes(event):
            """Approves the permission request with 'yes'."""
            self._answer_permission(PERMISSION_YES)

        @kb.add("a", filter=in_permission)
        def _always(event):
            """Approves the permission request with 'always'."""
            self._answer_permission(PERMISSION_ALWAYS)

        @kb.add("n", filter=in_permission)
        @kb.add("escape", filter=in_permission)
        def _no(event):
            """Approves the permission request with 'no'."""
            self._answer_permission(PERMISSION_NO)

        @kb.add("left", filter=in_permission)
        @kb.add("s-tab", filter=in_permission)
        def _prev_choice(event):
            """Moves selection to the previous choice in the permission panel."""
            self._permission_selected = max(0, self._permission_selected - 1)

        @kb.add("right", filter=in_permission)
        @kb.add("tab", filter=in_permission)
        def _next_choice(event):
            """Moves selection to the next choice in the permission panel."""
            self._permission_selected = min(len(self._permission_choices()) - 1, self._permission_selected + 1)

        @kb.add("enter", filter=in_permission)
        def _pick_choice(event):
            """Submits the currently selected choice in the permission panel."""
            choices = self._permission_choices()
            if choices:
                self._answer_permission(choices[min(self._permission_selected, len(choices) - 1)][2])

        # Scrolling the conversation (full screen)
        if self.fullscreen:
            empty_input = Condition(lambda: not self.input.buffer.text)

            @kb.add("pageup", eager=True)
            def _page_up(event):
                """Scrolls the transcript up one page."""
                self.transcript.page(-1)

            @kb.add("pagedown", eager=True)
            def _page_down(event):
                """Scrolls the transcript down one page."""
                self.transcript.page(1)

            @kb.add("s-up", eager=True)
            def _line_up(event):
                """Scrolls the transcript up one line."""
                self.transcript.scroll(-1)

            @kb.add("s-down", eager=True)
            def _line_down(event):
                """Scrolls the transcript down one line."""
                self.transcript.scroll(1)

            @kb.add("c-home", eager=True)
            @kb.add("home", filter=empty_input & typing)
            def _to_start(event):
                """Scrolls the transcript to the beginning."""
                self.transcript.to_start()

            @kb.add("c-end", eager=True)
            @kb.add("end", filter=empty_input & typing)
            def _to_end(event):
                """Scrolls the transcript to the end."""
                self.transcript.to_end()

        return kb

    @staticmethod
    def _apply_completion(buf, completion) -> None:
        """
        Applies a completion to the buffer and handles directory navigation if a path is selected.

        Args:
            buf: The TextArea buffer.
            completion: The selected Completion object.
        """
        buf.apply_completion(completion)
        if completion.text.endswith(os.sep):
            # Picked a folder: keep browsing inside it.
            buf.start_completion(select_first=False)

    # ---------------------------------------------------------------- rendering

    def _terminal_size(self):
        """
        Retrieves the current terminal size, falling back to a default size if retrieval fails.

        Returns:
            A Size object representing terminal dimensions.
        """
        try:
            return self.app.output.get_size()
        except Exception:
            from prompt_toolkit.data_structures import Size
            return Size(rows=24, columns=R.terminal_width())

    def _header_height(self) -> int:
        """
        Calculates the required height for the header based on terminal size.

        Returns:
            The calculated header height.
        """
        return self.header.height(self._terminal_size().rows)

    def _header_text(self):
        """
        Renders the content for the header bar, including model, pipeline, session ID, and CWD.

        Returns:
            FormattedText object containing the header content.
        """
        size = self._terminal_size()
        model = getattr(self.orchestrator.llm_connector.llm, "model_name", "") or "?"
        cwd = os.getcwd()
        home = os.path.expanduser("~")
        if cwd.startswith(home):
            cwd = "~" + cwd[len(home):]
        info = [("model", model), ("pipeline", self.pipeline.replace(".json", "")),
                ("session", self.session_id[:8]), ("cwd", cwd)]
        return ANSI(self.header.render(size.columns, size.rows, info, self._header_status()))

    def _header_status(self) -> HeaderStatus:
        """
        Generates the HeaderStatus object containing dynamic state information for the header.

        Returns:
            A HeaderStatus object.
        """
        s = self.state
        return HeaderStatus(
            busy=s.busy, phase=s.phase, task=s.task, agent=s.agent,
            permission_tool=self.permission[0] if self.permission is not None else None,
            loading=self._loading_model, compacting=self._compacting,
            turn_reason=self._turn_reason, turn_ended=self._turn_ended,
            turn_elapsed=self._turn_elapsed, turn_steps=self._turn_steps,
        )

    def _permission_choices(self):
        """
        Retrieves the list of choices for the current permission request.

        Returns:
            A list of tuples representing permission choices.
        """
        if self.permission is None:
            return []
        tool, params = self.permission
        return R.permission_choices(tool, params)

    def _permission_text(self):
        """
        Renders the panel displaying the current permission request.

        Returns:
            FormattedText object containing the permission panel.
        """
        if self.permission is None:
            return ""
        tool, params = self.permission
        return ANSI(R.render_permission_panel(tool, params, self._terminal_size().columns,
                                              self._permission_selected))

    def _live_text(self):
        """
        Renders the live output area, showing either the permission prompt or the agent's thinking process.

        Returns:
            FormattedText object containing the live output.
        """
        if self.permission is not None:
            tool, params = self.permission
            return ANSI(R.render_permission(tool, params))
        return ANSI(R.render_live_line(self.state, int(time.monotonic() * 10)))

    def _status_text(self):
        """
        Renders the status bar at the bottom of the UI.

        Returns:
            FormattedText object containing the status bar information.
        """
        hint = self._hint if time.monotonic() < self._hint_until else ""
        if not hint and self.state.busy:
            hint = _t("status.hint")
        model = getattr(self.orchestrator.llm_connector.llm, "model_name", "") or ""
        return ANSI(R.render_status_bar(str(model), self.session_id, self.pipeline.replace(".json", ""), self.state, hint))

    def write(self, text: str) -> None:
        """
        Adds committed output to the conversation transcript.

        Args:
            text: The text content to append.
        """
        if self.fullscreen:
            self.transcript.append(text)
            self.invalidate()
        else:
            print(text, flush=True)

    def _captured_line(self, line: str) -> None:
        """
        Handles lines printed by external code (like stderr) when running in fullscreen mode,
        appending them to the transcript.

        Args:
            line: The captured line of output.
        """
        self.transcript.append(line)
        self.invalidate()

    def invalidate(self) -> None:
        """
        Triggers a redraw of the application UI.
        """
        try:
            self.app.invalidate()
        except Exception:
            pass

    def flash(self, hint: str, seconds: float = 2.0) -> None:
        """
        Displays a temporary hint message in the status bar.

        Args:
            hint: The message to display.
            seconds: How long the hint should be visible.
        """
        self._hint = hint
        self._hint_until = time.monotonic() + seconds
        self.invalidate()

    # ---------------------------------------------------------------- actions

    def submit(self, text: str) -> None:
        """
        Processes user input, either executing a command or starting a new agent turn.

        Args:
            text: The text submitted by the user.
        """
        stripped = text.strip()
        if self._loading_model is not None:
            self.flash(_t("status.loading_model", _loading_model=self._loading_model))
            return
        if self._compacting:
            self.flash(_t("status.consolidating_memory"))
            return
        if stripped.startswith("/"):
            name, _, arg = stripped.partition(" ")
            cmd = self.commands.get(name)
            if cmd is None:
                self.write(_t("error.unknown_command", RED=R.RED, name=name, RESET=R.RESET))
                return
            if self.state.busy and not cmd.allowed_while_busy:
                self.flash(_t("warn.agent_busy", name=name))
                return
            self.write(R.render_user_message(stripped))
            cmd.handler(self, arg)
            return

        if self.state.busy:
            self.state.queued.append(stripped)
            self.invalidate()
            return
        self._start_turn(stripped)

    def _start_turn(self, text: str) -> None:
        """
        Initiates a new agent turn sequence.

        Args:
            text: The user message to process.
        """
        # An interrupted model call may still be running in the background: never run two
        # turns on the same orchestrator at once. Start as soon as it returns.
        if self._detached is not None and self._detached.is_alive():
            if self._waiting_message is None:
                self._waiting_message = text
            else:
                self.state.queued.append(text)
            self.flash(_t("status.waiting_for_interruption"), seconds=60)
            return
        origin = "cli"
        if text in self._web_messages:
            self._web_messages.remove(text)
            origin = "web"
            self.write(_t("status.from_web_ui", GREY=R.GREY, RESET=R.RESET))
        self.write(R.render_user_message(text))
        self._mirror({"type": "user", "text": text, "data": {"origin": origin}})
        prompt = expand_mentions(text)
        self.io.formatter.reset()
        self.state.start_turn()
        self._turn_seq += 1
        self._active_turn = self._turn_seq
        self.invalidate()
        self.worker = threading.Thread(target=self._run_turn, args=(prompt, self._active_turn), daemon=True, name="agent-turn")
        self.worker.start()

    def _run_turn(self, prompt: str, turn_id: int) -> None:
        """
        Executes the main loop of the agent orchestrator in a separate thread.

        Args:
            prompt: The processed user prompt.
            turn_id: The ID of the current turn.
        """
        result = None
        try:
            result = self.orchestrator.run_loop(prompt, self.session_id)
        except Exception as e:
            if turn_id == self._active_turn:
                self.write(_t("error.orchestrator_error", RED=R.RED, e=e, RESET=R.RESET))
            func.debug(traceback.format_exc())
        finally:
            if self.loop is not None:
                try:
                    self.loop.call_soon_threadsafe(self._turn_finished, result, turn_id)
                except RuntimeError:
                    pass  # UI loop already closed (app exited)

    def _turn_finished(self, result, turn_id: Optional[int] = None) -> None:
        """
        Handles the completion of a turn, updating state and queuing the next action.

        Args:
            result: The result object from the orchestrator run_loop.
            turn_id: The ID of the turn that finished.
        """
        if turn_id is not None and turn_id != self._active_turn:
            # A detached (interrupted) turn finally returned: discard it, unblock waiting input.
            self._detached = None
            self.flash("", seconds=0)
            if self._waiting_message is not None and not self.state.busy:
                text, self._waiting_message = self._waiting_message, None
                self._start_turn(text)
            self.invalidate()
            return
        self._end_turn(getattr(result, "reason", "error"))
        if self.state.queued:
            self._start_turn(self.state.queued.pop(0))
        self.invalidate()

    def _end_turn(self, reason: str) -> None:
        """
        Finalizes the current turn, updating state variables and notifying the UI.

        Args:
            reason: The reason the turn concluded (e.g., 'success', 'cancelled').
        """
        self._turn_reason = reason
        self._turn_ended = time.monotonic()
        self._turn_elapsed = self.state.elapsed()
        self._turn_steps = self.state.turn_steps
        self.io.flush()
        self.write(R.render_turn_summary(reason, self.state))
        self.state.busy = False
        self.state.cancelling = False
        self.state.phase = ""
        self.state.task = ""
        self.state.tool = ""
        self.worker = None
        self._active_turn = None
        self._mirror({"type": "done", "reason": reason})

    def interrupt(self) -> None:
        """
        Stops the running turn and gives control back immediately.

        The model call may not be abortable right away (e.g. a remote API waiting for its
        first token), so the worker is detached: its result is discarded when it returns.
        """
        if not self.state.busy:
            return
        self.state.queued.clear()
        self.orchestrator.cancel()
        self.io.cancel_pending()
        if self.worker is not None and self.worker.is_alive():
            self._detached = self.worker
        self._end_turn("cancelled")
        self.invalidate()

    def exit(self) -> None:
        """
        Exits the application, ensuring the orchestrator is cancelled if busy.
        """
        if self.state.busy:
            self.orchestrator.cancel()
            self.io.cancel_pending()
        if self.app.is_running:
            self.app.exit()

    # ---------------------------------------------------------------- permission

    async def _ask_permission(self, tool: str, params: Dict[str, Any]) -> str:
        """
        Asks the user for permission regarding a tool execution.

        Args:
            tool: The name of the tool requiring permission.
            params: The parameters for the tool.

        Returns:
            The user's decision ('yes', 'no', or 'always').
        """
        self._permission_future = asyncio.get_running_loop().create_future()
        self._permission_selected = 0
        self._permission_shown = time.monotonic()
        self.transcript.to_end()  # the request is about what was just shown
        self.permission = (tool, params)
        request_id = self._permission_request = uuid.uuid4().hex[:12]
        self._mirror_permission(request_id, tool, params)
        self.invalidate()
        choice = PERMISSION_NO
        try:
            choice = await self._permission_future
            note = R.render_permission_answer(tool, params, choice)
            if note:
                self.write(note)
            return choice
        finally:
            self.permission = None
            self._permission_future = None
            self._permission_request = None
            self._mirror({"type": "permission_answered", "request_id": request_id,
                          "data": {"decision": _DECISION_NAMES.get(choice, "no")}})
            self.invalidate()

    def _answer_permission(self, choice: str) -> None:
        """
        Sets the result for the pending permission future, provided the grace period has passed.

        Args:
            choice: The decision made ('yes', 'no', or 'always').
        """
        # A key meant for the input (enter, y...) pressed just as the panel opens must not approve
        # anything. A denial is always taken.
        if choice != PERMISSION_NO and time.monotonic() - self._permission_shown < PERMISSION_GRACE_SECONDS:
            return
        future = self._permission_future
        if future is not None and not future.done():
            future.set_result(choice)

    # ---------------------------------------------------------------- session control

    def new_session(self) -> None:
        """
        Starts a new chat session by generating a new session ID and resetting the orchestrator state.
        """
        self.session_id = str(uuid.uuid4())
        self.orchestrator.reset_state()
        self.state.context_pressure = None
        if self.link is not None:
            self.link.update(session_id=self.session_id, pipeline=self.pipeline.removesuffix(".json"))

    def switch_session(self, session_id: str) -> None:
        """
        Switches the current chat session to a specified session ID and resets the orchestrator state.

        Args:
            session_id: The ID of the session to switch to.
        """
        self.session_id = session_id
        self.orchestrator.reset_state()
        self.state.context_pressure = None
        if self.link is not None:
            self.link.update(session_id=session_id)

    # ---------------------------------------------------------------- web UI (server link)

    def _model_name(self) -> str:
        """
        Retrieves the name of the currently loaded LLM model.

        Returns:
            The model name string, or an empty string if unavailable.
        """
        try:
            return str(getattr(self.orchestrator.llm_connector.llm, "model_name", "") or "")
        except Exception:
            return ""

    def _mirror(self, event: Dict[str, Any]) -> None:
        """
        Sends an event dictionary to the connected web UI link, if one exists.

        Args:
            event: The dictionary containing the event data.
        """
        link = self.link
        if link is not None:
            link.emit(event)

    def _mirror_permission(self, request_id: str, tool: str, params: Dict[str, Any]) -> None:
        """
        Sends a permission request preview to the web UI link.

        Args:
            request_id: Unique ID for the permission request.
            tool: The name of the tool.
            params: The tool parameters.
        """
        if self.link is None:
            return
        try:
            from ai.agents.tool_preview import describe_tool_request
            preview = [_ANSI.sub("", line) for line in describe_tool_request(tool, params)]
        except Exception:
            preview = []
        self._mirror({"type": "permission", "request_id": request_id, "tool": tool, "params": params,
                      "preview": preview})

    def _connect_link(self) -> None:
        """
        Attempts to establish a connection link with the remote server UI.
        This runs in a separate thread.
        """
        from ai.agents.chat_ui.server_link import ServerLink

        info = {"session_id": self.session_id, "cwd": os.getcwd(),
                "pipeline": self.pipeline.removesuffix(".json"), "model": self._model_name()}
        try:
            link = ServerLink.connect(info, self._on_remote_command)
        except Exception as e:
            func.debug(f"Agent chat: cannot share with the server: {e}")
            return
        if link is None:
            return
        self.link = link
        if self.session_id != info["session_id"]:  # switched while connecting
            link.update(session_id=self.session_id)
        self.write(_t("status.shared_with_web_ui", GREY=R.GREY, endpoint=link.endpoint, RESET=R.RESET))

    def _on_remote_command(self, command: Dict[str, Any]) -> None:
        """
        Receives a command from the web UI and schedules it to run safely on the UI loop.

        Args:
            command: The command dictionary received from the remote link.
        """
        if self.loop is not None:
            try:
                self.loop.call_soon_threadsafe(self._remote_command, command)
            except RuntimeError:
                pass

    def _remote_command(self, command: Dict[str, Any]) -> None:
        """
        Processes a command received from the web UI.

        Args:
            command: The command dictionary.
        """
        kind = command.get("type")
        if kind == "message":
            self._remote_message(str(command.get("text") or ""))
        elif kind == "permission":
            choice = _DECISIONS.get(str(command.get("decision")), PERMISSION_NO)
            future = self._permission_future
            if (command.get("request_id") == self._permission_request
                    and future is not None and not future.done()):
                future.set_result(choice)
        elif kind == "cancel":
            self.interrupt()

    def _remote_message(self, text: str) -> None:
        """
        Handles a message originating from the web UI, treating it as the next turn.

        Args:
            text: The text content of the message.
        """
        text = text.strip()
        if not text:
            return
        if self._loading_model is not None or self._compacting:
            why = f"loading {self._loading_model}" if self._loading_model else "consolidating memory"
            self._mirror({"type": "error", "agent": None, "text": _t("status.terminal_busy_message", why=why),
                          "data": {}})
            self._mirror({"type": "done", "reason": "rejected"})
            return
        self._web_messages.append(text)
        if self.state.busy:
            self.state.queued.append(text)
            self.invalidate()
            return
        self._start_turn(text)

    def switch_model(self, model_name: str) -> None:
        """
        Loads a different LLM model configuration while maintaining the current session.

        This operation runs in a thread to prevent UI freezing.

        Args:
            model_name: The name or path of the model configuration.
        """
        from ai.services.model_orchestrator import ModelOrchestrator

        name = model_name.strip()
        if name.endswith(".json"):
            name = name[:-len(".json")]
        if not ModelOrchestrator.find_config_file(f"{name}.json"):
            self.write(_t("error.no_model_config", RED=R.RED, name=name, RESET=R.RESET))
            return
        self._loading_model = name
        self.flash(_t("status.loading_model_prompt", name=name), seconds=600)
        threading.Thread(target=self._load_model, args=(name,), daemon=True, name="model-switch").start()

    def _load_model(self, name: str) -> None:
        """
        Internal method executed in a thread to load a new model configuration.

        Args:
            name: The name of the model to load.
        """
        from ai.config import ProgramSetting
        from ai.services.local_server import AUTO, server_mode
        from ai.services.prompt_loader import PromptLoader

        prog = self.prog
        models = prog.models
        old_llm, old_name = models.llm, models.active_model_name
        error = None
        try:
            system_prompt = PromptLoader.load_system_prompt(
                prog.config, prog.config.get(ProgramSetting.SYSTEM_PROMPT_FILE))
            models.load(name, system_prompt, prog.tool_registry, raise_errors=True, gpu_fallback=True,
                        use_server=server_mode(prog.config) == AUTO)
            prog.llm_initialized = True
            new_orchestrator = self._build_orchestrator(self.pipeline)
        except Exception as e:
            error = e
            func.debug(traceback.format_exc())
            # Keep working on the previous model.
            models.llm, models.active_model_name = old_llm, old_name
            new_orchestrator = None

        def finish():
            """Callback executed in the main UI thread upon model loading completion."""
            self._loading_model = None
            self.flash("", seconds=0)
            if error is not None:
                self.write(_t("error.model_load_failed", RED=R.RED, name=name, error=error, RESET=R.RESET))
            else:
                old_orchestrator, self.orchestrator = self.orchestrator, new_orchestrator
                threading.Thread(target=old_orchestrator.close, daemon=True).start()
                model = getattr(new_orchestrator.llm_connector.llm, "model_name", "") or name
                self.write(_t("status.model_loaded", GREEN=R.GREEN, name=name, RESET=R.RESET, GREY=R.GREY, model=model))
            self.invalidate()

        if self.loop is not None:
            try:
                self.loop.call_soon_threadsafe(finish)
            except RuntimeError:
                pass

    def compact(self) -> None:
        """
        Compacts the current session by distilling context into long-term memory and pruning history.

        This runs in a thread to prevent UI blocking.

        Args:
            None
        """
        if self._detached is not None and self._detached.is_alive():
            self.flash(_t("status.waiting_for_compact"))
            return
        self._compacting = True
        self.flash("compacting context and memory...", seconds=600)
        threading.Thread(target=self._run_compact, args=(self.orchestrator, self.session_id),
                         daemon=True, name="compact").start()

    def _run_compact(self, orchestrator, session_id: str) -> None:
        """
        Internal method executed in a thread to perform session compaction.

        Args:
            orchestrator: The agent orchestrator instance.
            session_id: The ID of the session to compact.
        """
        report, error = None, None
        try:
            report = orchestrator.compact_session(session_id)
        except Exception as e:
            error = e
            func.debug(traceback.format_exc())

        def finish():
            """Callback executed in the main UI thread upon compaction completion."""
            self._compacting = False
            self.flash("", seconds=0)
            if error is not None:
                self.write(_t("status.compact_failed", RED=R.RED, error=error, RESET=R.RESET))
            else:
                self.state.context_pressure = None
                self.write(self._compact_summary(report))
            self.invalidate()

        if self.loop is not None:
            try:
                self.loop.call_soon_threadsafe(finish)
            except RuntimeError:
                pass

    @staticmethod
    def _compact_summary(report: Dict[str, Any]) -> str:
        """
        Generates a summary string based on the compaction report.

        Args:
            report: The dictionary returned by the orchestrator's compact_session method.

        Returns:
            A formatted summary string.
        """
        if not report.get("session"):
            context = _t("status.context_nothing_saved", GREY=R.GREY, RESET=R.RESET)
        elif report.get("summarized") or report.get("pruned"):
            context = (_t("status.context_compacted", GREEN=R.GREEN, RESET=R.RESET, report=report['summarized'], report1=report['pruned'], report2='y' if report['pruned'] == 1 else 'ies'))
        else:
            context = _t("status.context_already_lean", GREY=R.GREY, RESET=R.RESET)
        if not report.get("ltm"):
            memory = _t("status.memory_disabled", GREY=R.GREY, RESET=R.RESET)
        elif report.get("reflection_error"):
            memory = _t("status.memory_reflection_failed", RED=R.RED, report=report['reflection_error'], RESET=R.RESET)
        elif report.get("insights"):
            memory = _t("status.memory_consolidated", GREEN=R.GREEN, RESET=R.RESET, report=report['insights'])
        else:
            memory = _t("status.memory_needs_consolidation", GREY=R.GREY, RESET=R.RESET)
        if report.get("consolidated"):
            memory += (("\n" + _t("status.memory_cleaned_up", GREEN=R.GREEN, RESET=R.RESET, report=report['consolidated'], report1=report.get('superseded', 0))))
        return f"{context}\n{memory}"

    def show_history(self, limit: int = 8) -> bool:
        """
        Prints the recent conversation history for the current session to the transcript.

        Args:
            limit: The maximum number of entries to display.

        Returns:
            True if history was found and displayed, False otherwise.
        """
        from ai.agents.session_manager import AgentSessionManager

        state = AgentSessionManager(self.session_id).get_session()
        if not state:
            return False
        entries = AgentSessionManager.extract_transcript(state, limit=limit)
        self.write(R.render_transcript(entries, self.session_id, state.get("user_request") or ""))
        return True

    def switch_pipeline(self, pipeline: str) -> None:
        """
        Switches the active pipeline configuration, creating a new session in the process.

        Args:
            pipeline: The name of the new pipeline configuration.
        """
        new_orchestrator = self._build_orchestrator(pipeline)
        self.orchestrator.close()
        self.orchestrator = new_orchestrator
        self.pipeline = pipeline
        self.new_session()

    # ---------------------------------------------------------------- run

    def banner(self) -> str:
        """
        Generates the initial banner message displayed when the chat starts.

        Returns:
            A string containing the rendered banner.
        """
        model = getattr(self.orchestrator.llm_connector.llm, "model_name", "") or "?"
        return R.render_banner(str(model), self.pipeline.replace(".json", ""), self.session_id, os.getcwd())

    async def run_async(self, initial_message: Optional[str] = None) -> None:
        """
        Runs the chat application asynchronously.

        If fullscreen, it runs in an alternate screen. Otherwise, it runs inline, patching stdout.

        Args:
            initial_message: An optional message to submit immediately upon startup.
        """
        self.loop = asyncio.get_running_loop()
        self.io.loop = self.loop
        if self.share and self.link is None:
            threading.Thread(target=self._connect_link, daemon=True, name="server-link-connect").start()
        if self.fullscreen:
            await self._run_fullscreen(initial_message)
            return
        with patch_stdout(raw=True):
            self.write(self.banner())
            if self.full_access:
                self.write(_t("status.full_access_warning", RED=R.RED, RESET=R.RESET))
            self.show_history()
            if initial_message:
                self.loop.call_soon(self.submit, initial_message)
            await self.app.run_async()
        await asyncio.get_running_loop().run_in_executor(None, self.orchestrator.close)
        print(_t("status.session_saved_resume", GREY=R.GREY, session_id=self.session_id, RESET=R.RESET))

    async def _run_fullscreen(self, initial_message: Optional[str]) -> None:
        """
        Runs the chat application within the terminal's alternate screen.

        Args:
            initial_message: An optional message to submit immediately upon startup.
        """
        with alt_screen(self.screen_stream), \
                capture_output(self._captured_line, native_stderr=self.capture_native_stderr):
            if self.full_access:
                self.write(_t("status.full_access_warning", RED=R.RED, RESET=R.RESET))
            self.show_history()
            if initial_message:
                self.loop.call_soon(self.submit, initial_message)
            await self.app.run_async()
        if self.io.last_answer:
            print(R.render_message(self.io.last_answer))
        await asyncio.get_running_loop().run_in_executor(None, self.orchestrator.close)
        print(_t("status.session_saved_resume", GREY=R.GREY, session_id=self.session_id, RESET=R.RESET))

    def run(self, initial_message: Optional[str] = None) -> None:
        """
        Entry point to run the chat application, managing the asyncio event loop.

        Args:
            initial_message: An optional message to submit immediately upon startup.
        """
        try:
            asyncio.run(self.run_async(initial_message))
        finally:
            if self.link is not None:
                self.link.close()
                self.link = None


def fullscreen_enabled(prog) -> bool:
    """
    Checks if the application should run in full-screen mode.

    Full screen is enabled if the configuration allows it and the environment is interactive.

    Args:
        prog: The program object containing configuration.

    Returns:
        True if fullscreen mode is enabled, False otherwise.
    """
    return fullscreen_setting(getattr(prog, "config", None)) and is_interactive()


def run_agent_chat(prog, pipeline: str = "default.json", session_id: Optional[str] = None,
                   directory_manager=None, initial_message: Optional[str] = None, full_access: bool = False,
                   share: bool = True) -> None:
    """
    Entry point used by the CLI (``ai agent`` on an interactive terminal).

    This function initializes and runs the interactive chat interface.

    Args:
        prog: The program object containing configuration.
        pipeline: The pipeline configuration to use.
        session_id: Optional unique identifier for the chat session.
        directory_manager: Optional directory manager instance.
        initial_message: An optional message to start the conversation with.
        full_access: Whether the agent should have full system access.
        share: Whether to enable sharing with the web UI.
    """
    from ai.agents.chat_ui.server_link import share_enabled

    app = AgentChatApp(prog, pipeline=pipeline, session_id=session_id, directory_manager=directory_manager,
                       full_access=full_access, share=share and share_enabled(prog))
    app.run(initial_message)