"""Agent sessions attached from this machine's CLI: ``ai agent`` keeps running the session in its
own process, and the web client watches it live and drives it remotely.

The CLI registers its session, pushes the orchestrator events it shows (same shape as a web run's
events; the server gives each one a ``seq``) and long-polls an inbox for what the web sends:
a message (the next turn), a permission answer or a cancel. A session is executed by one side at
a time: while it is attached, ``POST /runs`` refuses it (see AgentRunService.start), and the CLI
is the one that runs every turn. An attachment the CLI stops polling expires after
``ATTACH_TTL`` seconds (the CLI was killed, the terminal closed).
"""

import threading
import time
import uuid
from typing import Callable, Dict, List, Optional

from ai.modules.server.services.agent_runs import AgentApiError
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    """
    Translates a locale key into a localized string.

    Args:
        key: The translation key.
        **kwargs: Keyword arguments to format into the string.

    Returns:
        The localized string.
    """
    return LocaleService.get_instance().get(f"modules.server.services.attached_sessions.{key}", **kwargs)


ATTACH_TTL = 30          # seconds without a push or an inbox poll before an attachment expires
MAX_EVENTS = 5000        # events kept per attachment (older ones drop; a viewer loads the transcript)
MAX_BATCH = 500          # events per push
INBOX_WAIT_MAX = 30.0    # longest inbox long-poll
DECISIONS = ("yes", "no", "always")


class AttachedSession:
    """
    Represents a single CLI session attached to the server.

    Manages the session's live event log, pending permissions, and the inbox for CLI commands.
    """

    def __init__(self, session_id: str, cwd: str, pipeline: str, model: Optional[str], pid: Optional[int],
                 clock: Callable[[], float]):
        """
        Initializes a new AttachedSession.

        Args:
            session_id: The unique ID of the agent session.
            cwd: The current working directory of the session.
            pipeline: The pipeline configuration string.
            model: The model identifier used by the session.
            pid: The process ID of the running session.
            clock: A callable function returning the current time (float).
        """
        self.attach_id = uuid.uuid4().hex[:12]
        self.session_id = session_id
        self.cwd, self.pipeline, self.model, self.pid = cwd, pipeline, model, pid
        self.clock = clock
        self.started = clock()
        self.last_seen = self.started
        self.busy = False
        self.turn_seq = 0  # seq of the ``user`` event that started the current (or last) turn
        self.closed = False
        self.events: List[dict] = []
        self.first_seq = 1  # seq of events[0] (older events were dropped)
        self.pending: Dict[str, dict] = {}
        self.inbox: List[dict] = []
        self._cond = threading.Condition()

    # --- event log ---------------------------------------------------------------------

    @property
    def last_seq(self) -> int:
        """
        Gets the sequence number of the most recently recorded event.

        Returns:
            int: The last sequence number.
        """
        return self.first_seq + len(self.events) - 1

    def put(self, event: dict) -> None:
        """
        Appends an event to the session log, updating state (busy, pending permissions).

        Args:
            event: The event dictionary to append.
        """
        with self._cond:
            if self.closed:
                return
            event = dict(event, seq=self.last_seq + 1)
            kind = event.get("type")
            if kind == "user":
                self.busy = True
                self.turn_seq = event["seq"]
            elif kind == "done":
                self.busy = False
                self.pending.clear()
            elif kind == "permission" and event.get("request_id"):
                self.pending[event["request_id"]] = {"tool": event.get("tool"), "params": event.get("params"),
                                                     "needs_totp": bool(event.get("needs_totp"))}
            elif kind == "permission_answered":
                self.pending.pop(event.get("request_id"), None)
            self.events.append(event)
            if len(self.events) > MAX_EVENTS:
                drop = len(self.events) - MAX_EVENTS
                del self.events[:drop]
                self.first_seq += drop
            self._cond.notify_all()

    def events_after(self, after: int, timeout: float) -> tuple:
        """
        Retrieves events with a sequence number greater than 'after', waiting up to 'timeout' seconds.

        Args:
            after: The sequence number to start retrieving events after. Defaults to 0.
            timeout: The maximum time to wait for new events. Defaults to None.

        Returns:
            tuple: A tuple containing (list of events, closed status).
        """
        after = max(0, int(after or 0))
        with self._cond:
            if self.last_seq <= after and not self.closed:
                self._cond.wait(timeout)
            start = max(0, after + 1 - self.first_seq)
            return self.events[start:], self.closed

    # --- inbox -------------------------------------------------------------------------

    def send(self, command: dict) -> None:
        """
        Adds a command to the session's inbox, notifying any waiting threads.

        Args:
            command: The command dictionary to send.
        """
        with self._cond:
            self.inbox.append(command)
            self._cond.notify_all()

    def take(self, wait: float) -> List[dict]:
        """
        Retrieves commands from the inbox, blocking up to 'wait' seconds if empty.

        Args:
            wait: The maximum time to wait for commands.

        Returns:
            List[dict]: A list of commands received.
        """
        deadline = self.clock() + wait
        with self._cond:
            while not self.inbox and not self.closed:
                remaining = deadline - self.clock()
                if remaining <= 0:
                    break
                self._cond.wait(min(remaining, 1.0))
            commands, self.inbox = self.inbox, []
            return commands

    def close(self) -> None:
        """
        Marks the session as closed and notifies all waiting threads.
        """
        with self._cond:
            self.closed = True
            self._cond.notify_all()

    def info(self) -> dict:
        """
        Returns a summary dictionary containing the current state of the session.

        Returns:
            dict: Session information.
        """
        return {"attach_id": self.attach_id, "session_id": self.session_id, "cwd": self.cwd,
                "pipeline": self.pipeline, "model": self.model, "pid": self.pid, "started": self.started,
                "busy": self.busy, "last_seq": self.last_seq, "turn_seq": self.turn_seq,
                "pending_permissions": [dict(request_id=rid, **p) for rid, p in list(self.pending.items())]}


