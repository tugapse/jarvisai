"""
Agent runs over HTTP: the same pipelines, tasks and tools as ``ai agent``, driven by a web client.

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
    return LocaleService.get_instance().get(f"modules.server.services.agent_runs.{key}", **kwargs)


PERMISSION_TIMEOUT = 600
DEFAULT_TOTP_TOOLS = ["execute_command", "delete_file"]
_ANSI = re.compile(r"\x1b\[[0-9;]*m")
_DECISIONS = {"yes": PERMISSION_YES, "no": PERMISSION_NO, "always": PERMISSION_ALWAYS}


ACTION_RUN = "run"
ACTION_COMPACT = "compact"  # compact the session instead of running a turn


FALLBACK_NOTICE_SECONDS = 60.0  # an agent run repeats the fallback notice at most this often


def _fallback_reporter(run: "AgentRun"):
    """An ``info`` event in the run's log when a model call was answered by the local fallback model."""
    last = {"at": 0.0, "key": None}

    def report(notice: Dict[str, Any]) -> None:
        key = (notice.get("relay"), notice.get("model"), bool(notice.get("trimmed")))
        now = time.monotonic()
        if key == last["key"] and now - last["at"] < FALLBACK_NOTICE_SECONDS:
            return
        last.update(at=now, key=key)
        run.put({"type": "info", "agent": None, "text": notice_text(notice), "data": {"relay_fallback": notice}})
    return report


class AgentApiError(Exception):
    """An agent request the server refuses; ``status`` is the HTTP code to answer."""

    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status, self.detail = status, detail


