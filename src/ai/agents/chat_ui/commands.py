"""Slash commands for the agent chat UI.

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
from ai.services.locale_service import LocaleService

if TYPE_CHECKING:
    from ai.agents.chat_ui.app import AgentChatApp


def _t(key: str, /, **kwargs: object) -> str:
    """
    Translates a localized string key.

    Args:
        key: The localization key.
        **kwargs: Keyword arguments to format into the string.

    Returns:
        The translated string.
    """
    return LocaleService.get_instance().get(f"agents.chat_ui.commands.{key}", **kwargs)


@dataclass
class Command:
    """
    Represents a single slash command available in the chat UI.

    Attributes:
        name: The command name (e.g., "/help").
        help: A description of the command.
        handler: The callable function that executes the command logic.
        allowed_while_busy: If True, the command can be executed even if the agent is busy.
    """
    name: str
    help: str
    handler: Callable[["AgentChatApp", str], None]
    allowed_while_busy: bool = False


def _help(app: "AgentChatApp", arg: str) -> None:
    """
    Displays the help message listing all available commands and key bindings.

    Args:
        app: The AgentChatApp instance.
        arg: The argument passed to the command (unused in this implementation).
    """
    lines = [_t("help.commands", BOLD=BOLD, RESET=RESET)]
    commands = getattr(app, "commands", None) or COMMANDS
    for cmd in commands.values():
        if cmd.name not in COMMANDS:
            continue
        lines.append(f"  {GREEN}{cmd.name:<11}{RESET} {cmd.help}")
    shortcuts = [cmd for name, cmd in commands.items() if name not in COMMANDS]
    if shortcuts:
        lines += ["", _t("help.pipelines", BOLD=BOLD, RESET=RESET, GREY=GREY)]
        lines += [f"  {GREEN}{cmd.name:<11}{RESET} {cmd.help}" for cmd in shortcuts]
    lines += [
        "",
        _t("help.keys", BOLD=BOLD, RESET=RESET),
        ("  " + _t("help.key_enter", GREEN=GREEN, value1='enter', RESET=RESET)),
        ("  " + _t("help.key_newline", GREEN=GREEN, value1='ctrl+j', RESET=RESET)),
        ("  " + _t("help.key_interrupt", GREEN=GREEN, value1='esc', RESET=RESET)),
        ("  " + _t("help.key_interrupt_exit", GREEN=GREEN, value1='ctrl+c', RESET=RESET)),
        ("  " + _t("help.key_exit_empty", GREEN=GREEN, value1='ctrl+d', RESET=RESET)),
        ("  " + _t("help.key_attach_file", GREEN=GREEN, value1='@path', RESET=RESET)),
    ]
    app.write("\n".join(lines))


def _clear(app: "AgentChatApp", arg: str) -> None:
    """
    Clears the current chat session and starts a new one.

    Args:
        app: The AgentChatApp instance.
        arg: The argument passed to the command (unused).
    """
    app.new_session()
    app.write(_t("status.new_session_started", GREY=GREY, app=app.session_id[:8], RESET=RESET))


def _model(app: "AgentChatApp", arg: str) -> None:
    """
    Switches the active language model for the current session.

    If no argument is provided, it displays the currently active model.

    Args:
        app: The AgentChatApp instance.
        arg: The name of the model to switch to.
    """
    if not arg.strip():
        current = app.prog.models.active_model_name if app.prog.models else ""
        app.write(_t("status.model_usage_prompt", GREY=GREY, RESET=RESET, current=current.removesuffix('.json') or '?'))
        return
    app.switch_model(arg)


def _session(app: "AgentChatApp", arg: str) -> None:
    """
    Displays information about the current session, including ID, pipeline, and current working directory.

    Args:
        app: The AgentChatApp instance.
        arg: The argument passed to the command (unused).
    """
    app.write(_t("status.session_info", GREY=GREY, RESET=RESET, session_id=app.session_id, pipeline=app.pipeline, os=os.getcwd()))


def _resume(app: "AgentChatApp", arg: str) -> None:
    """
    Resumes a previous chat session.

    If no argument is provided, it lists recent sessions in the current directory.
    If an argument is provided, it attempts to switch to the specified session ID or index.

    Args:
        app: The AgentChatApp instance.
        arg: The session ID or index of the session to resume.
    """
    from ai.agents.session_manager import AgentSessionManager
    from ai.agents.chat_ui.session_picker import render_session_row, resolve_session_id

    sessions = AgentSessionManager.list_sessions_detailed(os.getcwd())
    arg = arg.strip()
    if not arg:
        if not sessions:
            app.write(_t("status.no_sessions_found", GREY=GREY, RESET=RESET))
            return
        lines = [_t("status.sessions_in_directory", BOLD=BOLD, RESET=RESET, GREY=GREY)]
        for idx, s in enumerate(sessions[:20], 1):
            marker = f"{GREEN}*{RESET}" if s.get("session_id") == app.session_id else " "
            lines.append(f"{GREEN}{idx:>2}{RESET}{marker}{render_session_row(s, False)}")
        if len(sessions) > 20:
            lines.append(_t("status.older_sessions_count", GREY=GREY, sessions=len(sessions) - 20, RESET=RESET))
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
        app.write(_t("status.session_no_state", GREY=GREY, target=target[:8], RESET=RESET))


def _pipeline(app: "AgentChatApp", arg: str) -> bool:
    """
    Shows or switches the active pipeline.

    If no argument is provided, it displays the current pipeline information.
    If an argument is provided, it attempts to switch to the specified pipeline.

    Args:
        app: The AgentChatApp instance.
        arg: The name of the pipeline to switch to.

    Returns:
        True if the pipeline was successfully switched, False otherwise.
    """
    arg = arg.strip()
    if not arg:
        app.write(_t("status.current_pipeline_info", GREY=GREY, RESET=RESET, pipeline=app.pipeline))
        return False
    try:
        app.switch_pipeline(arg)
        app.write(_t("status.pipeline_switched", GREY=GREY, RESET=RESET, arg=arg, app=app.session_id[:8]))
        return True
    except Exception as e:
        app.write(_t("error.pipeline_load_failed", RED=RED, arg=arg, e=e, RESET=RESET))
        return False


def _tools(app: "AgentChatApp", arg: str) -> None:
    """
    Lists the tools available to each agent currently in the pipeline.

    Args:
        app: The AgentChatApp instance.
        arg: The argument passed to the command (unused).
    """
    orch = app.orchestrator
    lines = []
    for agent in orch.agents.keys():
        tools = orch._allowed_tools(agent)
        lines.append(f"{BOLD}{agent}{RESET} {GREY}({len(tools)}){RESET}")
        lines.append("  " + ", ".join(tools) if tools else f"  {GREY}none{RESET}")
    app.write("\n".join(lines) or _t("status.no_agents_in_pipeline", GREY=GREY, RESET=RESET))


def _thoughts(app: "AgentChatApp", arg: str) -> None:
    """
    Toggles the visibility of the agent's internal thought process.

    Args:
        app: The AgentChatApp instance.
        arg: The argument passed to the command (unused).
    """
    config = ProgramConfig.get_current()
    value = not bool(config.get(ProgramSetting.AGENT_THOUGHT, False))
    config.set(ProgramSetting.AGENT_THOUGHT, value)
    app.write(_t("status.agent_thoughts_status", GREY=GREY, value1='shown' if value else 'hidden', RESET=RESET))


def _compact(app: "AgentChatApp", arg: str) -> None:
    """
    Compacts the chat history view.

    Args:
        app: The AgentChatApp instance.
        arg: The argument passed to the command (unused).
    """
    app.compact()


MEMORY_USAGE = (_t("status.memory_usage_prompt", GREY=GREY, RESET=RESET))


def _memory(app: "AgentChatApp", arg: str) -> None:
    """
    Manages the long-term memory of the current run.

    Supports listing memories, searching, viewing details, forgetting, restoring, and viewing conflict groups.

    Args:
        app: The AgentChatApp instance.
        arg: The command and arguments for memory operations (e.g., "search query", "forget id1,id2").
    """
    from ai.agents.chat_ui.renderer import terminal_width
    from ai.modules.vector_memory import memory_view as view

    ltm = getattr(app.orchestrator, "vector_memory", None)
    if ltm is None:
        app.write(_t("status.memory_disabled", GREY=GREY, RESET=RESET))
        return
    if not hasattr(ltm, "list_memories"):
        app.write(_t("status.memory_project_info", GREY=GREY, RESET=RESET))
        return
    width = terminal_width() - 2
    action, _, rest = arg.strip().partition(" ")
    action, rest = action.lower(), rest.strip()
    try:
        if action in ("", "all"):
            records = ltm.list_memories(include_inactive=action == "all", limit=20 if action == "all" else 12)
            app.write(view.render_list(records, _t("status.memory_list_all") if action == "all"
                                       else _t("status.memory_list_recent"), width, show_status=action == "all"))
            if action == "":
                app.write(MEMORY_USAGE)
        elif action == "search":
            if not rest:
                app.write(MEMORY_USAGE)
                return
            hits = ltm.search(rest, top_k=10, touch=False)
            app.write(view.render_list([{**h, "status": "active"} for h in hits], _t("status.memory_search_prompt", rest=rest), width))
        elif action == "show":
            record = ltm.get_memory(rest) if rest else None
            app.write(view.render_detail(record) if record else _t("error.memory_not_found", RED=RED, rest=rest, RESET=RESET))
        elif action in ("forget", "restore"):
            refs = rest.replace(",", " ").split()
            if not refs:
                app.write(MEMORY_USAGE)
                return
            done, unknown = (ltm.forget(refs) if action == "forget" else ltm.restore(refs))
            from ai.modules.vector_memory.vector_memory import short_id
            if done:
                verb = _t("status.memory_forgotten") if action == "forget" else _t("status.memory_restored")
                app.write(f"{GREEN}{verb}:{RESET} {', '.join(short_id(i) for i in done)}")
            if unknown:
                app.write(_t("error.memory_not_found_specific", RED=RED, RESET=RESET, unknown=', '.join(unknown)))
        elif action == "conflicts":
            app.write(view.render_groups(ltm.conflict_groups(), width))
        else:
            app.write(MEMORY_USAGE)
    except Exception as e:
        app.write(_t("error.memory_general", RED=RED, e=e, RESET=RESET))


def _exit(app: "AgentChatApp", arg: str) -> None:
    """
    Exits the application gracefully.

    Args:
        app: The AgentChatApp instance.
        arg: The argument passed to the command (unused).
    """
    app.exit()


COMMANDS: Dict[str, Command] = {c.name: c for c in [
    Command("/help", _t("help.command_list"), _help, True),
    Command("/model", _t("help.model_description"), _model),
    Command("/clear", _t("help.clear_description"), _clear),
    Command("/compact", _t("help.compact_description"), _compact),
    Command("/resume", _t("help.resume_description"), _resume),
    Command("/session", _t("help.session_description"), _session, True),
    Command("/pipeline", _t("help.pipeline_description"), _pipeline),
    Command("/tools", _t("help.tools_description"), _tools, True),
    Command("/thoughts", _t("help.thoughts_description"), _thoughts, True),
    Command("/memory", _t("help.memory_description"), _memory, True),
    Command("/exit", _t("help.quit_description"), _exit, True),
    Command("/quit", _t("help.quit_description"), _exit, True),
]}


# ---------------------------------------------------------------- pipeline shortcuts

_COMMAND_RE = re.compile(r"^/[A-Za-z0-9][\w-]*$")


def _shortcut_handler(pipeline: str) -> Callable[["AgentChatApp", str], None]:
    """
    Creates a command handler that switches to a specified pipeline and then submits an argument.

    Args:
        pipeline: The name of the pipeline to switch to.

    Returns:
        A callable function matching the command handler signature.
    """
    def handler(app: "AgentChatApp", arg: str) -> None:
        if _pipeline(app, pipeline) and arg.strip():
            app.submit(arg.strip())
    return handler


def _normalize_command(value) -> Optional[str]:
    """
    Normalizes a string input into a valid, prefixed command name.

    Args:
        value: The raw input string.

    Returns:
        A normalized command string starting with '/', or None if invalid.
    """
    if not isinstance(value, str) or not value.strip():
        return None
    command = value.strip()
    command = command if command.startswith("/") else "/" + command
    return command if _COMMAND_RE.match(command) else None


def pipeline_shortcuts(directory_manager=None) -> Dict[str, Command]:
    """
    Discovers and returns a dictionary of Command objects derived from pipeline configuration files.

    System pipelines are read first, followed by user pipelines. User pipelines can override system ones.
    Built-in commands always take precedence over pipeline shortcuts.

    Args:
        directory_manager: An optional instance of DirectoryManager to use for path resolution.

    Returns:
        A dictionary mapping command names (strings) to Command objects.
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
        description = str(entry.get("description") or "").strip() or _t("help.pipeline_shortcut_description", name=name)
        shortcuts[command] = Command(command, description, _shortcut_handler(name))
    return shortcuts