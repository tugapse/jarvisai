"""
Slash commands for the agent chat UI.

Each command is ``handler(app, arg) -> None``. Handlers run on the UI loop and
print through ``app.write``.
"""

import glob
import json
import os
import re
import uuid
from dataclasses import dataclass
from typing import TYPE_CHECKING, Callable, Dict, Optional

from ai.config import ProgramConfig, ProgramSetting
from ai.agents.chat_ui.renderer import BOLD, GREY, RED, RESET, GREEN

if TYPE_CHECKING:
    from ai.agents.chat_ui.app import AgentChatApp


@dataclass
class Command:
    name: str
    help: str
    handler: Callable[["AgentChatApp", str], None]
    allowed_while_busy: bool = False


def _help(app: "AgentChatApp", arg: str) -> None:
    lines = [f"{BOLD}Commands{RESET}"]
    commands = getattr(app, "commands", None) or COMMANDS
    for cmd in commands.values():
        if cmd.name not in COMMANDS:
            continue
        lines.append(f"  {GREEN}{cmd.name:<11}{RESET} {cmd.help}")
    shortcuts = [cmd for name, cmd in commands.items() if name not in COMMANDS]
    if shortcuts:
        lines += ["", f"{BOLD}Pipelines{RESET} {GREY}(switch to it; text after the command is sent as the first message){RESET}"]
        lines += [f"  {GREEN}{cmd.name:<11}{RESET} {cmd.help}" for cmd in shortcuts]
    lines += [
        "",
        f"{BOLD}Keys{RESET}",
        f"  {GREEN}{'enter':<11}{RESET} send (queued if the agent is busy)",
        f"  {GREEN}{'ctrl+j':<11}{RESET} newline (also alt+enter)",
        f"  {GREEN}{'esc':<11}{RESET} interrupt the running turn",
        f"  {GREEN}{'ctrl+c':<11}{RESET} interrupt the running turn; exit when idle",
        f"  {GREEN}{'ctrl+d':<11}{RESET} exit on an empty line",
        f"  {GREEN}{'@path':<11}{RESET} attach a file (tab completes)",
    ]
    app.write("\n".join(lines))


def _clear(app: "AgentChatApp", arg: str) -> None:
    app.new_session()
    app.write(f"{GREY}Started a new session {app.session_id[:8]}.{RESET}")


def _model(app: "AgentChatApp", arg: str) -> None:
    if not arg.strip():
        current = app.prog.models.active_model_name if app.prog.models else ""
        app.write(f"{GREY}model{RESET} {current.removesuffix('.json') or '?'}\n"
                  f"{GREY}Usage: /model <config> (see: ai models list){RESET}")
        return
    app.switch_model(arg)


def _session(app: "AgentChatApp", arg: str) -> None:
    app.write(f"{GREY}session{RESET} {app.session_id}\n{GREY}pipeline{RESET} {app.pipeline}\n{GREY}cwd{RESET} {os.getcwd()}")


def _resume(app: "AgentChatApp", arg: str) -> None:
    from ai.agents.session_manager import AgentSessionManager
    from ai.agents.chat_ui.session_picker import render_session_row, resolve_session_id

    sessions = AgentSessionManager.list_sessions_detailed(os.getcwd())
    arg = arg.strip()
    if not arg:
        if not sessions:
            app.write(f"{GREY}No saved sessions for this directory.{RESET}")
            return
        lines = [f"{BOLD}Sessions in this directory{RESET} {GREY}(/resume <n|id>){RESET}"]
        for idx, s in enumerate(sessions[:20], 1):
            marker = f"{GREEN}*{RESET}" if s.get("session_id") == app.session_id else " "
            lines.append(f"{GREEN}{idx:>2}{RESET}{marker}{render_session_row(s, False)}")
        if len(sessions) > 20:
            lines.append(f"{GREY}   … {len(sessions) - 20} older sessions{RESET}")
        app.write("\n".join(lines))
        return

    if arg.isdigit() and 1 <= int(arg) <= len(sessions):
        target = sessions[int(arg) - 1]["session_id"]
    else:
        try:
            target = resolve_session_id(sessions, arg) or arg  # full ids work even if unlisted
        except ValueError as e:
            app.write(f"{RED}{e}{RESET}")
            return
    app.switch_session(target)
    if not app.show_history():
        app.write(f"{GREY}Session {target[:8]} has no saved state yet; your next message starts it.{RESET}")