class WebAgentIO(AgentIO):
    """
    Sends orchestrator events to a run's log and waits for permission answers from HTTP.
    A question to the user ends the turn (``awaiting_user``); the answer comes as a new run.
    """
    blocking_user_input = False

    def __init__(self, run: "AgentRun"):
        self.run = run

    def emit(self, event: AgentEvent) -> None:
        if getattr(event.type, "value", str(event.type)) == "llm_request":
            self.run.answer.reset()  # a new model call: its answer starts from nothing
        self.run.put({"type": getattr(event.type, "value", str(event.type)), "agent": event.agent,
                      "text": event.text, "data": _jsonable(event.data)})

    def request_permission(self, tool: str, params: Dict[str, Any]) -> str:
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
    """State of one run: its event log, pending permissions and orchestrator."""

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
        """A model token: always a ``token`` event, plus ``answer_token`` for answer text."""
        text = str(token)
        self.put({"type": "token", "text": text})
        answer = self.answer.feed(text)
        if answer:
            self.put({"type": "answer_token", "text": answer})

    def needs_totp(self, tool: str) -> bool:
        return tool in self.totp_tools

    @property
    def last_seq(self) -> int:
        return len(self.events)

    def put(self, event: Optional[dict]) -> None:
        """Appends an event with the next ``seq``; ``None`` closes the log."""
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
        Events with ``seq > after``, waiting up to ``timeout`` seconds for one.

        Returns:
            ``(events, closed)``; ``closed`` means the log is complete and every event was returned.
        """
        after = max(0, int(after or 0))
        with self._cond:
            if len(self.events) <= after and not self.closed:
                self._cond.wait(timeout)
            return self.events[after:], self.closed

    def cancel(self) -> None:
        if self.orchestrator is not None:
            self.orchestrator.cancel()
        for request_id, waiter in list(self.pending.items()):  # unblock a tool waiting for approval
            waiter["decision"] = PERMISSION_NO
            waiter["event"].set()
            self.put({"type": "permission_answered", "request_id": request_id,
                      "data": {"decision": "no", "cancelled": True}})


DEFAULT_MAX_RUNS = 2
RETAIN_FINISHED_SECONDS = 600  # a finished run stays replayable this long...
RETAIN_FINISHED_RUNS = 20      # ...and at most this many finished runs are kept


class AgentRunService:
    """
    Starts, tracks and controls web agent runs. Several runs may go at once (up to
    SERVER_AGENT_MAX_RUNS), each in its own folder, sharing the loaded model: their model calls take
    turns (see llm_connector.llm_call_lock), so a run is not faster, but none has to wait for
    another to finish.
    """

    def __init__(self, brain_hub, config, modules=None, totp=None):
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
        """Runs still going, oldest first."""
        return [r for r in list(self.runs.values()) if not r.finished.is_set()]

    @property
    def busy(self) -> bool:
        return bool(self.active())

    @property
    def current(self) -> Optional[AgentRun]:
        """The newest run in progress, else the newest run (older clients follow one run)."""
        runs = list(self.runs.values())
        active = [r for r in runs if not r.finished.is_set()]
        return (active or runs or [None])[-1]

    def max_runs(self) -> int:
        value = self.config.get(ProgramSetting.SERVER_AGENT_MAX_RUNS) if self.config else None
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            return DEFAULT_MAX_RUNS
        return value

    def uses_pipeline(self, name: str) -> bool:
        return any(r.pipeline == name for r in self.active())

    def _prune(self) -> None:
        """Forgets finished runs older than RETAIN_FINISHED_SECONDS, keeping the newest few."""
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
        """Pipelines in the user and system folders (user wins), with their agents and tools."""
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
        return os.path.join(DirectoryManager().get_user_directory(), "task")

    @classmethod
    def list_tasks(cls) -> List[dict]:
        """Task templates (``.md``) under the user task folder; names keep their subfolder."""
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
        path = _inside(cls.tasks_directory(), f"{name.removesuffix('.md')}.md")
        if path is None or not os.path.isfile(path):
            raise AgentApiError(404, _t("error.task_not_found", name=name))
        with open(path, encoding="utf-8") as f:
            return f.read()

    def workspace_root(self) -> str:
        """
        The default folder for runs: SERVER_AGENT_WORKDIR, else ``<system>/workspace`` (beside
        models/ and system-prompt/). Created if missing.
        """
        root = (self.config.get(ProgramSetting.SERVER_AGENT_WORKDIR) if self.config else None) \
            or os.path.join(DirectoryManager().get_system_dir(), "workspace")
        root = os.path.realpath(os.path.expanduser(root))
        os.makedirs(root, exist_ok=True)
        return root

    def _workspace_path(self, relative: Optional[str]) -> str:
        root = self.workspace_root()
        path = _inside(root, (relative or "").strip().rstrip("/") or ".")
        if path is None:
            raise AgentApiError(400, _t("error.workspace_path_out_of_bounds", root=root))
        return path

    def list_workspace(self, relative: Optional[str]) -> dict:
        """Entries of a workspace folder: folders first, then files, each sorted by name."""
        path = self._workspace_path(relative)
        if not os.path.isdir(path):
            raise AgentApiError(404, _t("error.folder_not_found", relative=relative or '.'))
        entries = _scan(path, hidden=False, follow_links=False)  # a link could point outside the workspace
        root = self.workspace_root()
        rel = os.path.relpath(path, root)
        return {"path": "" if rel == "." else rel.replace(os.sep, "/"), "entries": entries}

    def make_workspace_dir(self, relative: str) -> str:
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
        The real path of a run folder. An absolute ``cwd`` is any folder on this machine except
        the refused ones (see ``refused_reason``); a relative or empty one is inside the default
        workspace (older clients) and is created when missing.

        Raises:
            AgentApiError: 400 relative path leaving the workspace, not a directory, or refused.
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
        Why ``path`` (a real path) can't be a run folder, or None. Refused: the filesystem root,
        system folders, and the server's own data folders (paired devices, TOTP secret, logs,
        sessions) except the default workspace inside them.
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
        Entries of any folder: ``{path, parent, entries:[{name, type, modified, size?}]}``,
        folders first. Raises 400 not absolute or not a directory, 404 missing, 403 unreadable.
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
        """Creates ``path`` (absolute, parents included). 400 bad or refused, 409 exists, 403 denied."""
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
        """Existing folders with saved agent sessions, newest first: ``[{path, updated_at}]``."""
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
        root = self.workspace_root()
        return {"default": root, "home": os.path.expanduser("~"), "recent": self.recent_folders(),
                "sep": os.sep, "roots": _filesystem_roots(),
                # older clients: cwd relative to root
                "root": root, "default_cwd": ""}

    # --- sessions -----------------------------------------------------------------------

    def _session_dir(self, cwd: Optional[str]) -> str:
        """The run folder for ``cwd`` (not created): sessions are stored per working directory."""
        return self.resolve_cwd(cwd, must_exist=False)

    def list_sessions(self, cwd: Optional[str] = None) -> List[Dict[str, Any]]:
        """Saved agent sessions of runs in ``cwd``, newest first (pass one as a run's ``session_id``)."""
        from ai.agents.session_manager import AgentSessionManager
        return AgentSessionManager.list_sessions_detailed(self._session_dir(cwd))

    def read_session(self, session_id: str, cwd: Optional[str] = None) -> Dict[str, Any]:
        """
        The visible conversation of a saved session: ``{session_id, transcript}``, where each
        entry is ``{role: user|agent, agent, text}``, oldest first.

        Raises:
            AgentApiError: 400 bad id or cwd, 404 no such session in ``cwd``.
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
        """The folder a run works in (see ``resolve_cwd``)."""
        return self.resolve_cwd(cwd)

    # --- runs -------------------------------------------------------------------------

    def start(self, prompt: str, pipeline: Optional[str] = None, task: Optional[str] = None,
              model: Optional[str] = None, session_id: Optional[str] = None,
              cwd: Optional[str] = None, on_busy: Optional[str] = None,
              system_prompt: Optional[str] = None, action: Optional[str] = None) -> AgentRun:
        """
        Validates the request, loads the model and starts the run thread.

        ``action`` ``"compact"`` compacts the session ``session_id`` instead of running a turn (the
        TUI's /compact): its context is compressed and long-term memory consolidated; the run ends
        with a ``message`` event that says what was done and ``done`` with reason ``compacted``.

        ``system_prompt`` is appended to every agent's system prompt (a client's persona).
        ``on_busy`` applies when loading ``model`` must first free a loaded model in use:
        ``wait`` (default), ``fail`` or ``force`` (see BrainHub.get_brain).

        Raises:
            AgentApiError: 400 bad input, 404 unknown task/pipeline/model, 409 busy or no model.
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
        """Creates the run and its orchestrator on the model ``lease`` holds."""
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
        """Compacts the run's session (``action: compact``) in the run thread, like ``_run``."""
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
        """The run no longer uses its model: other work may unload it."""
        if run.lease is not None:
            run.lease.release()
        else:
            self.brain_hub.agent_running = False

    def get(self, run_id: str) -> AgentRun:
        run = self.runs.get(run_id)
        if run is None:
            raise AgentApiError(404, _t("error.run_not_found", run_id=run_id))
        return run

    def totp_tools(self) -> set:
        """
        Tools whose approval needs an authenticator code. Empty unless SERVER_TOTP_ENABLED is
        true and a secret exists (off by default in the first release).
        """
        enabled = self.config.get(ProgramSetting.SERVER_TOTP_ENABLED) if self.config else False
        if enabled is not True or self.totp is None or not self.totp.enabled:
            return set()
        tools = self.config.get(ProgramSetting.SERVER_TOTP_TOOLS) if self.config else None
        return set(tools if isinstance(tools, list) else DEFAULT_TOTP_TOOLS)

    def answer_permission(self, run_id: str, request_id: str, decision: str, totp: Optional[str] = None) -> None:
        """
        Resolves a permission request. For a TOTP tool, yes needs a valid code and always counts
        as yes (a standing approval would skip the code next time). A wrong code is 401 and the
        request stays open.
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
        """What a client needs to show or reattach to a run."""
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
        """``{"max_runs", "runs": [...]}``: runs in progress and recently finished, newest first."""
        with self._lock:
            self._prune()
            runs = list(self.runs.values())
        return {"max_runs": self.max_runs(), "runs": [self.run_info(r) for r in reversed(runs)]}

    def current_info(self) -> dict:
        """
        The newest run in progress (plus ``active_runs``), or ``{"active": false, "last": {...}}``
        with the last finished run (``last`` is null when there was none since the server started).
        Kept for clients that follow one run; ``list_runs`` shows them all.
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
        self.get(run_id).cancel()

    def cancel_all(self, models: Optional[List[str]] = None) -> None:
        """Cancels the runs in progress: all of them, or those on ``models`` (config keys)."""
        for run in self.active():
            if models is None or run.model in models:
                run.cancel()

    cancel_current = cancel_all  # older name: a forced swap or unload stops every run


_WINDOWS_HIDDEN = 0x2 | 0x4  # FILE_ATTRIBUTE_HIDDEN | FILE_ATTRIBUTE_SYSTEM


def compact_message(report: Dict[str, Any]) -> str:
    """What a compact did (``AgentOrchestrator.compact_session``'s report), in Markdown for the user."""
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
    ``os.path.isabs``, plus a path that starts with a separator on Windows: since Python 3.13 '/' and
    '\\x' are not absolute there (no drive), but they name the current drive's root, not a folder
    inside the workspace (``realpath`` turns them into 'C:\\', 'C:\\x').
    """
    return os.path.isabs(path) or (os.name == "nt" and path[:1] in ("/", "\\"))


def _under(path: str, folder: str) -> bool:
    """``path`` is ``folder`` or inside it (case-insensitive on Windows)."""
    path, folder = os.path.normcase(path), os.path.normcase(folder).rstrip("\\/")
    return path == folder or path.startswith(folder + os.sep)


def _filesystem_roots() -> List[str]:
    """Where browsing starts: ``["/"]``, or the existing drives on Windows (``["C:\\", "D:\\"]``)."""
    if os.name != "nt":
        return [os.sep]
    import string
    return [f"{letter}:\\" for letter in string.ascii_uppercase if os.path.isdir(f"{letter}:\\")]


def _system_folders() -> List[str]:
    """Folders a run may not use (nor anything under them)."""
    if os.name == "nt":
        env = os.environ.get
        return [os.path.realpath(p) for p in (
            env("SystemRoot", r"C:\Windows"), env("ProgramFiles", r"C:\Program Files"),
            env("ProgramFiles(x86)", r"C:\Program Files (x86)"), env("ProgramData", r"C:\ProgramData"))]
    names = ("/bin", "/boot", "/dev", "/etc", "/lib", "/lib32", "/lib64", "/proc", "/root", "/run",
             "/sbin", "/sys", "/usr", "/var", "/System", "/Library", "/private")
    return sorted({os.path.realpath(p) for p in names})


def _scan(path: str, hidden: bool, follow_links: bool) -> List[dict]:
    """Folder entries ``{name, type, modified, size?}``, folders first, each sorted by name."""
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
    """``root/relative`` resolved, or None when it leaves ``root``."""
    if _absolute(relative) or ".." in relative.replace("\\", "/").split("/"):
        return None
    root = os.path.realpath(root)
    path = os.path.realpath(os.path.join(root, relative))
    return path if path == root or path.startswith(root + os.sep) else None


def _jsonable(value: Any) -> Any:
    """Event data made JSON-safe (tool results can hold any object)."""
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_jsonable(v) for v in value]
    return str(value)
