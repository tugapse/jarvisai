"""Agent runs over HTTP: the same pipelines, tasks and tools as ``ai agent``, driven by a web client.

One run at a time: it shares the server's loaded model. A run is a background thread that
runs ``AgentOrchestrator.run_loop``; its events go to an append-only log (each with a ``seq``)
that any number of SSE streams read and replay. Closing a stream never stops the run: only a
cancel does. The log of the last run is kept until the next run starts. Tools on the HIL list
wait for the client's decision (``answer_permission``) and are denied after
``PERMISSION_TIMEOUT`` seconds, so nothing gated runs unattended.
"""

import os
import re
import threading
import time
import uuid
from types import SimpleNamespace
from typing import Any, Dict, List, Optional

import ai.functions as func
from ai.modules.server.relay_fallback import notice_text, set_fallback_notifier
from ai.agents.response_stream import ResponseStream
from ai.agents.agent_io import (AgentEvent, AgentIO, PERMISSION_ALWAYS, PERMISSION_NO,
                                PERMISSION_YES)
from ai.config import ProgramSetting
from ai.services.directory_manager import DirectoryManager
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    """Translates a locale key using the LocaleService instance."""
    return LocaleService.get_instance().get(f"modules.server.services.agent_runs.{key}", **kwargs)


PERMISSION_TIMEOUT = 600
DEFAULT_TOTP_TOOLS = ["execute_command", "delete_file"]
_ANSI = re.compile(r"\x1b\[[0-9;]*m")
_DECISIONS = {"yes": PERMISSION_YES, "no": PERMISSION_NO, "always": PERMISSION_ALWAYS}


ACTION_RUN = "run"
ACTION_COMPACT = "compact"  # compact the session instead of running a turn


FALLBACK_NOTICE_SECONDS = 60.0  # an agent run repeats the fallback notice at most this often


def _fallback_reporter(run: "AgentRun") -> callable:
    """
    Creates a reporter function that emits an 'info' event to the run's log when a model
    call was answered by the local fallback model, throttling repeated notices.

    Args:
        run: The AgentRun instance to report events to.

    Returns:
        A callable function that accepts a notice dictionary.
    """
    last = {"at": 0.0, "key": None}

    def report(notice: Dict[str, Any]) -> None:
        """Reports the fallback notice if it meets throttling criteria."""
        key = (notice.get("relay"), notice.get("model"), bool(notice.get("trimmed")))
        now = time.monotonic()
        if key == last["key"] and now - last["at"] < FALLBACK_NOTICE_SECONDS:
            return
        last.update(at=now, key=key)
        run.put({"type": "info", "agent": None, "text": notice_text(notice), "data": {"relay_fallback": notice}})
    return report


class AgentApiError(Exception):
    """
    Represents an error returned by the agent server that the client should handle,
    typically mapping to an HTTP status code.

    Attributes:
        status: The HTTP status code to return.
        detail: A descriptive string of the error.
    """

    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status, self.detail = status, detail


class WebAgentIO(AgentIO):
    """
    Implements AgentIO for web clients. It sends orchestrator events to a run's log
    and blocks execution while waiting for permission answers from the HTTP client.

    A question to the user ends the turn (``awaiting_user``); the answer comes as a new run.
    """
    blocking_user_input = False

    def __init__(self, run: "AgentRun"):
        """
        Initializes the WebAgentIO interface for a specific AgentRun.

        Args:
            run: The AgentRun instance this IO object will interact with.
        """
        self.run = run

    def emit(self, event: AgentEvent) -> None:
        """
        Emits an AgentEvent into the run's log. Resets the answer stream if the event
        is an LLM request.

        Args:
            event: The AgentEvent to emit.
        """
        if getattr(event.type, "value", str(event.type)) == "llm_request":
            self.run.answer.reset()  # a new model call: its answer starts from nothing
        self.run.put({"type": getattr(event.type, "value", str(event.type)), "agent": event.agent,
                      "text": event.text, "data": _jsonable(event.data)})

    def request_permission(self, tool: str, params: Dict[str, Any]) -> str:
        """
        Requests permission from the client to use a specific tool. Blocks until a decision
        is received or the timeout is reached.

        Args:
            tool: The name of the tool being requested.
            params: The parameters for the tool call.

        Returns:
            The decision received from the client ("yes", "no", or "always").

        Raises:
            If the permission times out, an 'info' event is logged, and the timeout decision is returned.
        """
        from ai.agents.tool_preview import describe_tool_request

        request_id = uuid.uuid4().hex[:12]
        needs_totp = self.run.needs_totp(tool)
        waiter = {"event": threading.Event(), "decision": PERMISSION_NO, "tool": tool, "needs_totp": needs_totp,
                  "params": _jsonable(params)}
        self.run.pending[request_id] = waiter
        self.run.put({"type": "permission", "request_id": request_id, "tool": tool,
                      "params": _jsonable(params), "needs_totp": needs_totp,
                      "preview": [_ANSI.sub("", line) for line in describe_tool_request(tool, params)]})
        answered = waiter["event"].wait(PERMISSION_TIMEOUT)
        self.run.pending.pop(request_id, None)
        if not answered:
            self.run.put({"type": "info", "agent": None, "text": _t("error.permission_timed_out", tool=tool),
                          "data": {"request_id": request_id}})
        return waiter["decision"]


