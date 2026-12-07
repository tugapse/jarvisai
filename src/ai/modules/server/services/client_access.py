"""
Who is looking at the open routes (chat sessions): a paired device (or a browser on the server's
own machine) sees everything; an unpaired browser sees only the sessions it created, recognised by its ``jarvis_client`` cookie.
"""
from dataclasses import dataclass
from typing import Optional

from ai.modules.server.services.auth import CLIENT_HEADER, CLIENT_ID_COOKIE, COOKIE_NAME, owner_key


@dataclass
class Viewer:
    paired: bool
    owner: Optional[str]   # owner_key of this browser, None for clients without the cookie (CLI)

    def can_see(self, session_owner: Optional[str]) -> bool:
        return self.paired or (self.owner is not None and session_owner == self.owner)

    def can_write(self, session_owner: Optional[str], exists: bool) -> bool:
        """Writing into a session: paired, a new session, the browser's own, or a cookie-less client (CLI)."""
        if self.paired or not exists:
            return True
        if self.owner is None:
            return True   # jarvis CLI clients / relays: unchanged behaviour
        return session_owner == self.owner


def client_id(request) -> Optional[str]:
    """
    The browser's id: from its cookie, or the one the middleware just issued when the request comes
    from the web UI (X-Jarvis-Client) — that response sets the cookie. None for other clients.
    """
    sent = request.cookies.get(CLIENT_ID_COOKIE)
    if sent:
        return sent
    issued = getattr(request.state, "client_id", None)
    return issued if issued and request.headers.get(CLIENT_HEADER) else None


def viewer(request) -> Viewer:
    auth = getattr(request.app.state, "auth", None)
    if auth is None:
        return Viewer(paired=False, owner=owner_key(client_id(request)))
    ip = request.client.host if request.client else ""
    device = auth.peek_device(request.cookies.get(COOKIE_NAME), request.headers.get("authorization"),
                              local=auth.is_local_request(ip, request.headers.get("host"), request.headers))
    return Viewer(paired=device is not None, owner=owner_key(client_id(request)))


def requester_name(request) -> str:
    """Who sends a request, for activity lines: the paired device's name, else the client's address."""
    ip = request.client.host if request.client else ""
    auth = getattr(request.app.state, "auth", None)
    if auth is not None:
        try:
            local = auth.is_local_request(ip, request.headers.get("host"), request.headers)
            device = auth.peek_device(request.cookies.get(COOKIE_NAME), request.headers.get("authorization"),
                                      local=local)
            if device and device.get("name"):
                return str(device["name"])
        except Exception:
            pass
    return ip or "unknown"


def client_label(client) -> str:
    """``think: agent: thinking`` from a request's ``client`` field ({host, activity})."""
    if not client:
        return ""
    host = str(client.get("host") or "").strip()
    activity = str(client.get("activity") or "").strip()
    if activity.startswith("busy: "):
        activity = activity[len("busy: "):]
    return f"{host}: {activity}" if host and activity else host or activity
