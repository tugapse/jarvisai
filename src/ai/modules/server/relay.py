"""Relay mode helpers: ``ai --server --relay URL`` runs the website, agent runs and tools on this
machine and sends model inference to the Brain Server at URL (see BrainHub relay mode)."""

import socket
from typing import Optional
from urllib.parse import urlparse


def normalize_relay_url(url: Optional[str]) -> Optional[str]:
    """
    Normalizes the Brain Server URL provided for relay mode.

    Ensures the URL has a scheme (defaults to http if missing) and removes any trailing slash.

    Args:
        url: The raw URL string provided by the user.

    Returns:
        The normalized URL string, or None if the input was empty or None.
    """
    url = (url or "").strip().rstrip("/")
    if not url:
        return None
    if "://" not in url:
        url = f"http://{url}"
    return url


def is_self_relay(relay_url: str, host: str, port) -> bool:
    """
    Checks if the provided relay URL points to this local server instance.

    This prevents infinite request loops when the agent attempts to relay inference
    to itself.

    Args:
        relay_url: The URL of the Brain Server to relay to.
        host: The hostname of the current machine.
        port: The port number the current server is listening on.

    Returns:
        True if the relay_url resolves to this machine, False otherwise.
    """
    try:
        parsed = urlparse(relay_url)
        relay_port = parsed.port or (443 if parsed.scheme == "https" else 80)
    except ValueError:
        return False
    if relay_port != int(port):
        return False
    relay_host = (parsed.hostname or "").lower()
    local = {"localhost", "0.0.0.0", "::", "::1", "", str(host or "").lower()}
    try:
        hostname = socket.gethostname()
        local.update({hostname.lower(), socket.getfqdn().lower()})
        local.update(socket.gethostbyname_ex(hostname)[2])  # this machine's own IPs
    except OSError:
        pass
    return relay_host in local or relay_host.startswith("127.")