def _pipeline(app: "AgentChatApp", arg: str) -> bool:
    """Shows or switches the pipeline. Returns True when it switched."""
    arg = arg.strip()
    if not arg:
        app.write(f"{GREY}Current pipeline:{RESET} {app.pipeline}  {GREY}(/pipeline <name> to switch){RESET}")
        return False
    try:
        app.switch_pipeline(arg)
        app.write(f"{GREY}Pipeline switched to{RESET} {arg}{GREY}; started a new session {app.session_id[:8]}.{RESET}")
        return True
    except Exception as e:
        app.write(f"{RED}✗ Could not load pipeline '{arg}': {e}{RESET}")
        return False


def _tools(app: "AgentChatApp", arg: str) -> None:
    orch = app.orchestrator
    lines = []
    for agent in orch.agents.keys():
        tools = orch._allowed_tools(agent)
        lines.append(f"{BOLD}{agent}{RESET} {GREY}({len(tools)}){RESET}")
        lines.append("  " + ", ".join(tools) if tools else f"  {GREY}none{RESET}")
    app.write("\n".join(lines) or f"{GREY}No agents in pipeline.{RESET}")


def _thoughts(app: "AgentChatApp", arg: str) -> None:
    config = ProgramConfig.get_current()
    value = not bool(config.get(ProgramSetting.AGENT_THOUGHT, False))
    config.set(ProgramSetting.AGENT_THOUGHT, value)
    app.write(f"{GREY}Agent thoughts {'shown' if value else 'hidden'}.{RESET}")


def _compact(app: "AgentChatApp", arg: str) -> None:
    app.compact()


MEMORY_USAGE = (f"{GREY}Usage: /memory [all] · /memory search TEXT · /memory show ID · /memory forget ID... · "
                f"/memory restore ID... · /memory conflicts{RESET}")


def _memory(app: "AgentChatApp", arg: str) -> None:
    """Long-term memory of this run: recent memories, search, details, forget/restore, similar groups."""
    from ai.agents.chat_ui.renderer import terminal_width
    from ai.modules.vector_memory import memory_view as view

    ltm = getattr(app.orchestrator, "vector_memory", None)
    if ltm is None:
        app.write(f"{GREY}Long-term memory is disabled.{RESET}")
        return
    if not hasattr(ltm, "list_memories"):
        app.write(f"{GREY}This pipeline reads the memory of all projects; manage one with: ai memory (in its folder).{RESET}")
        return
    width = terminal_width() - 2
    action, _, rest = arg.strip().partition(" ")
    action, rest = action.lower(), rest.strip()
    try:
        if action in ("", "all"):
            records = ltm.list_memories(include_inactive=action == "all", limit=20 if action == "all" else 12)
            app.write(view.render_list(records, "All memories (newest first)" if action == "all"
                                       else "Recent memories", width, show_status=action == "all"))
            if action == "":
                app.write(MEMORY_USAGE)
        elif action == "search":
            if not rest:
                app.write(MEMORY_USAGE)
                return
            hits = ltm.search(rest, top_k=10, touch=False)
            app.write(view.render_list([{**h, "status": "active"} for h in hits], f"Memories about '{rest}'", width))
        elif action == "show":
            record = ltm.get_memory(rest) if rest else None
            app.write(view.render_detail(record) if record else f"{RED}No memory '{rest}'.{RESET}")
        elif action in ("forget", "restore"):
            refs = rest.replace(",", " ").split()
            if not refs:
                app.write(MEMORY_USAGE)
                return
            done, unknown = (ltm.forget(refs) if action == "forget" else ltm.restore(refs))
            from ai.modules.vector_memory.vector_memory import short_id
            if done:
                verb = "Forgotten" if action == "forget" else "Restored"
                app.write(f"{GREEN}{verb}:{RESET} {', '.join(short_id(i) for i in done)}")
            if unknown:
                app.write(f"{RED}Not found:{RESET} {', '.join(unknown)}")
        elif action == "conflicts":
            app.write(view.render_groups(ltm.conflict_groups(), width))
        else:
            app.write(MEMORY_USAGE)
    except Exception as e:
        app.write(f"{RED}✗ Memory: {e}{RESET}")


