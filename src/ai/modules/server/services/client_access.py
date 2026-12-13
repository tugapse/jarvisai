"""
Manages and determines the access rights and identity of clients interacting with the server.
This module defines structures and functions to check if a viewer is paired,
who they are, and whether they can view or write to specific chat sessions.
"""
from dataclasses import dataclass
from typing import Optional

from ai.modules.server.services.auth import CLIENT_HEADER, CLIENT_ID_COOKIE, COOKIE_NAME, owner_key


@dataclass
class Viewer:
    """
    Represents a client viewing the server.

    Attributes:
        paired (bool): True if the client is a paired device.
        owner (Optional[str]): The owner key of this browser, None for clients without the cookie (CLI).
    """
    paired: bool
    owner: Optional[str]   # owner_key of this browser, None for clients without the cookie (CLI)

    def can_see(self, session_owner: Optional[str]) -> bool:
        """
        Checks if this viewer can see a specific session.

        Args:
            session_owner: The owner key of the session being checked.

        Returns:
            bool: True if the viewer is paired or if they own the session.
        """
        return self.paired or (self.owner is not None and session_owner == self.owner)

    def can_write(self, session_owner: Optional[str], exists: bool) -> bool:
        """
        Checks if this viewer can write to a session.

        Args:
            session_owner: The owner key of the session being written to.
            exists: True if the session already exists.

        Returns:
            bool: True if the viewer is paired, the session is new, or if they own the session.
        """
        """Writing into a session: paired, a new session, the browser's own, or a cookie-less client (CLI)."""
        if self.paired or not exists:
            return True
        if self.owner is None:
            return True   # jarvis CLI clients / relays: unchanged behaviour
        return session_owner == self.owner


def client_id(request) -> Optional[str]:
    """
    Retrieves the client's unique identifier.

    This ID is sourced from the client's cookie, or from the state set by the middleware
    when the request originates from the web UI (via the X-Jarvis-Client header).
    It returns None for other clients.

    Args:
        request: The incoming request object.

    Returns:
        Optional[str]: The client's ID, or None if not found.
    """
    sent = request.cookies.get(CLIENT_ID_COOKIE)
    if sent:
        return sent
    issued = getattr(request.state, "client_id", None)
    return issued if issued and request.headers.get(CLIENT_HEADER) else None


def viewer(request) -> Viewer:
    """
    Determines the Viewer object for the current request.

    It checks for authentication state to determine if the client is paired.
    It uses the client ID to establish ownership.

    Args:
        request: The incoming request object.

    Returns:
        Viewer: An instance of the Viewer class describing the client's access level.
    """
    auth = getattr(request.app.state, "auth", None)
    if auth is None:
        return Viewer(paired=False, owner=owner_key(client_id(request)))
    ip = request.client.host if request.client else ""
    device = auth.peek_device(request.cookies.get(COOKIE_NAME), request.headers.get("authorization"),
                              local=auth.is_local_request(ip, request.headers.get("host"), request.headers))
    return Viewer(paired=device is not None, owner=owner_key(client_id(request)))


def requester_name(request) -> str:
    """
    Determines the name of the entity sending the request for activity logging.

    If the request comes from a paired device, it returns the device's name.
    Otherwise, it falls back to the client's IP address.

    Args:
        request: The incoming request object.

    Returns:
        str: The name of the requester or their IP address.
    """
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
    """
    Generates a descriptive label for a client based on its host and activity.

    Args:
        client: A dictionary-like object containing 'host' and 'activity' keys.

    Returns:
        str: A formatted string representing the client's label (e.g., "host: activity").
    """
    if not client:
        return ""
    host = str(client.get("host") or "").strip()
    activity = str(client.get("activity") or "").strip()
    if activity.startswith("busy: "):
        activity = activity[len("busy: "):]
    return f"{host}: {activity}" if host and activity else host or activity