class AgentRun:
    """
    Manages the state of a single agent execution run. It holds the event log, tracks
    pending permissions, and manages the orchestrator thread.

    Attributes:
        run_id: A unique identifier for this run.
        pipeline: The pipeline configuration used for this run.
        started: Timestamp when the run began.
        totp_tools: Set of tools requiring TOTP approval.
        session_id: The ID of the session this run is operating on.
        cwd: The working directory for the run.
        model: The model ID used by this run.
        prompt: The initial prompt provided to the run.
        events: An append-only list of all events in the run log.
        closed: Flag indicating if the log is complete (set after the final 'done' event).
        _cond: A threading.Condition used for thread synchronization on the event log.
        pending: Dictionary tracking tool permission requests awaiting client response.
        orchestrator: The AgentOrchestrator instance driving the run logic.
        lease: The BrainHub lease object holding the model resource for this run.
        finished: A threading.Event set when the run completes.
        finished_at: Timestamp when the run finished.
        reason: The reason for the run's completion (e.g., "done", "error").
        answer: A ResponseStream tracking the live text output of the LLM.
    """

    def __init__(self, session_id: str, totp_tools: Optional[set] = None, pipeline: str = "default",
                 cwd: str = "", model: Optional[str] = None, prompt: str = ""):
        self.run_id = uuid.uuid4().hex[:12]
        self.pipeline = pipeline
        self.started = time.time()
        self.totp_tools = totp_tools or set()
        self.session_id = session_id
        self.cwd, self.model, self.prompt = cwd, model, prompt
        self.events: List[dict] = []  # append-only; events[i]["seq"] == i + 1
        self.closed = False  # no more events (set after the final ``done``)
        self._cond = threading.Condition()
        self.pending: Dict[str, dict] = {}
        self.orchestrator = None
        self.lease = None  # the BrainHub lease on the model this run uses, released when it ends
        self.finished = threading.Event()
        self.finished_at: Optional[float] = None
        self.reason: Optional[str] = None
        self.answer = ResponseStream()  # the live text of the answer, out of the raw tokens

    def on_token(self, token: Any) -> None:
        """
        Handles an incoming model token. It emits a 'token' event and updates the
        live answer stream, emitting an 'answer_token' event if text is generated.

        Args:
            token: The token received from the LLM.
        """
        text = str(token)
        self.put({"type": "token", "text": text})
        answer = self.answer.feed(text)
        if answer:
            self.put({"type": "answer_token", "text": answer})

    def needs_totp(self, tool: str) -> bool:
        """
        Checks if the specified tool requires TOTP approval before execution.

        Args:
            tool: The name of the tool.

        Returns:
            True if the tool is in the configured TOTP list, False otherwise.
        """
        return tool in self.totp_tools

    @property
    def last_seq(self) -> int:
        """Returns the sequence number of the last event logged."""
        return len(self.events)

    def put(self, event: Optional[dict]) -> None:
        """
        Appends a new event to the run log. If the event is None, it signals the log is closed.

        Args:
            event: The event dictionary to append, or None to signal closure.
        """
        with self._cond:
            if event is None:
                self.closed = True
            else:
                event = dict(event, seq=len(self.events) + 1)
                if event.get("type") == "done":
                    self.reason = event.get("reason")
                self.events.append(event)
            self._cond.notify_all()

    def events_after(self, after: int, timeout: float) -> tuple:
        """
        Retrieves events from the log that occurred after a specified sequence number,
        waiting up to a timeout for new events.

        Args:
            after: The sequence number to start retrieving events from (inclusive).
            timeout: The maximum time to wait for new events.

        Returns:
            A tuple containing:
            - events: A list of event dictionaries with seq > after.
            - closed: A boolean indicating if the log is complete and all events have been returned.
        """
        after = max(0, int(after or 0))
        with self._cond:
            if len(self.events) <= after and not self.closed:
                self._cond.wait(timeout)
            return self.events[after:], self.closed

    def cancel(self) -> None:
        """
        Stops the run gracefully. It signals the orchestrator to cancel and unblocks
        any tools currently waiting for permission by setting their decision to 'no'.
        """
        if self.orchestrator is not None:
            self.orchestrator.cancel()
        for request_id, waiter in list(self.pending.items()):  # unblock a tool waiting for approval
            waiter["decision"] = PERMISSION_NO
            waiter["event"].set()
            self.put({"type": "permission_answered", "request_id": request_id,
                      "data": {"decision": "no", "cancelled": True}})


