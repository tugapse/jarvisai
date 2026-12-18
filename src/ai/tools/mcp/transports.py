"""
MCP transport openers for ``stdio`` (local subprocesses) and Streamable HTTP (remote servers).
"""
from contextlib import AsyncExitStack
import os
from typing import Any, Callable, Dict, Optional, Tuple

from mcp import StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.client.streamable_http import create_mcp_http_client, streamable_http_client

from ai.tools.mcp.config import expand_headers, transport_of
from ai.tools.mcp.oauth import build_oauth_provider


async def open_transport(
    stack: AsyncExitStack,
    server_name: str,
    details: Dict[str, Any],
    errlog: Any,
    *,
    token_dir: Optional[str] = None,
    interactive_oauth: bool = False,
    on_oauth_url: Optional[Callable[[str], None]] = None,
) -> Tuple[Any, Any]:
    """
    Opens the configured MCP transport inside ``stack`` and returns ``(read_stream, write_stream)``.
    """
    if transport_of(details) == "http":
        return await _open_http(
            stack,
            server_name,
            details,
            token_dir=token_dir,
            interactive_oauth=interactive_oauth,
            on_oauth_url=on_oauth_url,
        )
    return await _open_stdio(stack, details, errlog)


async def _open_stdio(stack: AsyncExitStack, details: Dict[str, Any], errlog: Any) -> Tuple[Any, Any]:
    command = str(details.get("command") or "")
    args = [str(a) for a in (details.get("args") or [])]
    env = details.get("env")
    server_env = None
    if env:
        server_env = dict(os.environ)
        server_env.update({str(k): str(v) for k, v in env.items()})
    params = StdioServerParameters(command=command, args=args, env=server_env)
    read_stream, write_stream = await stack.enter_async_context(stdio_client(params, errlog=errlog))
    return read_stream, write_stream


async def _open_http(
    stack: AsyncExitStack,
    server_name: str,
    details: Dict[str, Any],
    *,
    token_dir: Optional[str] = None,
    interactive_oauth: bool = False,
    on_oauth_url: Optional[Callable[[str], None]] = None,
) -> Tuple[Any, Any]:
    url = str(details.get("url") or "").strip()
    if not url:
        raise ValueError(f"MCP HTTP server '{server_name}' is missing 'url'.")

    headers = expand_headers(details.get("headers"))
    auth_provider = None
    auth_mode = str(details.get("auth") or "").strip().lower()
    if auth_mode == "oauth":
        if not token_dir:
            from ai.tools.mcp.config import tokens_dir
            token_dir = tokens_dir()
        auth_provider, callback_server = await build_oauth_provider(
            server_name,
            url,
            token_dir,
            interactive=interactive_oauth,
            on_url=on_oauth_url,
        )
        if callback_server is not None:
            stack.push_async_callback(callback_server.close)

    http_client = create_mcp_http_client(
        headers=headers or None,
        auth=auth_provider,
    )
    await stack.enter_async_context(http_client)

    terminate_on_close = bool(details.get("terminate_on_close", False))
    streams = await stack.enter_async_context(
        streamable_http_client(url, http_client=http_client, terminate_on_close=terminate_on_close)
    )
    # mcp 2.x yields (read_stream, write_stream, get_session_id) or (read_stream, write_stream)
    return streams[0], streams[1]
