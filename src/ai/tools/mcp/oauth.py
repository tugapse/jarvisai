"""
OAuth 2.1 + PKCE support for remote Streamable HTTP MCP servers.

Uses the official ``mcp.client.auth.OAuthClientProvider`` with a local file token store
(chmod 0600) and a temporary loopback callback server on ``127.0.0.1:<ephemeral>``.
"""
import asyncio
import json
import os
import re
import urllib.parse
import webbrowser
from typing import Any, Callable, Dict, Optional, Tuple

from mcp.client.auth import AuthorizationCodeResult, OAuthClientProvider, TokenStorage
from mcp.shared.auth import OAuthClientInformationFull, OAuthClientMetadata, OAuthToken


def _safe_filename(server_name: str) -> str:
    safe = re.sub(r"[^a-zA-Z0-9._-]+", "_", server_name).strip("_")
    return f"{safe or 'server'}.json"


class FileTokenStorage(TokenStorage):
    """Persists OAuth tokens and dynamic client registration info per MCP server (0600)."""

    def __init__(self, token_dir: str, server_name: str):
        self.token_dir = token_dir
        self.server_name = server_name
        self.path = os.path.join(token_dir, _safe_filename(server_name))

    def _read(self) -> Dict[str, Any]:
        if not os.path.exists(self.path):
            return {}
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def _write(self, data: Dict[str, Any]) -> None:
        os.makedirs(self.token_dir, exist_ok=True)
        tmp_path = f"{self.path}.tmp"
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        try:
            os.chmod(tmp_path, 0o600)
        except OSError:
            pass
        os.replace(tmp_path, self.path)

    def has_tokens(self) -> bool:
        raw = self._read().get("tokens")
        return isinstance(raw, dict) and bool(raw.get("access_token"))

    def clear(self) -> bool:
        if not os.path.exists(self.path):
            return False
        os.remove(self.path)
        return True

    async def get_tokens(self) -> Optional[OAuthToken]:
        raw = self._read().get("tokens")
        if not isinstance(raw, dict):
            return None
        return OAuthToken.model_validate(raw)

    async def set_tokens(self, tokens: OAuthToken) -> None:
        data = self._read()
        data["tokens"] = tokens.model_dump(mode="json", exclude_none=True)
        self._write(data)

    async def get_client_info(self) -> Optional[OAuthClientInformationFull]:
        raw = self._read().get("client_info")
        if not isinstance(raw, dict):
            return None
        return OAuthClientInformationFull.model_validate(raw)

    async def set_client_info(self, client_info: OAuthClientInformationFull) -> None:
        data = self._read()
        data["client_info"] = client_info.model_dump(mode="json", exclude_none=True)
        self._write(data)


class LocalCallbackServer:
    """Ephemeral asyncio loopback HTTP server receiving the OAuth 2.1 ``/callback`` redirect."""

    def __init__(self) -> None:
        self._server: Optional[asyncio.AbstractServer] = None
        self._future: Optional[asyncio.Future[AuthorizationCodeResult]] = None
        self.port: int = 0

    @property
    def redirect_uri(self) -> str:
        return f"http://127.0.0.1:{self.port}/callback"

    async def start(self) -> str:
        loop = asyncio.get_running_loop()
        self._future = loop.create_future()
        self._server = await asyncio.start_server(self._handle_client, "127.0.0.1", 0)
        sock = self._server.sockets[0]
        self.port = int(sock.getsockname()[1])
        return self.redirect_uri

    async def wait_for_code(self, timeout: float = 180.0) -> AuthorizationCodeResult:
        if self._future is None:
            raise RuntimeError("LocalCallbackServer has not been started.")
        return await asyncio.wait_for(asyncio.shield(self._future), timeout=timeout)

    async def close(self) -> None:
        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()
            self._server = None

    async def _handle_client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            raw_line = await asyncio.wait_for(reader.readline(), timeout=10.0)
            parts = raw_line.decode("utf-8", errors="replace").split(" ")
            target = parts[1] if len(parts) >= 2 else "/"
            parsed = urllib.parse.urlparse(target)
            qs = urllib.parse.parse_qs(parsed.query)

            if parsed.path != "/callback":
                body = "Not found"
                status = "404 Not Found"
            elif "error" in qs:
                err = qs["error"][0]
                desc = qs.get("error_description", [""])[0]
                body = "<h1>Authorization denied</h1><p>You may close this tab.</p>"
                status = "400 Bad Request"
                if self._future and not self._future.done():
                    self._future.set_exception(RuntimeError(f"OAuth authorization failed: {err} {desc}".strip()))
            elif "code" in qs:
                code = qs["code"][0]
                state = qs.get("state", [None])[0]
                iss = qs.get("iss", [None])[0]
                body = "<h1>Authorization complete</h1><p>You may close this tab and return to JARVIS.</p>"
                status = "200 OK"
                if self._future and not self._future.done():
                    self._future.set_result(AuthorizationCodeResult(code=code, state=state, iss=iss))
            else:
                body = "Missing authorization code."
                status = "400 Bad Request"

            encoded = body.encode("utf-8")
            response = (
                f"HTTP/1.1 {status}\r\n"
                "Content-Type: text/html; charset=utf-8\r\n"
                f"Content-Length: {len(encoded)}\r\n"
                "Connection: close\r\n\r\n"
            ).encode("utf-8") + encoded
            writer.write(response)
            await writer.drain()
        finally:
            writer.close()
            try:
                await writer.wait_closed()
            except Exception:
                pass