class AgentRunService:
    """
    Manages the lifecycle of multiple concurrent agent runs. It handles starting,
    tracking, and controlling runs, ensuring resource limits are respected while
    sharing a single loaded model across active runs.

    Attributes:
        brain_hub: The BrainHub instance managing model leases and state.
        config: The application configuration object.
        modules: A dictionary of available modules.
        totp: The TotpGuard instance for managing two-factor authentication.
        runs: A dictionary mapping run IDs to AgentRun instances.
        attached: An AttachedSessionHub instance, preventing runs from taking sessions already in use.
        _lock: A threading.Lock to ensure thread-safe access to the 'runs' dictionary.
    """

    def __init__(self, brain_hub, config, modules=None, totp=None):
        """
        Initializes the AgentRunService.

        Args:
            brain_hub: The BrainHub instance.
            config: The configuration object.
            modules: Optional dictionary of modules.
            totp: Optional TotpGuard instance.
        """
        self.brain_hub = brain_hub
        self.config = config
        self.modules = modules
        self.totp = totp  # TotpGuard; when enabled, approving TOTP tools needs a code
        self.runs: Dict[str, AgentRun] = {}  # by run id, oldest first; finished ones kept a while
        self.attached = None  # AttachedSessionHub: sessions the CLI runs; a run must not take them
        self._lock = threading.Lock()
        if hasattr(brain_hub, "add_cancel_hook"):
            brain_hub.add_cancel_hook(self.cancel_all)  # a forced swap stops the runs on the freed models

    def active(self) -> List[AgentRun]:
        """
        Returns a list of all AgentRun instances that are currently in progress.

        Returns:
            A list of active AgentRun objects, ordered oldest first.
        """
        return [r for r in list(self.runs.values()) if not r.finished.is_set()]

    @property
    def busy(self) -> bool:
        """Checks if there are any active runs currently executing."""
        return bool(self.active())

    @property
    def current(self) -> Optional[AgentRun]:
        """
        Returns the newest run in progress. If no runs are active, it returns the
        newest finished run, or None if no runs have ever started.

        Returns:
            The newest AgentRun, or None.
        """
        runs = list(self.runs.values())
        active = [r for r in runs if not r.finished.is_set()]
        return (active or runs or [None])[-1]

    def max_runs(self) -> int:
        """
        Determines the maximum number of concurrent runs allowed, defaulting to DEFAULT_MAX_RUNS
        if configuration is missing or invalid.

        Returns:
            The maximum allowed number of concurrent runs.
        """
        value = self.config.get(ProgramSetting.SERVER_AGENT_MAX_RUNS) if self.config else None
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            return DEFAULT_MAX_RUNS
        return value

    def uses_pipeline(self, name: str) -> bool:
        """
        Checks if any currently active run is using the specified pipeline name.

        Args:
            name: The name of the pipeline to check for.

        Returns:
            True if an active run uses this pipeline, False otherwise.
        """
        return any(r.pipeline == name for r in self.active())

    def _prune(self) -> None:
        """
        Removes finished runs from the active tracking dictionary if they are older
        than RETAIN_FINISHED_SECONDS or if the total number of finished runs exceeds
        RETAIN_FINISHED_RUNS.
        """
        now = time.time()
        finished = [r for r in self.runs.values() if r.finished.is_set()]
        for i, run in enumerate(finished):
            too_old = run.finished_at is not None and now - run.finished_at > RETAIN_FINISHED_SECONDS
            too_many = i < len(finished) - RETAIN_FINISHED_RUNS
            if too_old or too_many:
                self.runs.pop(run.run_id, None)

    # --- catalogue --------------------------------------------------------------------

    @staticmethod
    def list_pipelines() -> List[dict]:
        """
        Scans system and user directories to list all available agent pipelines.

        Each pipeline entry includes metadata like source, title, description,
        and the agents/tools defined within it.

        Returns:
            A list of dictionaries, each representing a pipeline.
        """
        import json

        directory = DirectoryManager()
        found: Dict[str, dict] = {}
        for source, folder in (("system", directory.get_system_pipelines_directory()),
                               ("user", directory.get_user_pipelines_directory())):
            if not os.path.isdir(folder):
                continue
            for filename in sorted(os.listdir(folder)):
                if not filename.endswith(".json") or filename.startswith("."):
                    continue  # editor swap and backup files
                try:
                    with open(os.path.join(folder, filename), encoding="utf-8") as f:
                        data = json.load(f)
                except Exception as e:
                    func.log(f"Agent API: skipping pipeline {filename}: {e}", level="WARN")
                    continue
                found[filename[:-5]] = {
                    "name": filename[:-5],
                    # user: the user's own file; has_default: deleting it brings a system default back
                    "source": source,
                    "has_default": source == "user" and filename[:-5] in found,
                    "title": data.get("name", filename[:-5]),
                    "description": data.get("description", ""),
                    "entry_point": data.get("entry_point"),
                    # The slash command clients switch to this pipeline with ("/plan"), as in the TUI.
                    "command": data.get("command") or None,
                    "agents": [{"name": name, "tools": agent.get("tools", [])}
                               for name, agent in (data.get("agents") or {}).items()],
                }
        return [found[k] for k in sorted(found)]

    @staticmethod
    def tasks_directory() -> str:
        """
        Returns the absolute path to the user's task template directory.

        Returns:
            The path string to the user task folder.
        """
        return os.path.join(DirectoryManager().get_user_directory(), "task")

    @classmethod
    def list_tasks(cls) -> List[dict]:
        """
        Scans the user's task directory for all Markdown files.

        Each task is returned as a dictionary containing its name, derived from the
        file path relative to the task root.

        Returns:
            A list of dictionaries, each representing a task template.
        """
        root = cls.tasks_directory()
        tasks = []
        if os.path.isdir(root):
            for dirpath, dirnames, filenames in os.walk(root):
                dirnames[:] = sorted(d for d in dirnames if not d.startswith("."))
                for filename in sorted(filenames):
                    if filename.endswith(".md"):
                        rel = os.path.relpath(os.path.join(dirpath, filename), root)
                        tasks.append({"name": rel[:-3].replace(os.sep, "/")})
        return tasks

    @classmethod
    def read_task(cls, name: str) -> str:
        """
        Reads the content of a specific task template file.

        Args:
            name: The name of the task (e.g., "my_task/template").

        Returns:
            The full content of the task file as a string.

        Raises:
            AgentApiError: If the task file cannot be found.
        """
        path = _inside(cls.tasks_directory(), f"{name.removesuffix('.md')}.md")
        if path is None or not os.path.isfile(path):
            raise AgentApiError(404, _t("error.task_not_found", name=name))
        with open(path, encoding="utf-8") as f:
            return f.read()

    def workspace_root(self) -> str:
        """
        Determines and returns the root directory for all agent workspaces.

        This defaults to SERVER_AGENT_WORKDIR if set in config, otherwise it uses
        a system-specific workspace directory. The directory is created if it does not exist.

        Returns:
            The absolute path to the workspace root directory.
        """
        root = (self.config.get(ProgramSetting.SERVER_AGENT_WORKDIR) if self.config else None) \
            or os.path.join(DirectoryManager().get_system_dir(), "workspace")
        root = os.path.realpath(os.path.expanduser(root))
        os.makedirs(root, exist_ok=True)
        return root

    def _workspace_path(self, relative: Optional[str]) -> str:
        """
        Calculates the absolute path for a given relative path within the workspace root.

        Args:
            relative: The path relative to the workspace root.

        Returns:
            The absolute path within the workspace.

        Raises:
            AgentApiError: If the relative path attempts to escape the workspace root.
        """
        root = self.workspace_root()
        path = _inside(root, (relative or "").strip().rstrip("/") or ".")
        if path is None:
            raise AgentApiError(400, _t("error.workspace_path_out_of_bounds", root=root))
        return path

    def list_workspace(self, relative: Optional[str]) -> dict:
        """
        Lists the contents (files and folders) of a specified workspace directory.

        Args:
            relative: The path relative to the workspace root. Defaults to '.' for the root.

        Returns:
            A dictionary containing the path, its parent, and a list of entries.

        Raises:
            AgentApiError: If the path is not absolute, not found, or not a directory.
        """
        path = self._workspace_path(relative)
        if not os.path.isdir(path):
            raise AgentApiError(404, _t("error.folder_not_found", relative=relative or '.'))
        entries = _scan(path, hidden=False, follow_links=False)  # a link could point outside the workspace
        root = self.workspace_root()
        rel = os.path.relpath(path, root)
        return {"path": "" if rel == "." else rel.replace(os.sep, "/"), "entries": entries}

    def make_workspace_dir(self, relative: str) -> str:
        """
        Creates a new directory within the workspace.

        Args:
            relative: The path of the directory to create, relative to the workspace root.

        Returns:
            The path of the newly created directory, relative to the workspace root.

        Raises:
            AgentApiError: If the path is missing, already exists, or is outside the workspace.
        """
        if not (relative or "").strip().rstrip("/"):
            raise AgentApiError(400, _t("error.create_folder_prompt_missing"))
        path = self._workspace_path(relative)
        if os.path.exists(path):
            raise AgentApiError(409, _t("error.folder_already_exists", relative=relative))
        os.makedirs(path)
        return os.path.relpath(path, self.workspace_root()).replace(os.sep, "/")

    # --- any folder ----------------------------------------------------------------------

    def resolve_cwd(self, cwd: Optional[str], must_exist: bool = True) -> str:
        """
        Resolves a working directory path to its absolute, canonical form.

        If the path is absolute, it is checked against forbidden system/data directories.
        If the path is relative or empty, it is resolved within the default workspace
        and created if `must_exist` is True.

        Args:
            cwd: The path provided by the client (can be absolute or relative).
            must_exist: If True, ensures the directory exists; otherwise, only validates path safety.

        Returns:
            The absolute, real path of the resolved working directory.

        Raises:
            AgentApiError: If the path is invalid, outside the workspace, or forbidden.
        """
        cwd = os.path.expanduser((cwd or "").strip())
        if not _absolute(cwd):
            path = _inside(self.workspace_root(), cwd.rstrip("/") or ".")
            if path is None:
                raise AgentApiError(400, _t("error.cwd_out_of_workspace"))
            if must_exist:
                os.makedirs(path, exist_ok=True)
            return path
        path = os.path.realpath(cwd)
        reason = self.refused_reason(path)
        if reason:
            raise AgentApiError(400, reason)
        if must_exist and not os.path.isdir(path):
            raise AgentApiError(400, _t("error.not_a_directory", path=path))
        return path

    def refused_reason(self, path: str) -> Optional[str]:
        """
        Checks if a given absolute path is forbidden for use as a run directory.

        Forbidden paths include the filesystem root, system directories, and server data
        directories, unless the path is explicitly within the designated workspace.

        Args:
            path: The absolute path to check.

        Returns:
            A translation string describing why the path is forbidden, or None if it is safe.
        """
        if os.path.dirname(path) == path:  # "/" or a Windows drive root ("C:\\")
            return _t("error.filesystem_root_forbidden")
        if any(_under(path, d) for d in _system_folders()):
            return _t("error.system_folder_forbidden", path=path)
        if _under(path, self.workspace_root()):
            return None
        directory = DirectoryManager()
        for data in (directory.get_system_dir(), directory.get_user_directory()):
            data = os.path.realpath(data)
            if _under(path, data):
                return _t("error.data_folder_forbidden", path=path, data=data)
        return None

    def list_folder(self, path: str, hidden: bool = False) -> dict:
        """
        Lists the contents of any specified folder, returning structured metadata.

        Args:
            path: The absolute path of the folder to list.
            hidden: If True, includes files/folders starting with a dot ('.').

        Returns:
            A dictionary containing the path, its parent, and a list of entries.

        Raises:
            AgentApiError: If the path is not absolute, not found, not a directory, or permissions are denied.
        """
        path = os.path.expanduser((path or "").strip())
        if not path or not _absolute(path):
            raise AgentApiError(400, _t("error.path_must_be_absolute"))
        path = os.path.realpath(path)
        if not os.path.exists(path):
            raise AgentApiError(404, _t("error.folder_not_found_absolute", path=path))
        if not os.path.isdir(path):
            raise AgentApiError(400, _t("error.not_a_directory_absolute", path=path))
        try:
            entries = _scan(path, hidden=hidden, follow_links=True)
        except PermissionError:
            raise AgentApiError(403, _t("error.permission_denied_read", path=path))
        parent = os.path.dirname(path)
        return {"path": path, "parent": None if parent == path else parent, "entries": entries}

    def make_folder(self, path: str) -> str:
        """
        Creates a new directory at the specified absolute path, including any necessary parents.

        Args:
            path: The absolute path of the directory to create.

        Returns:
            The absolute path of the newly created directory.

        Raises:
            AgentApiError: If the path is invalid, already exists, or creation is forbidden.
        """
        path = os.path.expanduser((path or "").strip())
        if not path or not _absolute(path):
            raise AgentApiError(400, _t("error.path_must_be_absolute"))
        path = os.path.realpath(path)
        if os.path.exists(path):
            raise AgentApiError(409, _t("error.folder_already_exists_absolute", path=path))
        reason = self.refused_reason(path)
        if reason:
            raise AgentApiError(400, reason)
        try:
            os.makedirs(path)
        except PermissionError:
            raise AgentApiError(403, _t("error.permission_denied_create", path=path))
        return path

    @staticmethod
    def recent_folders(limit: int = 20) -> List[dict]:
        """
        Retrieves a list of recently used agent session folders.

        This scans the storage root for projects and returns the paths of the most
        recently modified folders, limited by the specified count.

        Args:
            limit: The maximum number of recent folders to return.

        Returns:
            A list of dictionaries, each containing the path and its last updated timestamp.
        """
        from ai.agents.session_manager import AgentSessionManager
        root = AgentSessionManager._get_agents_storage_root()
        found: Dict[str, float] = {}
        for project in AgentSessionManager.list_all_projects():
            path = project.get("working_directory")
            if not path or not os.path.isdir(path):
                continue
            folder = os.path.join(root, project["hash"])
            try:
                times = [e.stat().st_mtime for e in os.scandir(folder)
                         if e.name.endswith(".json") and e.name != AgentSessionManager.MANIFEST_FILE]
            except OSError:
                continue
            if times:
                found[path] = max(max(times), found.get(path, 0))
        recent = sorted(found.items(), key=lambda item: item[1], reverse=True)[:limit]
        return [{"path": path, "updated_at": updated} for path, updated in recent]

    def workspace_info(self) -> dict:
        """
        Provides comprehensive information about the agent's workspace environment.

        Includes the default workspace root, user home directory, a list of recent
        folders, filesystem roots, and the separator character.

        Returns:
            A dictionary containing workspace metadata.
        """
        root = self.workspace_root()
        return {"default": root, "home": os.path.expanduser("~"), "recent": self.recent_folders(),
                "sep": os.sep, "roots": _filesystem_roots(),
                # older clients: cwd relative to root
                "root": root, "default_cwd": ""}

    # --- sessions -----------------------------------------------------------------------

    def _session_dir(self, cwd: Optional[str]) -> str:
        """
        Determines the directory where sessions for a given working directory should reside.

        This calls resolve_cwd with must_exist=False to ensure the directory structure
        is validated but not necessarily created.

        Args:
            cwd: The working directory path.

        Returns:
            The resolved, absolute path for the session directory.
        """
        return self.resolve_cwd(cwd, must_exist=False)

    def list_sessions(self, cwd: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        Lists all saved agent sessions within a specified working directory.

        Args:
            cwd: Optional. The working directory to scope the search to.

        Returns:
            A list of dictionaries, each describing a saved session.
        """
        from ai.agents.session_manager import AgentSessionManager
        return AgentSessionManager.list_sessions_detailed(self._session_dir(cwd))

    def read_session(self, session_id: str, cwd: Optional[str] = None) -> Dict[str, Any]:
        """
        Retrieves the full transcript of a saved agent session.

        Args:
            session_id: The unique ID of the session to load.
            cwd: Optional. The working directory where the session is stored.

        Returns:
            A dictionary containing the session ID and the complete transcript.

        Raises:
            AgentApiError: If the session ID is invalid or the session is not found in the specified directory.
        """
        from ai.agents.session_manager import AgentSessionManager
        if not re.fullmatch(r"[A-Za-z0-9._-]+", session_id or "") or session_id.startswith("."):
            raise AgentApiError(400, _t("error.session_id_invalid"))
        folder = self._session_dir(cwd)
        # Checked first: building a manager creates its storage folder.
        if session_id not in {s["session_id"] for s in AgentSessionManager.list_sessions_detailed(folder)}:
            raise AgentApiError(404, _t("error.session_not_found", session_id=session_id))
        state = AgentSessionManager(session_id, working_directory=folder).get_session()
        return {"session_id": session_id,
                "transcript": AgentSessionManager.extract_transcript(state, limit=0)}

    def workdir(self, cwd: Optional[str]) -> str:
        """
        Resolves and returns the absolute path that the agent run will operate within.

        Args:
            cwd: The desired working directory.

        Returns:
            The absolute path of the resolved working directory.
        """
        return self.resolve_cwd(cwd)

    # --- runs -------------------------------------------------------------------------

    def start(self, prompt: str, pipeline: Optional[str] = None, task: Optional[str] = None,
              model: Optional[str] = None, session_id: Optional[str] = None,
              cwd: Optional[str] = None, on_busy: Optional[str] = None,
              system_prompt: Optional[str] = None, action: Optional[str] = None) -> AgentRun:
        """
        Initiates a new agent run.

        This method validates inputs, acquires a model lease, builds the run object,
        and starts the execution thread.

        Args:
            prompt: The initial prompt for the run.
            pipeline: The name of the pipeline to use (e.g., "default").
            task: The name of a task template to load and use as the prompt context.
            model: The specific model ID to use for this run.
            session_id: The ID of a session to resume or operate within.
            cwd: The working directory for the run.
            on_busy: Policy to follow if the target model is busy ("wait", "fail", "force").
            system_prompt: An additional system prompt applied to all agents in the run.
            action: Defines the run type: "run" (normal execution) or "compact" (session consolidation).

        Returns:
            The newly created AgentRun instance.

        Raises:
            AgentApiError: If any input is invalid, the pipeline/task is not found,
                            the model cannot be acquired, or the server is too busy.
        """
        from ai.agents.agent import build_orchestrator
        from ai.modules.server.brain_hub import ON_BUSY_FAIL, ON_BUSY_FORCE, ON_BUSY_WAIT
        from ai.modules.server.exceptions import ModelBusyError, ModelLoadError, ModelNotFoundError

        if self.attached is not None and self.attached.is_attached(session_id):
            raise AgentApiError(409, _t("error.session_already_in_use"))
        compact = action == ACTION_COMPACT
        if action not in (None, ACTION_RUN, ACTION_COMPACT):
            raise AgentApiError(400, _t("error.unknown_action", action=action))
        if compact and not session_id:
            raise AgentApiError(400, _t("error.compact_requires_session_id"))
        text = "\n\n".join(part for part in (self.read_task(task) if task else "", prompt or "") if part.strip())
        if not text.strip() and not compact:
            raise AgentApiError(400, _t("error.prompt_or_task_missing"))
        pipeline = (pipeline or "default").removesuffix(".json")
        if pipeline not in {p["name"] for p in self.list_pipelines()}:
            raise AgentApiError(404, _t("error.pipeline_not_found", pipeline=pipeline))
        workdir = self.workdir(cwd)

        with self._lock:
            self._prune()
            active = self.active()
            if session_id and any(r.session_id == session_id for r in active):
                raise AgentApiError(409, _t("error.run_already_in_progress"))
            if len(active) >= self.max_runs():
                raise AgentApiError(409, _t("error.max_runs_exceeded", active=len(active), value1=self.max_runs()))
            if getattr(self.brain_hub, "knowledge_building", False):
                raise AgentApiError(409, _t("error.knowledge_build_in_progress"))
            # Without a model the run uses the model used last.
            target = model or getattr(self.brain_hub, "current_model_id", None)
            if not target:
                raise AgentApiError(409, _t("error.no_model_loaded"))
            # Runs in progress hold their models: freeing one of them is refused (a wait could take
            # as long as those runs), unless the client forces it (cancels them). A model that loads
            # beside them frees nothing, so it is never refused for this.
            policy = on_busy or ON_BUSY_WAIT
            if active and policy != ON_BUSY_FORCE:
                policy = ON_BUSY_FAIL
            # Load and claim the model in one step, so nothing unloads it in between.
            try:
                lease = self.brain_hub.acquire_agent(target, on_busy=policy)
            except ModelNotFoundError as e:
                raise AgentApiError(404, str(e))
            except ModelBusyError as e:
                raise AgentApiError(409, str(e))
            except ModelLoadError as e:
                raise AgentApiError(500, str(e))
            try:
                run = self._build_run(build_orchestrator, session_id, pipeline, workdir, prompt, system_prompt,
                                      lease=lease)
            except BaseException:
                lease.release()
                raise
            self.runs[run.run_id] = run

        threading.Thread(target=self._compact if compact else self._run, args=(run, text, workdir), daemon=True,
                         name=f"agent-run-{run.run_id}").start()
        return run

    def _build_run(self, build_orchestrator, session_id, pipeline, workdir, prompt,
                   system_prompt: Optional[str] = None, lease=None) -> AgentRun:
        """
        Constructs the AgentRun object and initializes its orchestrator, binding it to the model lease.

        Args:
            build_orchestrator: Function to build the orchestrator.
            session_id: The session ID for the run.
            pipeline: The pipeline configuration name.
            workdir: The working directory path.
            prompt: The initial prompt.
            system_prompt: Optional system prompt to inject.
            lease: The model lease acquired for this run.

        Returns:
            The fully initialized AgentRun instance.
        """
        model_id = lease.model_id if lease is not None else self.brain_hub.current_model_id
        llm = lease.llm if lease is not None else self.brain_hub.orchestrator.llm
        run = AgentRun(session_id or str(uuid.uuid4()), totp_tools=self.totp_tools(), pipeline=pipeline,
                       cwd=workdir, model=model_id, prompt=prompt or "")
        run.lease = lease
        prog = SimpleNamespace(llm=llm, modules=self.modules)
        try:
            run.orchestrator = build_orchestrator(prog, f"{pipeline}.json", io=WebAgentIO(run), isolated_tools=True)
        except ValueError as e:
            raise AgentApiError(400, str(e))
        connector = run.orchestrator.llm_connector
        connector.extra_system_prompt = system_prompt or ""
        connector.on_token = run.on_token
        connector.output_name = f"llm_output_run-{run.run_id}.md"  # never the file of another run
        run.put({"type": "run", "run_id": run.run_id, "session_id": run.session_id})
        return run

    def _run(self, run: AgentRun, text: str, workdir: str) -> None:
        """
        Executes the main run loop for the agent.

        This function sets up the fallback reporter, runs the orchestrator loop,
        and ensures resources (model lease) are released upon completion or failure.

        Args:
            run: The AgentRun instance to execute.
            text: The initial user prompt.
            workdir: The working directory for the run.
        """
        from ai.tools.base import project_root

        set_fallback_notifier(_fallback_reporter(run))
        try:
            # Tools resolve @ROOT and relative paths, and sessions/memory pick their folder, from
            # the run root of this thread: every file a run touches stays inside its own folder,
            # whatever the other runs do (no process-wide chdir).
            with project_root(workdir):
                result = run.orchestrator.run_loop(user_prompt=text, session_id=run.session_id)
            run.put({"type": "done", "reason": getattr(result, "reason", "error"),
                     "message": getattr(result, "message", "")})
        except Exception as e:
            func.error(_t("error.run_failed", run_id=run.run_id, e=e))
            run.put({"type": "error", "agent": None, "text": str(e), "data": {}})
            run.put({"type": "done", "reason": "error", "message": str(e)})
        finally:
            try:
                run.orchestrator.close()
            except Exception as e:
                func.debug(f"Agent API: close failed: {e}")
            self._release_model(run)
            run.finished_at = time.time()
            run.finished.set()
            run.put(None)

    def _compact(self, run: AgentRun, text: str, workdir: str) -> None:
        """
        Executes the session compaction process for a run.

        This is called when the 'action' parameter is set to "compact". It runs the
        orchestrator's compact_session method and logs the results before releasing
        the model lease.

        Args:
            run: The AgentRun instance to compact.
            text: The initial prompt (used for context).
            workdir: The working directory for the run.
        """
        from ai.tools.base import project_root

        set_fallback_notifier(_fallback_reporter(run))
        try:
            run.put({"type": "status", "agent": None, "text": _t("status.compacting_context"), "data": {}})
            with project_root(workdir):
                report = run.orchestrator.compact_session(run.session_id)
            run.put({"type": "message", "agent": None, "text": compact_message(report), "data": {"compact": report}})
            run.put({"type": "done", "reason": "compacted", "message": ""})
        except Exception as e:
            func.error(_t("error.compact_failed", run_id=run.run_id, e=e))
            run.put({"type": "error", "agent": None, "text": _t("error.compact_failed_message", e=e), "data": {}})
            run.put({"type": "done", "reason": "error", "message": str(e)})
        finally:
            try:
                run.orchestrator.close()
            except Exception as e:
                func.debug(f"Agent API: close failed: {e}")
            self._release_model(run)
            run.finished_at = time.time()
            run.finished.set()
            run.put(None)

    def _release_model(self, run: AgentRun) -> None:
        """
        Releases the model lease held by the run, allowing other processes to use the model.

        If the run held a lease, it is released; otherwise, the server's general
        running state is updated.

        Args:
            run: The AgentRun instance whose resources are being released.
        """
        if run.lease is not None:
            run.lease.release()
        else:
            self.brain_hub.agent_running = False

    def get(self, run_id: str) -> AgentRun:
        """
        Retrieves a specific AgentRun instance by its ID.

        Args:
            run_id: The unique ID of the run.

        Returns:
            The AgentRun object.

        Raises:
            AgentApiError: If the run ID is not found in the service's tracking dictionary.
        """
        run = self.runs.get(run_id)
        if run is None:
            raise AgentApiError(404, _t("error.run_not_found", run_id=run_id))
        return run

    def totp_tools(self) -> set:
        """
        Determines the set of tools that require TOTP approval for execution.

        This check is performed based on configuration flags (SERVER_TOTP_ENABLED)
        and the existence of a configured TOTP guard.

        Returns:
            A set of tool names requiring TOTP, or an empty set if TOTP is disabled.
        """
        enabled = self.config.get(ProgramSetting.SERVER_TOTP_ENABLED) if self.config else False
        if enabled is not True or self.totp is None or not self.totp.enabled:
            return set()
        tools = self.config.get(ProgramSetting.SERVER_TOTP_TOOLS) if self.config else None
        return set(tools if isinstance(tools, list) else DEFAULT_TOTP_TOOLS)

    def answer_permission(self, run_id: str, request_id: str, decision: str, totp: Optional[str] = None) -> None:
        """
        Resolves a pending permission request from a client.

        If the tool requires TOTP and the decision is 'yes' or 'always', a TOTP code
        must be provided and verified.

        Args:
            run_id: The ID of the run associated with the request.
            request_id: The unique ID of the permission request.
            decision: The client's decision ("yes", "no", or "always").
            totp: Optional. The TOTP code provided by the user for verification.

        Raises:
            AgentApiError: If the run or request ID is not found, the decision is invalid,
                            or TOTP verification fails when required.
        """
        run = self.get(run_id)
        waiter = run.pending.get(request_id)
        if waiter is None:
            raise AgentApiError(404, _t("error.permission_request_not_found", request_id=request_id))
        if decision not in _DECISIONS:
            raise AgentApiError(400, _t("error.invalid_permission_decision"))
        if waiter.get("needs_totp") and decision != "no":
            if not totp:
                raise AgentApiError(401, _t("error.totp_required"))
            if not self.totp.verify(totp):
                raise AgentApiError(401, _t("error.totp_invalid"))
            decision = "yes"
        waiter["decision"] = _DECISIONS[decision]
        waiter["event"].set()
        # So every viewer (not only the one that answered) closes the request.
        run.put({"type": "permission_answered", "request_id": request_id, "data": {"decision": decision}})

    @staticmethod
    def run_info(run: AgentRun) -> dict:
        """
        Generates a summary dictionary containing all necessary information for a client
        to display or reattach to a specific run.

        Args:
            run: The AgentRun instance to summarize.

        Returns:
            A dictionary containing run metadata, including pending permissions if active.
        """
        info = {"run_id": run.run_id, "session_id": run.session_id, "pipeline": run.pipeline,
                "started": run.started, "cwd": run.cwd, "model": run.model, "prompt": run.prompt,
                "last_seq": run.last_seq, "active": not run.finished.is_set()}
        if run.finished.is_set():
            info.update(finished=run.finished_at, reason=run.reason)
        else:
            info["pending_permissions"] = [{"request_id": rid, "tool": w.get("tool"), "params": w.get("params"),
                                            "needs_totp": w.get("needs_totp", False)}
                                           for rid, w in list(run.pending.items())]
        return info

    def list_runs(self) -> dict:
        """
        Provides a comprehensive list of all runs, both active and recently finished.

        Args:
            None.

        Returns:
            A dictionary containing the maximum allowed runs and a list of all runs,
            sorted newest first.
        """
        with self._lock:
            self._prune()
            runs = list(self.runs.values())
        return {"max_runs": self.max_runs(), "runs": [self.run_info(r) for r in reversed(runs)]}

    def current_info(self) -> dict:
        """
        Provides information about the currently active or most recently finished run.

        This is optimized for clients that follow a single primary run stream.

        Returns:
            A dictionary indicating if a run is active, and either the current run's info
            or the last finished run's info.
        """
        run = self.current
        if not self.busy:
            last = None
            if run is not None:
                last = {"run_id": run.run_id, "session_id": run.session_id, "cwd": run.cwd,
                        "pipeline": run.pipeline, "started": run.started, "finished": run.finished_at,
                        "reason": run.reason, "last_seq": run.last_seq}
            return {"active": False, "last": last}
        info = self.run_info(run)
        info["active_runs"] = len(self.active())
        return info

    def cancel(self, run_id: str) -> None:
        """
        Cancels a specific running agent instance.

        Args:
            run_id: The ID of the run to cancel.
        """
        self.get(run_id).cancel()

    def cancel_all(self, models: Optional[List[str]] = None) -> None:
        """
        Cancels all currently running agent instances.

        Optionally, it can be restricted to only those runs utilizing specific models.

        Args:
            models: An optional list of model IDs to target for cancellation.
        """
        for run in self.active():
            if models is None or run.model in models:
                run.cancel()

    cancel_current = cancel_all  # older name: a forced swap or unload stops every run


_WINDOWS_HIDDEN = 0x2 | 0x4  # FILE_ATTRIBUTE_HIDDEN | FILE_ATTRIBUTE_SYSTEM


def compact_message(report: Dict[str, Any]) -> str:
    """
    Generates a user-friendly Markdown message summarizing the results of a session compaction.

    Args:
        report: The report dictionary returned by AgentOrchestrator.compact_session.

    Returns:
        A formatted string summarizing the compaction actions.
    """
    if not report.get("session"):
        context = _t("status.compact_context_empty")
    elif report.get("summarized") or report.get("pruned"):
        pruned = report.get("pruned", 0)
        context = (_t("status.context_compacted", report=report.get('summarized', 0), pruned=pruned, pruned1='y' if pruned == 1 else 'ies'))
    else:
        context = _t("status.context_lean")
    if not report.get("ltm"):
        memory = _t("status.memory_disabled")
    elif report.get("reflection_error"):
        memory = _t("status.memory_reflection_failed", report=report['reflection_error'])
    elif report.get("insights"):
        memory = _t("status.memory_consolidated", report=report['insights'])
    else:
        memory = _t("status.memory_needs_consolidation")
    if report.get("consolidated"):
        memory += ((" " + _t("status.memory_cleaned_up", report=report['consolidated'], report1=report.get('superseded', 0))))
    return f"- {context}\n- {memory}"


def _absolute(path: str) -> bool:
    """
    Checks if a path is absolute, accounting for Windows drive root peculiarities.

    Args:
        path: The path string to check.

    Returns:
        True if the path is absolute, False otherwise.
    """
    return os.path.isabs(path) or (os.name == "nt" and path[:1] in ("/", "\\"))


def _under(path: str, folder: str) -> bool:
    """
    Checks if the given path is the folder itself or located inside it.

    Args:
        path: The path to check.
        folder: The reference folder path.

    Returns:
        True if path is under folder, False otherwise.
    """
    path, folder = os.path.normcase(path), os.path.normcase(folder).rstrip("\\/")
    return path == folder or path.startswith(folder + os.sep)


def _filesystem_roots() -> List[str]:
    """
    Determines the list of top-level filesystem roots available on the system.

    On Unix-like systems, this is typically just the root directory ("/").
    On Windows, it lists all available drive letters (e.g., "C:\\", "D:\\").

    Returns:
        A list of strings representing the filesystem roots.
    """
    if os.name != "nt":
        return [os.sep]
    import string
    return [f"{letter}:\\" for letter in string.ascii_uppercase if os.path.isdir(f"{letter}:\\")]


def _system_folders() -> List[str]:
    """
    Returns a list of absolute paths corresponding to system directories that runs
    are forbidden from accessing or using as a working directory.

    Returns:
        A list of absolute path strings.
    """
    if os.name == "nt":
        env = os.environ.get
        return [os.path.realpath(p) for p in (
            env("SystemRoot", r"C:\Windows"), env("ProgramFiles", r"C:\Program Files"),
            env("ProgramFiles(x86)", r"C:\Program Files (x86)"), env("ProgramData", r"C:\ProgramData"))]
    names = ("/bin", "/boot", "/dev", "/etc", "/lib", "/lib32", "/lib64", "/proc", "/root", "/run",
             "/sbin", "/sys", "/usr", "/var", "/System", "/Library", "/private")
    return sorted({os.path.realpath(p) for p in names})


def _scan(path: str, hidden: bool, follow_links: bool) -> List[dict]:
    """
    Scans a directory to list its contents, returning structured metadata for each item.

    The results are sorted to place directories before files, and then alphabetically.

    Args:
        path: The directory path to scan.
        hidden: If False, skips entries starting with a dot ('.').
        follow_links: If False, symlinks are not followed.

    Returns:
        A list of dictionaries, each describing a file or directory entry.
    """
    entries = []
    with os.scandir(path) as it:
        for entry in it:
            if entry.name.startswith(".") and not hidden:
                continue
            if entry.is_symlink() and not follow_links:
                continue
            try:
                info = entry.stat(follow_symlinks=follow_links)
                kind = "dir" if entry.is_dir(follow_symlinks=follow_links) else "file"
            except OSError:
                continue  # broken link, vanished file
            if not hidden and getattr(info, "st_file_attributes", 0) & _WINDOWS_HIDDEN:
                continue  # Windows hides by attribute, not by a leading dot
            item = {"name": entry.name, "type": kind, "modified": info.st_mtime}
            if kind == "file":
                item["size"] = info.st_size
            entries.append(item)
    entries.sort(key=lambda e: (e["type"] != "dir", e["name"].lower()))
    return entries


def _inside(root: str, relative: str) -> Optional[str]:
    """
    Constructs a path relative to a root, ensuring the resulting path remains strictly
    within the root directory.

    Args:
        root: The base directory path.
        relative: The path segment to append.

    Returns:
        The absolute path if it is safely inside the root, otherwise None.
    """
    if _absolute(relative) or ".." in relative.replace("\\", "/").split("/"):
        return None
    root = os.path.realpath(root)
    path = os.path.realpath(os.path.join(root, relative))
    return path if path == root or path.startswith(root + os.sep) else None


def _jsonable(value: Any) -> Any:
    """
    Recursively converts a Python object into a JSON-safe representation.

    This handles complex types like sets and tuples by converting them to lists,
    and ensures all keys in dictionaries are strings.

    Args:
        value: The object to serialize.

    Returns:
        The JSON-safe equivalent of the object.
    """
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_jsonable(v) for v in value]
    return str(value)