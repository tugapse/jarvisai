"""
``ai knowledge shell``: an interactive console over the knowledge base, no agent in between.

Plain text searches; commands start with ':' (or '/') and accept a result number in place of a
path: ``:show 3``, ``:links 3 in``, ``:doc 3 Usage``, ``:symbol Name``, ``:project ai``, ``:ask``.
``:ask`` hands the question and the current results to the knowledge agent (``ai knowledge query``).
"""

import subprocess
import sys
from dataclasses import dataclass
from typing import Callable, List, Optional

from ai.agents.chat_ui import renderer as R
from ai.agents.terminal_ui import TerminalUI
from ai.cli import knowledge_results_view as view
from ai.modules.knowledge.explorer import DIRECTIONS, KnowledgeExplorer
from ai.services.locale_service import LocaleService

COMMANDS = ("show", "links", "doc", "symbol", "project", "projects", "top", "ask", "help", "quit")
ALIASES = {"s": "show", "l": "links", "d": "doc", "sym": "symbol", "p": "project", "q": "quit", "exit": "quit",
           "h": "help", "?": "help", "a": "ask", "find": "symbol"}


def _t(key: str, /, **kwargs: object) -> str:
    return LocaleService.get_instance().get(f"cli.knowledge_shell.{key}", **kwargs)


@dataclass
class ShellCommand:
    """One parsed input line: ``name`` is a command, 'search', 'empty' or 'unknown'."""
    name: str
    args: List[str]
    text: str = ""


def parse_line(line: str) -> ShellCommand:
    """
    Parses one line of the shell. ':cmd args' (or '/cmd args') is a command, a bare number shows
    that result, anything else is a search.
    """
    line = (line or "").strip()
    if not line:
        return ShellCommand("empty", [])
    if line[0] in ":/":
        head, _, rest = line[1:].strip().partition(" ")
        name = ALIASES.get(head.lower(), head.lower())
        rest = rest.strip()
        if name not in COMMANDS:
            return ShellCommand("unknown", [head], rest)
        return ShellCommand(name, rest.split() if rest else [], rest)
    if line.lstrip("#").isdigit():
        return ShellCommand("show", [line], line)
    return ShellCommand("search", [], line)


def agent_command(prompt: str) -> List[str]:
    """The command that runs the knowledge agent on ``prompt`` with this same installation."""
    return [sys.executable, "-m", "ai.main", "knowledge", "query", prompt]


