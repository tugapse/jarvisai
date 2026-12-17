"""Tests for remote Streamable HTTP MCP transport, header expansion, and OAuth 2.1 helpers."""
import asyncio
import json
import os
import stat
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from mcp.shared.auth import OAuthClientInformationFull, OAuthToken

from ai.tools.mcp import config as mcp_config
from ai.tools.mcp.bridge import MCPBridge
from ai.tools.mcp.oauth import FileTokenStorage, LocalCallbackServer
from ai.tools.tool_registry import ToolRegistry


# ---------------------------------------------------------------- config & headers

def test_expand_headers_and_describe_hides_secrets(tmp_path):
    resolved = mcp_config.expand_headers(
        {"Authorization": "Bearer ${TEST_OMEGA_PAT}", "X-Static": "ok"},
        environ={"TEST_OMEGA_PAT": "omg_pat_secret_123"},
    )
    assert resolved == {"Authorization": "Bearer omg_pat_secret_123", "X-Static": "ok"}

    with pytest.raises(ValueError, match="MISSING_VAR"):
        mcp_config.expand_headers({"Authorization": "Bearer ${MISSING_VAR}"}, environ={})

    servers = {
        "omega": {
            "enabled": True,
            "description": "Remote Omega MCP",
            "url": "https://editor.omegagameengine.com/mcp",
            "headers": {"Authorization": "Bearer omg_pat_super_secret"},
            "auth": "oauth",
        }
    }
    rows = mcp_config.describe(servers, token_dir=str(tmp_path))
    assert len(rows) == 1
    row = rows[0]
    assert row["transport"] == "http"
    assert row["url"] == "https://editor.omegagameengine.com/mcp"
    assert row["command"] == "https://editor.omegagameengine.com/mcp"
    assert row["authorized"] is False
    assert "super_secret" not in json.dumps(row)


# ---------------------------------------------------------------- OAuth storage & callback

def test_file_token_storage_roundtrip_and_permissions(tmp_path):
    storage = FileTokenStorage(str(tmp_path), "omega")
    assert storage.has_tokens() is False

    token = OAuthToken(access_token="omg_pat_abc", token_type="Bearer", scope="projects:read")
    client = OAuthClientInformationFull(
        client_id="omg_client_1",
        redirect_uris=["http://127.0.0.1:9999/callback"],
    )

    async def _run():
        await storage.set_tokens(token)
        await storage.set_client_info(client)
        loaded_tok = await storage.get_tokens()
        loaded_cli = await storage.get_client_info()
        return loaded_tok, loaded_cli

    loaded_tok, loaded_cli = asyncio.run(_run())
    assert storage.has_tokens() is True
    assert loaded_tok is not None and loaded_tok.access_token == "omg_pat_abc"
    assert loaded_cli is not None and loaded_cli.client_id == "omg_client_1"

    mode = stat.S_IMODE(os.stat(storage.path).st_mode)
    assert mode == 0o600

    assert storage.clear() is True
    assert storage.has_tokens() is False


def test_local_callback_server_receives_code_and_errors():
    async def _run_success():
        srv = LocalCallbackServer()
        uri = await srv.start()
        try:
            def _hit():
                urllib.request.urlopen(f"{uri}?code=code123&state=st456").read()

            t = threading.Thread(target=_hit, daemon=True)
            t.start()
            res = await srv.wait_for_code(timeout=5.0)
            t.join(timeout=2.0)
            return res
        finally:
            await srv.close()

    res = asyncio.run(_run_success())
    assert res.code == "code123"
    assert res.state == "st456"

    async def _run_denied():
        srv = LocalCallbackServer()
        uri = await srv.start()
        try:
            def _hit():
                try:
                    urllib.request.urlopen(f"{uri}?error=access_denied").read()
                except Exception:
                    pass

            t = threading.Thread(target=_hit, daemon=True)
            t.start()
            with pytest.raises(RuntimeError, match="access_denied"):
                await srv.wait_for_code(timeout=5.0)
            t.join(timeout=2.0)
        finally:
            await srv.close()

    asyncio.run(_run_denied())


# ---------------------------------------------------------------- Streamable HTTP end-to-end

class _StatelessMcpHandler(BaseHTTPRequestHandler):
    expected_auth = "Bearer omg_pat_valid"

    def log_message(self, format, *args):
        pass

    def do_POST(self):
        if self.headers.get("Authorization") != self.expected_auth:
            body = json.dumps({"detail": "Unauthorized"}).encode("utf-8")
            self.send_response(401)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        length = int(self.headers.get("Content-Length", "0"))
        req = json.loads(self.rfile.read(length).decode("utf-8"))
        method = req.get("method")
        req_id = req.get("id")

        if method == "notifications/initialized":
            self.send_response(202)
            self.end_headers()
            return

        if method == "initialize":
            result = {
                "protocolVersion": req.get("params", {}).get("protocolVersion", "2025-03-26"),
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "mock-remote-mcp", "version": "1.0.0"},
            }
        elif method == "tools/list":
            result = {
                "tools": [{
                    "name": "ping",
                    "description": "Echo a message over remote HTTP MCP.",
                    "inputSchema": {
                        "type": "object",
                        "properties": {"msg": {"type": "string"}},
                        "required": ["msg"],
                    },
                }]
            }
        elif method == "tools/call":
            msg = req.get("params", {}).get("arguments", {}).get("msg", "")
            result = {"content": [{"type": "text", "text": f"pong:{msg}"}], "isError": False}
        else:
            result = {}

        body = json.dumps({"jsonrpc": "2.0", "id": req_id, "result": result}).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def test_mcp_bridge_connects_and_calls_remote_streamable_http(tmp_path, monkeypatch):
    server = ThreadingHTTPServer(("127.0.0.1", 0), _StatelessMcpHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    monkeypatch.setenv("TEST_REMOTE_MCP_TOKEN", "omg_pat_valid")
    cfg_path = tmp_path / "mcp_config.json"
    cfg_path.write_text(json.dumps({
        "mcpServers": {
            "remote_omega": {
                "enabled": True,
                "description": "Mock remote MCP server",
                "url": f"http://127.0.0.1:{port}/mcp",
                "headers": {"Authorization": "Bearer ${TEST_REMOTE_MCP_TOKEN}"},
            }
        }
    }))

    registry = ToolRegistry()
    bridge = MCPBridge(registry, log_dir=str(tmp_path / "logs"), token_dir=str(tmp_path / "tokens"))
    try:
        bridge.load_from_config(str(cfg_path))
        assert "remote_omega" in bridge.sessions
        assert "ping" in bridge.server_schemas["remote_omega"]

        out = registry.execute_tool("remote_omega", {"action": "execute", "command": "ping", "msg": "hello"})
        assert "pong:hello" in json.dumps(out)
    finally:
        registry.get_all_tools().pop("remote_omega", None)
        bridge.close()
        server.shutdown()
        server.server_close()