async def build_oauth_provider(
    server_name: str,
    server_url: str,
    token_dir: str,
    *,
    interactive: bool = False,
    on_url: Optional[Callable[[str], None]] = None,
    timeout: float = 180.0,
) -> Tuple[OAuthClientProvider, Optional[LocalCallbackServer]]:
    """
    Creates an ``OAuthClientProvider`` backed by ``FileTokenStorage``.

    When ``interactive=False`` (background service / non-interactive run), any attempt to trigger
    a browser redirect raises a clear error instructing the user to run ``ai mcp login <name>``.
    """
    storage = FileTokenStorage(token_dir, server_name)
    callback_server: Optional[LocalCallbackServer] = None

    if interactive:
        callback_server = LocalCallbackServer()
        redirect_uri = await callback_server.start()
    else:
        redirect_uri = "http://127.0.0.1:1/callback"

    client_metadata = OAuthClientMetadata(
        client_name="JARVIS AI MCP Client",
        redirect_uris=[redirect_uri],
        grant_types=["authorization_code"],
        response_types=["code"],
        token_endpoint_auth_method="none",
    )

    async def redirect_handler(auth_url: str) -> None:
        if not interactive:
            raise RuntimeError(
                f"MCP server '{server_name}' requires OAuth authorization. Run: ai mcp login {server_name}"
            )
        if on_url:
            on_url(auth_url)
        try:
            webbrowser.open(auth_url)
        except Exception:
            pass

    async def callback_handler() -> AuthorizationCodeResult:
        if not interactive or callback_server is None:
            raise RuntimeError(
                f"MCP server '{server_name}' requires OAuth authorization. Run: ai mcp login {server_name}"
            )
        return await callback_server.wait_for_code(timeout=timeout)

    provider = OAuthClientProvider(
        server_url=server_url,
        client_metadata=client_metadata,
        storage=storage,
        redirect_handler=redirect_handler,
        callback_handler=callback_handler,
    )
    return provider, callback_server


async def _async_oauth_login(
    server_name: str,
    details: Dict[str, Any],
    token_dir: str,
    on_url: Optional[Callable[[str], None]] = None,
) -> int:
    from contextlib import AsyncExitStack
    from mcp import ClientSession
    from ai.tools.mcp.transports import open_transport

    # Clear stale tokens so login always performs a fresh interactive authorization.
    FileTokenStorage(token_dir, server_name).clear()
    async with AsyncExitStack() as stack:
        read_stream, write_stream = await open_transport(
            stack,
            server_name,
            details,
            errlog=None,
            token_dir=token_dir,
            interactive_oauth=True,
            on_oauth_url=on_url,
        )
        session = await stack.enter_async_context(ClientSession(read_stream, write_stream))
        await session.initialize()
        tools_response = await session.list_tools()
        return len(tools_response.tools)


def run_oauth_login(
    server_name: str,
    details: Dict[str, Any],
    token_dir: str,
    on_url: Optional[Callable[[str], None]] = None,
) -> int:
    """Runs the interactive OAuth 2.1 + PKCE login flow synchronously for the CLI."""
    return asyncio.run(_async_oauth_login(server_name, details, token_dir, on_url=on_url))