class KnowledgeShell:
    """Runs parsed commands against a KnowledgeExplorer and prints the rendered results."""

    def __init__(self, explorer: KnowledgeExplorer, out: Callable[[str], None] = print,
                 run_agent: Optional[Callable[[List[str]], int]] = None):
        self.explorer = explorer
        self.out = out
        self.run_agent = run_agent or (lambda cmd: subprocess.call(cmd))

    def handle(self, line: str) -> bool:
        """Runs one line. False when the shell should stop."""
        cmd = parse_line(line)
        handler = getattr(self, f"_cmd_{cmd.name}", None)
        if handler is None:
            return True
        return handler(cmd) is not False

    # ------------------------------------------------------------------ commands

    def _cmd_empty(self, cmd: ShellCommand) -> None:
        pass

    def _cmd_unknown(self, cmd: ShellCommand) -> None:
        self.out(_t("error.unknown_command", RED=R.RED, RESET=R.RESET, GREY=R.GREY,
                    command=cmd.args[0] if cmd.args else ""))

    def _cmd_quit(self, cmd: ShellCommand) -> bool:
        return False

    def _cmd_help(self, cmd: ShellCommand) -> None:
        self.out(_t("status.help", BOLD=R.BOLD, GREY=R.GREY, CYAN=R.CYAN, RESET=R.RESET))

    def _cmd_search(self, cmd: ShellCommand) -> None:
        hits = self.explorer.search(cmd.text)
        self.out(view.render_hits(hits, cmd.text, semantic=self.explorer.semantic(), project=self.explorer.project))

    def _needs_ref(self, cmd: ShellCommand) -> Optional[str]:
        if not cmd.args:
            self.out(_t("error.missing_argument", RED=R.RED, RESET=R.RESET, command=cmd.name))
            return None
        return cmd.args[0]

    def _cmd_show(self, cmd: ShellCommand) -> None:
        ref = self._needs_ref(cmd)
        if ref is None:
            return
        card = self.explorer.show(ref)
        self.out(view.render_component(card) if card else view.render_not_found(ref))

    def _cmd_links(self, cmd: ShellCommand) -> None:
        ref = self._needs_ref(cmd)
        if ref is None:
            return
        direction = cmd.args[1].lower() if len(cmd.args) > 1 else "both"
        if direction not in DIRECTIONS:
            self.out(_t("error.bad_direction", RED=R.RED, RESET=R.RESET, direction=direction))
            return
        res = self.explorer.links(ref, direction)
        self.out(view.render_links(res) if res else view.render_not_found(ref))

    def _cmd_doc(self, cmd: ShellCommand) -> None:
        ref = self._needs_ref(cmd)
        if ref is None:
            return
        section = " ".join(cmd.args[1:]) or None
        res = self.explorer.doc(ref, section)
        self.out(view.render_doc(res) if res else view.render_no_doc(ref))

    def _cmd_symbol(self, cmd: ShellCommand) -> None:
        name = self._needs_ref(cmd)
        if name is None:
            return
        self.out(view.render_symbols(self.explorer.symbol(name), name))

    def _cmd_projects(self, cmd: ShellCommand) -> None:
        self.out(view.render_projects(self.explorer.projects(), self.explorer.project))

    def _cmd_project(self, cmd: ShellCommand) -> None:
        if not cmd.args:
            self._cmd_projects(cmd)
            return
        if not self.explorer.set_project(cmd.text):
            self.out(view.render_unknown_project(cmd.text, self.explorer.projects()))
            return
        self.out(_t("status.scope_set", GREY=R.GREY, RESET=R.RESET,
                    scope=self.explorer.project or _t("label.all_projects")))

    def _cmd_top(self, cmd: ShellCommand) -> None:
        if not cmd.args or not self.explorer.set_top_k(cmd.args[0]):
            self.out(_t("error.bad_top", RED=R.RED, RESET=R.RESET))
            return
        self.out(_t("status.top_set", GREY=R.GREY, RESET=R.RESET, top=self.explorer.top_k))

    def _cmd_ask(self, cmd: ShellCommand) -> None:
        prompt = self.explorer.ask_prompt(cmd.text)
        if not prompt:
            self.out(_t("error.ask_needs_question", RED=R.RED, RESET=R.RESET))
            return
        self.out(_t("status.asking_agent", GREY=R.GREY, RESET=R.RESET))
        self.run_agent(agent_command(prompt))
        self.out(_t("status.back_in_shell", GREY=R.GREY, RESET=R.RESET))

    # ------------------------------------------------------------------ loop

    def prompt_text(self) -> str:
        scope = self.explorer.project or _t("label.all_projects")
        return f"kb {scope}> "

    def run(self, read: Optional[Callable[[str], str]] = None) -> None:
        """Reads lines until :quit, Ctrl+D or Ctrl+C at an empty prompt."""
        self.out(_t("status.welcome", BOLD=R.BOLD, GREY=R.GREY, RESET=R.RESET,
                    PRIMARY=TerminalUI.PRIMARY, projects=len(self.explorer.projects()),
                    mode=_t("label.mode_semantic") if self.explorer.semantic() else _t("label.mode_keyword")))
        read = read or _line_reader()
        while True:
            try:
                line = read(self.prompt_text())
            except (EOFError, KeyboardInterrupt):
                self.out("")
                return
            try:
                if not self.handle(line):
                    return
            except KeyboardInterrupt:
                self.out("")
            self.out("")


def _line_reader() -> Callable[[str], str]:
    """prompt_toolkit with history on a terminal, else plain input()."""
    if sys.stdin.isatty() and sys.stdout.isatty():
        try:
            from prompt_toolkit import PromptSession
            from prompt_toolkit.history import InMemoryHistory
            session = PromptSession(history=InMemoryHistory())
            return lambda text: session.prompt(text)
        except Exception:
            pass
    return input