class AttachedSessionHub:
    """
    Manages all CLI sessions attached to the server.

    Provides methods to register, list, update, and interact with attached sessions
    from both the CLI and the web client perspectives.
    """

    def __init__(self, totp_tools: Callable[[], set] = set, totp=None, clock: Callable[[], float] = time.time):
        """
        Initializes the AttachedSessionHub.

        Args:
            totp_tools: A callable that returns a set of tools requiring TOTP approval.
            totp: An optional TotpGuard instance for verifying codes.
            clock: A callable function returning the current time (float).
        """
        self.totp_tools = totp_tools
        self.totp = totp
        self.clock = clock
        self._sessions: Dict[str, AttachedSession] = {}
        self._lock = threading.Lock()

    def _prune(self) -> None:
        """
        Removes sessions that have exceeded the ATTACH_TTL without activity.
        """
        now = self.clock()
        with self._lock:
            expired = [s for s in self._sessions.values() if now - s.last_seen > ATTACH_TTL]
            for session in expired:
                self._sessions.pop(session.attach_id, None)
        for session in expired:
            session.close()

    def get(self, attach_id: str) -> AttachedSession:
        """
        Retrieves a specific AttachedSession by its attachment ID.

        Args:
            attach_id: The unique identifier of the session attachment.

        Returns:
            AttachedSession: The requested session object.

        Raises:
            AgentApiError: If the session ID is not found.
        """
        self._prune()
        session = self._sessions.get(attach_id)
        if session is None:
            raise AgentApiError(404, _t("error.session_not_found", attach_id=attach_id))
        return session

    def list(self) -> List[dict]:
        """
        Lists all currently attached sessions, sorted by start time (most recent first).

        Returns:
            List[dict]: A list of dictionaries, each containing the info of an attached session.
        """
        self._prune()
        return [s.info() for s in sorted(self._sessions.values(), key=lambda s: s.started, reverse=True)]

    def is_attached(self, session_id: Optional[str]) -> bool:
        """
        Checks if any attached session belongs to the given session ID.

        Args:
            session_id: The session ID to check against. If None, returns False.

        Returns:
            bool: True if a matching session is found, False otherwise.
        """
        if not session_id:
            return False
        self._prune()
        return any(s.session_id == session_id for s in list(self._sessions.values()))

    # --- CLI side ----------------------------------------------------------------------

    def register(self, session_id: str, cwd: str, pipeline: Optional[str] = None, model: Optional[str] = None,
                 pid: Optional[int] = None) -> AttachedSession:
        """
        Registers a new CLI session attachment.

        Args:
            session_id: The unique ID of the agent session.
            cwd: The current working directory.
            pipeline: Optional pipeline configuration. Defaults to "default".
            model: Optional model identifier.
            pid: Optional process ID.

        Returns:
            AttachedSession: The newly created session object.

        Raises:
            AgentApiError: If session_id or cwd is missing.
        """
        if not session_id or not cwd:
            raise AgentApiError(400, _t("error.missing_session_info"))
        session = AttachedSession(session_id, cwd, (pipeline or "default").removesuffix(".json"), model, pid,
                                  self.clock)
        with self._lock:
            self._sessions[session.attach_id] = session
        return session

    def update(self, attach_id: str, session_id: Optional[str] = None, pipeline: Optional[str] = None,
               model: Optional[str] = None) -> AttachedSession:
        """
        Updates metadata for an existing attached session.

        Args:
            attach_id: The ID of the session to update.
            session_id: Optional new session ID.
            pipeline: Optional new pipeline configuration.
            model: Optional new model identifier.

        Returns:
            AttachedSession: The updated session object.

        Raises:
            AgentApiError: If the session ID is not found.
        """
        session = self.get(attach_id)
        session.last_seen = self.clock()
        if session_id and session_id != session.session_id:
            session.session_id = session_id
            session.put({"type": "session", "session_id": session_id})
        if pipeline:
            session.pipeline = pipeline.removesuffix(".json")
        if model:
            session.model = model
        return session

    def push(self, attach_id: str, events: List[dict]) -> int:
        """
        Pushes a batch of events from the CLI to the server, acting as a heartbeat.

        Args:
            attach_id: The ID of the session to push events to.
            events: A list of event dictionaries from the CLI.

        Returns:
            int: The sequence number of the last event pushed.

        Raises:
            AgentApiError: If the batch size exceeds MAX_BATCH.
        """
        session = self.get(attach_id)
        session.last_seen = self.clock()
        if len(events) > MAX_BATCH:
            raise AgentApiError(413, _t("error.too_many_events", MAX_BATCH=MAX_BATCH))
        needs = self.totp_tools()
        for event in events:
            if not isinstance(event, dict) or not event.get("type"):
                continue
            event = {k: v for k, v in event.items() if k != "seq"}
            if event["type"] == "permission":
                event["needs_totp"] = event.get("tool") in needs
            session.put(event)
        return session.last_seq

    def take_inbox(self, attach_id: str, wait: float) -> List[dict]:
        """
        Retrieves commands from the session's inbox, blocking for up to 'wait' seconds.

        Args:
            attach_id: The ID of the session to poll.
            wait: The maximum time to wait for commands. Defaults to None.

        Returns:
            List[dict]: A list of commands received from the inbox.
        """
        session = self.get(attach_id)
        session.last_seen = self.clock()
        commands = session.take(max(0.0, min(float(wait or 0), INBOX_WAIT_MAX)))
        session.last_seen = self.clock()
        return commands

    def detach(self, attach_id: str) -> None:
        """
        Removes a session attachment and closes its associated session.

        Args:
            attach_id: The ID of the session to detach.
        """
        with self._lock:
            session = self._sessions.pop(attach_id, None)
        if session is not None:
            session.close()

    # --- web side ----------------------------------------------------------------------

    def send_message(self, attach_id: str, text: str) -> None:
        """
        Sends a user message to the CLI session.

        Args:
            attach_id: The ID of the session.
            text: The text content of the message.

        Raises:
            AgentApiError: If the text is empty, or if the session is currently busy.
        """
        session = self.get(attach_id)
        if not (text or "").strip():
            raise AgentApiError(400, _t("error.send_message_empty"))
        if session.busy:
            raise AgentApiError(409, _t("error.session_busy"))
        session.busy = True  # until the CLI starts the turn (its ``user`` event) and ends it (``done``)
        session.send({"type": "message", "text": text})

    def answer_permission(self, attach_id: str, request_id: str, decision: str, totp: Optional[str] = None) -> str:
        """
        Forwards a permission answer from the web client to the CLI session.

        Args:
            attach_id: The ID of the session.
            request_id: The ID of the permission request being answered.
            decision: The decision ("yes", "no", or "always").
            totp: Optional TOTP code required if the tool needs authentication.

        Returns:
            str: The decision that was ultimately sent to the CLI.

        Raises:
            AgentApiError: If the request ID is not found, the decision is invalid, or TOTP is required but missing/invalid.
        """
        session = self.get(attach_id)
        pending = session.pending.get(request_id)
        if pending is None:
            raise AgentApiError(404, _t("error.permission_request_not_found", request_id=request_id))
        if decision not in DECISIONS:
            raise AgentApiError(400, _t("error.invalid_decision"))
        if pending.get("needs_totp") and decision != "no":
            if not totp:
                raise AgentApiError(401, _t("error.totp_required"))
            if self.totp is None or not self.totp.verify(totp):
                raise AgentApiError(401, _t("error.invalid_totp"))
            decision = "yes"
        session.send({"type": "permission", "request_id": request_id, "decision": decision})
        return decision

    def cancel(self, attach_id: str) -> None:
        """
        Sends a cancel signal to the attached session.

        Args:
            attach_id: The ID of the session to cancel.
        """
        self.get(attach_id).send({"type": "cancel"})