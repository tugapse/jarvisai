"""Shares an ``ai agent`` chat with the JARVIS server running on this machine, so the web client can
watch it live and drive it (see modules/server/services/attached_sessions.py).

The chat keeps running every turn itself. ``ServerLink`` registers the session, pushes the events
the chat shows (batched by a background thread) and long-polls the server's inbox for what the
web sends: a message, a permission answer, a cancel. Every failure is silent: when the server is
gone the chat goes on as before, and the link registers again when the server comes back.
"""

import os
import queue
import threading
import time
from typing import Any, Callable, Dict, List, Optional

import ai.functions as func

PUSH_INTERVAL = 0.2      # seconds between pushes while events come in
HEARTBEAT = 10.0         # seconds between pushes when nothing happens (the server expires at 30)
INBOX_WAIT = 25          # inbox long-poll, seconds
RETRY = 5.0              # seconds before trying again after the server failed to answer
MAX_BATCH = 400


def jsonable(value: Any) -> Any:
    """
    Converts a value, recursively, ensuring that everything JSON cannot hold is turned into strings.

    Args:
        value: The value to process.

    Returns:
        The processed value suitable for JSON serialization.
    """
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, dict):
        return {str(k): jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [jsonable(v) for v in value]
    return str(value)


def share_enabled(prog) -> bool:
    """
    Checks if the agent session sharing is enabled based on the program's configuration.

    Args:
        prog: The program object containing configuration settings.

    Returns:
        True if sharing is enabled, False otherwise.
    """
    from ai.config import ProgramSetting
    config = getattr(prog, "config", None)
    value = config.get(ProgramSetting.AGENT_SHARE_SESSION) if config is not None else None
    if value is None:
        return True
    return value is True or str(value).strip().lower() in ("true", "on", "yes", "1", "auto")


class ServerLink:
    """
    Manages the connection and synchronization between the local AI agent session and a remote JARVIS server.

    This class handles registering the session, pushing chat events to the server, and long-polling
    the server's inbox for commands originating from the web client.
    """

    def __init__(self, control: Any, info: Dict[str, Any], on_command: Callable[[dict], None]):
        """
        Initializes the ServerLink instance.

        Args:
            control: A ServerControl object providing endpoint and local token for the server.
            info: A dictionary containing session metadata (e.g., session_id, cwd, pipeline, model).
            on_command: A callable function that processes commands received from the web client.
        """
        self.control = control
        self.info = dict(info, pid=os.getpid())
        self.on_command = on_command
        self.attach_id: Optional[str] = None
        self._events: "queue.Queue[dict]" = queue.Queue()
        self._stop = threading.Event()
        self._registered = threading.Event()
        self._lock = threading.Lock()
        self._threads: List[threading.Thread] = []

    @property
    def endpoint(self) -> str:
        """
        Gets the endpoint URL of the connected server.

        Returns:
            The server endpoint string.
        """
        return self.control.endpoint

    @classmethod
    def connect(cls, info: Dict[str, Any], on_command: Callable[[dict], None]) -> Optional["ServerLink"]:
        """
        Attempts to find and connect to a local JARVIS server.

        It iterates through available local servers, attempts to establish a connection,
        and returns the ServerLink instance if successful.

        Args:
            info: Session metadata to register with the server.
            on_command: The callback function for incoming commands.

        Returns:
            An initialized ServerLink instance, or None if no suitable server is found or connects.
        """
        from ai.services.local_server import LocalServerFinder
        from ai.services.server_control import ServerControl

        servers = LocalServerFinder().servers()
        for server in servers:
            control = ServerControl(server)
            if not control.token:
                continue
            link = cls(control, info, on_command)
            if link._register():
                link.start()
                return link
        return None

    # --- requests ----------------------------------------------------------------------

    def _call(self, method: str, path: str, body: Optional[dict] = None, timeout: Optional[float] = 10.0) -> Any:
        """
        Performs a generic API call to the connected server.

        Args:
            method: The HTTP method (e.g., "POST", "GET").
            path: The specific API path segment.
            body: Optional dictionary payload for the request.
            timeout: The request timeout in seconds.

        Returns:
            The response from the server.
        """
        return self.control._call(method, f"/api/v1/agent{path}", body, timeout=timeout, protected=True)

    def _register(self) -> bool:
        """
        Registers the current session information with the server.

        If successful, it sets the internal attach_id and signals that the link is registered.

        Returns:
            True if registration was successful, False otherwise.
        """
        try:
            answer = self._call("POST", "/attached", {k: self.info.get(k) for k in
                                                      ("session_id", "cwd", "pipeline", "model", "pid")})
        except Exception as e:
            func.debug(f"ServerLink: attach failed: {e}")
            self._registered.clear()
            return False
        with self._lock:
            self.attach_id = answer.get("attach_id")
        self._registered.set()
        return bool(self.attach_id)

    def _lost(self, error: Exception, attach_id: Optional[str]) -> None:
        """
        Handles connection loss or server expiration.

        If the error indicates the server is gone ("not found"), it clears the registration state
        to allow the push loop to attempt re-registration. Otherwise, it waits and retries.

        Args:
            error: The exception encountered during a server call.
            attach_id: The attach ID associated with the failed call.
        """
        func.debug(f"ServerLink: {error}")
        if "not found" in str(error).lower():
            with self._lock:
                if attach_id != self.attach_id:
                    return
                self.attach_id = None
            self._registered.clear()
        else:
            self._stop.wait(RETRY)

    # --- lifecycle ---------------------------------------------------------------------

    def start(self) -> None:
        """
        Starts the background threads responsible for pushing events and polling the inbox.
        """
        for target, name in ((self._push_loop, "server-link-push"), (self._inbox_loop, "server-link-inbox")):
            thread = threading.Thread(target=target, daemon=True, name=name)
            thread.start()
            self._threads.append(thread)

    def close(self) -> None:
        """
        Gracefully shuts down the link.

        It flushes any remaining queued events and attempts to detach the session from the server.
        """
        self._flush()
        self._stop.set()
        attach_id = self.attach_id
        if attach_id:
            try:
                self._call("DELETE", f"/attached/{attach_id}", timeout=3.0)
            except Exception as e:
                func.debug(f"ServerLink: detach failed: {e}")

    # --- what the chat tells us ----------------------------------------------------------

    def emit(self, event: Dict[str, Any]) -> None:
        """
        Queues a chat event to be sent to the server.

        This method is thread-safe and never blocks.

        Args:
            event: The event dictionary to queue.
        """
        if not self._stop.is_set():
            self._events.put(jsonable(event))

    def update(self, **changes: Any) -> None:
        """
        Updates the session metadata (e.g., pipeline, model) on the server.

        If the session is registered and changes are provided, it spawns a thread to send
        a PATCH request to the server.

        Args:
            **changes: Keyword arguments representing the metadata fields to update.
        """
        changes = {k: v for k, v in changes.items() if v}
        self.info.update(changes)
        attach_id = self.attach_id
        if not attach_id or not changes:
            return

        def send():
            try:
                self._call("PATCH", f"/attached/{attach_id}", changes)
            except Exception as e:
                self._lost(e, attach_id)
        threading.Thread(target=send, daemon=True, name="server-link-update").start()

    # --- background ------------------------------------------------------------------

    def _drain(self) -> List[dict]:
        """
        Drains all queued events, merging consecutive 'token' events into a single entry.

        Returns:
            A list of batched and processed event dictionaries.
        """
        batch: List[dict] = []
        while len(batch) < MAX_BATCH:
            try:
                event = self._events.get_nowait()
            except queue.Empty:
                break
            if event.get("type") == "token" and batch and batch[-1].get("type") == "token":
                batch[-1] = dict(batch[-1], text=(batch[-1].get("text") or "") + (event.get("text") or ""))
            else:
                batch.append(event)
        return batch

    def _flush(self) -> bool:
        """
        Sends the currently queued events to the server in a batch.

        Returns:
            True if the flush was successful, False otherwise.
        """
        batch = self._drain()
        attach_id = self.attach_id
        if not attach_id or not self._registered.is_set():
            return False
        try:
            self._call("POST", f"/attached/{attach_id}/events", {"events": batch})
            return True
        except Exception as e:
            self._lost(e, attach_id)
            return False

    def _push_loop(self) -> None:
        """
        The background loop responsible for periodically pushing queued events to the server.

        It respects PUSH_INTERVAL and HEARTBEAT timing.
        """
        last = time.monotonic()
        while not self._stop.is_set():
            self._stop.wait(PUSH_INTERVAL)
            if self._stop.is_set():
                break
            if not self._registered.is_set():
                if not self._register():
                    self._stop.wait(RETRY)
                continue
            if not self._events.empty() or time.monotonic() - last >= HEARTBEAT:
                self._flush()
                last = time.monotonic()

    def _inbox_loop(self) -> None:
        """
        The background loop responsible for long-polling the server's inbox for incoming commands.

        It waits for commands and passes them to the user-defined on_command callback.
        """
        while not self._stop.is_set():
            attach_id = self.attach_id
            if not attach_id or not self._registered.is_set():
                self._stop.wait(1.0)
                continue
            try:
                commands = self._call("GET", f"/attached/{attach_id}/inbox?wait={INBOX_WAIT}",
                                      timeout=INBOX_WAIT + 10)
            except Exception as e:
                if not self._stop.is_set():
                    self._lost(e, attach_id)
                continue
            for command in commands if isinstance(commands, list) else []:
                if isinstance(command, dict):
                    try:
                        self.on_command(command)
                    except Exception as e:
                        func.debug(f"ServerLink: command failed: {e}")