def _exit(app: "AgentChatApp", arg: str) -> None:
    app.exit()


COMMANDS: Dict[str, Command] = {c.name: c for c in [
    Command("/help", "show commands and keys", _help, True),
    Command("/model", "show or switch the model (config name)", _model),
    Command("/clear", "start a fresh session", _clear),
    Command("/compact", "compress the context and consolidate memory", _compact),
    Command("/resume", "list or resume saved sessions", _resume),
    Command("/session", "show the current session", _session, True),
    Command("/pipeline", "show or switch the agent pipeline", _pipeline),
    Command("/tools", "list tools available to each agent", _tools, True),
    Command("/thoughts", "toggle display of agent reasoning", _thoughts, True),
    Command("/memory", "long-term memory: recent, search, show, forget, restore, conflicts", _memory, True),
    Command("/exit", "quit the chat", _exit, True),
    Command("/quit", "quit the chat", _exit, True),
]}


# ---------------------------------------------------------------- pipeline shortcuts

_COMMAND_RE = re.compile(r"^/[A-Za-z0-9][\w-]*$")


def _shortcut_handler(pipeline: str) -> Callable[["AgentChatApp", str], None]:
    def handler(app: "AgentChatApp", arg: str) -> None:
        if _pipeline(app, pipeline) and arg.strip():
            app.submit(arg.strip())
    return handler


def _normalize_command(value) -> Optional[str]:
    if not isinstance(value, str) or not value.strip():
        return None
    command = value.strip()
    command = command if command.startswith("/") else "/" + command
    return command if _COMMAND_RE.match(command) else None


def pipeline_shortcuts(directory_manager=None) -> Dict[str, Command]:
    """
    Slash commands declared by pipelines: a pipeline file with ``"command": "/name"`` gets a
    ``/name`` command that switches the chat to it; its ``description`` is the command's help.

    System pipelines are read first, then user ones: a user file overrides the system file of the
    same name key by key (a user copy without ``command`` keeps the system's shortcut; an empty
    ``"command": ""`` removes it). Built-in commands always win over a shortcut with their name.
    """
    try:
        from ai.services.directory_manager import DirectoryManager
        dm = directory_manager or DirectoryManager()
        directories = [dm.get_system_pipelines_directory(), dm.get_user_pipelines_directory()]
    except Exception:
        return {}

    found: Dict[str, dict] = {}
    for directory in directories:
        for path in sorted(glob.glob(os.path.join(directory, "*.json"))):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
            except (OSError, ValueError):
                continue
            if not isinstance(data, dict):
                continue
            entry = found.setdefault(os.path.splitext(os.path.basename(path))[0], {})
            for key in ("command", "description"):
                if key in data:
                    entry[key] = data[key]

    shortcuts: Dict[str, Command] = {}
    for name, entry in sorted(found.items()):
        command = _normalize_command(entry.get("command"))
        if command is None or command in COMMANDS or command in shortcuts:
            continue
        description = str(entry.get("description") or "").strip() or f"switch to the {name} pipeline"
        shortcuts[command] = Command(command, description, _shortcut_handler(name))
    return shortcuts
