"""
Interactive agent chat built on prompt_toolkit.

Layout (inline, not full screen; finished output scrolls into the normal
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
from ai.agents.chat_ui.commands import COMMANDS
from ai.chat.chat import PrefixCompleter

MAX_ATTACHMENT_BYTES = 100_000
_MENTION_RE = re.compile(r"(?<!\S)@(\S+)")


class AgentChatCompleter(Completer):
    """Completes /commands at the start of the input and @file mentions anywhere."""

    def __init__(self, commands: Dict[str, Any]):
        self.commands = commands
        self._files = PrefixCompleter([])

    def get_completions(self, document: Document, complete_event) -> Iterable[Completion]:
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
    """Appends the contents of @mentioned files that exist on disk."""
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
                 directory_manager=None, history: Optional[History] = None, full_access: bool = False):
        self.prog = prog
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

        self.io = ChatIO(self.state, self.write, self.invalidate, self._ask_permission)
        self.orchestrator = self._build_orchestrator(pipeline)

        self.input = TextArea(
            multiline=True,
            wrap_lines=True,
            prompt=ANSI(f"{R.GREY}>{R.RESET} "),
            completer=AgentChatCompleter(COMMANDS),
            complete_while_typing=True,
            history=history or self._make_history(),
            height=self._input_height,
            dont_extend_height=True,
            read_only=Condition(lambda: self.permission is not None),
        )
        self.app = self._build_application()

    # ---------------------------------------------------------------- setup

    def _build_orchestrator(self, pipeline: str):
        from ai.agents.agent import build_orchestrator

        orchestrator = build_orchestrator(self.prog, pipeline, io=self.io, directory_manager=self.directory_manager)
        orchestrator.llm_connector.on_token = self.io.on_token
        orchestrator.full_access = getattr(self, "full_access", False)
        return orchestrator

    def _make_history(self) -> History:
        try:
            from ai.services.directory_manager import DirectoryManager
            dm = self.directory_manager or DirectoryManager()
            path = os.path.join(dm.get_user_directory(), "agent_chat_history")
            os.makedirs(os.path.dirname(path), exist_ok=True)
            return FileHistory(path)
        except Exception:
            return InMemoryHistory()

    def _input_height(self) -> Dimension:
        # Leave room for the completion menu below the cursor while completing.
        if self.input.buffer.complete_state:
            return Dimension(min=8, max=12)
        return Dimension(min=1, max=10)

    def _build_application(self) -> Application:
        busy = Condition(lambda: self.state.busy)
        in_permission = Condition(lambda: self.permission is not None)

        live = ConditionalContainer(
            Window(FormattedTextControl(self._live_text), dont_extend_height=True, wrap_lines=True),
            filter=busy | in_permission,
        )
        # Stretchable spacer: absorbs the free rows below the cursor so the input box
        # and status bar stay pinned to the bottom of the terminal. Collapses to zero
        # once output fills the screen (or when the terminal can't report its cursor row).
        spacer = Window(height=Dimension(min=0, weight=1), dont_extend_height=False)
        body = HSplit([
            spacer,
            live,
            ConditionalContainer(Frame(self.input), filter=~in_permission),
            Window(FormattedTextControl(self._status_text), height=1),
        ])
        root = FloatContainer(
            content=body,
            floats=[Float(xcursor=True, ycursor=True, content=CompletionsMenu(max_height=8, scroll_offset=1))],
        )

        app = Application(
            layout=Layout(root, focused_element=self.input),
            key_bindings=self._key_bindings(busy, in_permission),
            style=Style.from_dict({
                "frame.border": "#666666",
                "completion-menu": "bg:#303030 #dddddd",
                "completion-menu.completion.current": "bg:#5f87af #ffffff",
                "completion-menu.meta.completion": "bg:#262626 #888888",
            }),
            full_screen=False,
            erase_when_done=True,
            refresh_interval=0.1,
            min_redraw_interval=0.03,
            mouse_support=False,
        )
        # A lone Esc means "interrupt". Terminals send Alt+Enter as "\x1b\r" in a single
        # write, so a short wait for a following key is enough to tell them apart.
        app.timeoutlen = 0.05
        app.ttimeoutlen = 0.1
        return app

    def _key_bindings(self, busy, in_permission) -> KeyBindings:
        kb = KeyBindings()
        typing = ~in_permission

        @kb.add("enter", filter=typing)
        def _submit(event):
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
            # Ctrl+Space opens the suggestions (prompt_toolkit's default starts an emacs
            # selection instead, which looks like the prompt froze).
            buf = self.input.buffer
            if buf.complete_state:
                buf.complete_next()
            else:
                buf.start_completion(select_first=False)

        @kb.add("tab", filter=typing & Condition(lambda: self.input.buffer.complete_state is not None))
        def _tab(event):
            buf = self.input.buffer
            state = buf.complete_state
            completion = state.current_completion or (state.completions[0] if state.completions else None)
            if completion is not None:
                self._apply_completion(buf, completion)

        @kb.add("c-j", filter=typing)
        @kb.add("escape", "enter", filter=typing)
        def _newline(event):
            self.input.buffer.insert_text("\n")

        @kb.add("escape", filter=busy & typing)
        def _interrupt(event):
            self.interrupt()

        @kb.add("c-c")
        def _ctrl_c(event):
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
            if not self.input.buffer.text:
                self.exit()
            else:
                self.input.buffer.delete()

        # Permission prompt
        @kb.add("y", filter=in_permission)
        def _yes(event):
            self._answer_permission(PERMISSION_YES)

        @kb.add("a", filter=in_permission)
        def _always(event):
            self._answer_permission(PERMISSION_ALWAYS)

        @kb.add("n", filter=in_permission)
        @kb.add("escape", filter=in_permission)
        def _no(event):
            self._answer_permission(PERMISSION_NO)

        return kb

    @staticmethod
    def _apply_completion(buf, completion) -> None:
        buf.apply_completion(completion)
        if completion.text.endswith(os.sep):
            # Picked a folder: keep browsing inside it.
            buf.start_completion(select_first=False)

    # ---------------------------------------------------------------- rendering

    def _live_text(self):
        if self.permission is not None:
            tool, params = self.permission
            return ANSI(R.render_permission(tool, params))
        return ANSI(R.render_live_line(self.state, int(time.monotonic() * 10)))

    def _status_text(self):
        hint = self._hint if time.monotonic() < self._hint_until else ""
        if not hint and self.state.busy:
            hint = "esc/ctrl+c interrupt · enter queues a message"
        model = getattr(self.orchestrator.llm_connector.llm, "model_name", "") or ""
        return ANSI(R.render_status_bar(str(model), self.session_id, self.pipeline.replace(".json", ""), self.state, hint))

    def write(self, text: str) -> None:
        """Prints committed output above the live area (safe from any thread)."""
        print(text, flush=True)

    def invalidate(self) -> None:
        try:
            self.app.invalidate()
        except Exception:
            pass

    def flash(self, hint: str, seconds: float = 2.0) -> None:
        self._hint = hint
        self._hint_until = time.monotonic() + seconds
        self.invalidate()

    # ---------------------------------------------------------------- actions

    def submit(self, text: str) -> None:
        stripped = text.strip()
        if self._loading_model is not None:
            self.flash(f"loading {self._loading_model}, wait a moment…")
            return
        if self._compacting:
            self.flash("consolidating memory, wait a moment…")
            return
        if stripped.startswith("/"):
            name, _, arg = stripped.partition(" ")
            cmd = COMMANDS.get(name)
            if cmd is None:
                self.write(f"{R.RED}Unknown command {name}. Try /help.{R.RESET}")
                return
            if self.state.busy and not cmd.allowed_while_busy:
                self.flash(f"{name} is unavailable while the agent is working (esc to interrupt)")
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
        # An interrupted model call may still be running in the background: never run two
        # turns on the same orchestrator at once. Start as soon as it returns.
        if self._detached is not None and self._detached.is_alive():
            if self._waiting_message is None:
                self._waiting_message = text
            else:
                self.state.queued.append(text)
            self.flash("waiting for the interrupted request to stop…", seconds=60)
            return
        self.write(R.render_user_message(text))
        prompt = expand_mentions(text)
        self.io.formatter.reset()
        self.state.start_turn()
        self._turn_seq += 1
        self._active_turn = self._turn_seq
        self.invalidate()
        self.worker = threading.Thread(target=self._run_turn, args=(prompt, self._active_turn), daemon=True, name="agent-turn")
        self.worker.start()

    def _run_turn(self, prompt: str, turn_id: int) -> None:
        result = None
        try:
            result = self.orchestrator.run_loop(prompt, self.session_id)
        except Exception as e:
            if turn_id == self._active_turn:
                self.write(f"{R.RED}✗ Orchestrator error: {e}{R.RESET}")
            func.debug(traceback.format_exc())
        finally:
            if self.loop is not None:
                try:
                    self.loop.call_soon_threadsafe(self._turn_finished, result, turn_id)
                except RuntimeError:
                    pass  # UI loop already closed (app exited)

    def _turn_finished(self, result, turn_id: Optional[int] = None) -> None:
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
        self.io.flush()
        self.write(R.render_turn_summary(reason, self.state))
        self.state.busy = False
        self.state.cancelling = False
        self.state.phase = ""
        self.state.task = ""
        self.state.tool = ""
        self.worker = None
        self._active_turn = None

    def interrupt(self) -> None:
        """Stops the running turn and gives control back immediately.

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
        if self.state.busy:
            self.orchestrator.cancel()
            self.io.cancel_pending()
        if self.app.is_running:
            self.app.exit()

    # ---------------------------------------------------------------- permission

    async def _ask_permission(self, tool: str, params: Dict[str, Any]) -> str:
        self._permission_future = asyncio.get_running_loop().create_future()
        self.permission = (tool, params)
        self.invalidate()
        try:
            choice = await self._permission_future
            note = R.render_permission_answer(tool, params, choice)
            if note:
                self.write(note)
            return choice
        finally:
            self.permission = None
            self._permission_future = None
            self.invalidate()

    def _answer_permission(self, choice: str) -> None:
        future = self._permission_future
        if future is not None and not future.done():
            future.set_result(choice)

    # ---------------------------------------------------------------- session control

    def new_session(self) -> None:
        self.session_id = str(uuid.uuid4())
        self.orchestrator.reset_state()
        self.state.context_pressure = None

    def switch_session(self, session_id: str) -> None:
        self.session_id = session_id
        self.orchestrator.reset_state()
        self.state.context_pressure = None

    def switch_model(self, model_name: str) -> None:
        """Loads another model config and rebuilds the orchestrator on it (same session).

        Like the first load, a local model goes to the JARVIS server on this machine when it can
        serve it (asking it to switch when idle), unless USE_LOCAL_SERVER is ``never``/--local.
        Loading can take a while, so it runs in a thread; input is held until it finishes.
        """
        from ai.services.model_orchestrator import ModelOrchestrator

        name = model_name.strip()
        if name.endswith(".json"):
            name = name[:-len(".json")]
        if not ModelOrchestrator.find_config_file(f"{name}.json"):
            self.write(f"{R.RED}No model config '{name}'. See: ai models list{R.RESET}")
            return
        self._loading_model = name
        self.flash(f"loading {name}…", seconds=600)
        threading.Thread(target=self._load_model, args=(name,), daemon=True, name="model-switch").start()

    def _load_model(self, name: str) -> None:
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
            self._loading_model = None
            self.flash("", seconds=0)
            if error is not None:
                self.write(f"{R.RED}Could not load {name}: {error}{R.RESET}")
            else:
                old_orchestrator, self.orchestrator = self.orchestrator, new_orchestrator
                threading.Thread(target=old_orchestrator.close, daemon=True).start()
                model = getattr(new_orchestrator.llm_connector.llm, "model_name", "") or name
                self.write(f"{R.GREEN}Model: {name}{R.RESET} {R.GREY}({model}){R.RESET}")
            self.invalidate()

        if self.loop is not None:
            try:
                self.loop.call_soon_threadsafe(finish)
            except RuntimeError:
                pass

    def compact(self) -> None:
        """Compacts the current session: the agents' context is compressed (heavy tool results
        distilled into long-term memory, history pruned) and a reflection consolidates memory.

        It makes LLM calls, so it runs in a thread; input is held until it finishes.
        """
        if self._detached is not None and self._detached.is_alive():
            self.flash("waiting for the interrupted request to stop; try again in a moment")
            return
        self._compacting = True
        self.flash("compacting context and memory…", seconds=600)
        threading.Thread(target=self._run_compact, args=(self.orchestrator, self.session_id),
                         daemon=True, name="compact").start()

    def _run_compact(self, orchestrator, session_id: str) -> None:
        report, error = None, None
        try:
            report = orchestrator.compact_session(session_id)
        except Exception as e:
            error = e
            func.debug(traceback.format_exc())

        def finish():
            self._compacting = False
            self.flash("", seconds=0)
            if error is not None:
                self.write(f"{R.RED}Compact failed: {error}{R.RESET}")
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
        if not report.get("session"):
            context = f"{R.GREY}context: nothing saved in this session yet{R.RESET}"
        elif report.get("summarized") or report.get("pruned"):
            context = (f"{R.GREEN}context compacted:{R.RESET} {report['summarized']} tool result(s) summarized, "
                       f"{report['pruned']} history entr{'y' if report['pruned'] == 1 else 'ies'} dropped")
        else:
            context = f"{R.GREY}context: already lean{R.RESET}"
        if not report.get("ltm"):
            memory = f"{R.GREY}memory: long-term memory is disabled{R.RESET}"
        elif report.get("reflection_error"):
            memory = f"{R.RED}memory: reflection failed: {report['reflection_error']}{R.RESET}"
        elif report.get("insights"):
            memory = f"{R.GREEN}memory consolidated:{R.RESET} {report['insights']} insight(s) stored"
        else:
            memory = f"{R.GREY}memory: nothing to consolidate yet (needs at least 5 recent memories){R.RESET}"
        return f"{context}\n{memory}"

    def show_history(self, limit: int = 8) -> bool:
        """Prints the recent conversation of the current session. Returns False if there is none."""
        from ai.agents.session_manager import AgentSessionManager

        state = AgentSessionManager(self.session_id).get_session()
        if not state:
            return False
        entries = AgentSessionManager.extract_transcript(state, limit=limit)
        self.write(R.render_transcript(entries, self.session_id, state.get("user_request") or ""))
        return True

    def switch_pipeline(self, pipeline: str) -> None:
        new_orchestrator = self._build_orchestrator(pipeline)
        self.orchestrator.close()
        self.orchestrator = new_orchestrator
        self.pipeline = pipeline
        self.new_session()

    # ---------------------------------------------------------------- run

    def banner(self) -> str:
        model = getattr(self.orchestrator.llm_connector.llm, "model_name", "") or "?"
        return R.render_banner(str(model), self.pipeline.replace(".json", ""), self.session_id, os.getcwd())

    async def run_async(self, initial_message: Optional[str] = None) -> None:
        self.loop = asyncio.get_running_loop()
        self.io.loop = self.loop
        with patch_stdout(raw=True):
            self.write(self.banner())
            if self.full_access:
                self.write(f"{R.RED}  full access: tools run without asking for permission{R.RESET}")
            self.show_history()
            if initial_message:
                self.loop.call_soon(self.submit, initial_message)
            await self.app.run_async()
        await asyncio.get_running_loop().run_in_executor(None, self.orchestrator.close)
        print(f"{R.GREY}Session {self.session_id} saved. Resume with: ai agent --session-id {self.session_id}{R.RESET}")

    def run(self, initial_message: Optional[str] = None) -> None:
        asyncio.run(self.run_async(initial_message))


def run_agent_chat(prog, pipeline: str = "default.json", session_id: Optional[str] = None,
                   directory_manager=None, initial_message: Optional[str] = None, full_access: bool = False) -> None:
    """Entry point used by the CLI (``ai agent`` on an interactive terminal)."""
    app = AgentChatApp(prog, pipeline=pipeline, session_id=session_id, directory_manager=directory_manager,
                       full_access=full_access)
    app.run(initial_message)
