# MCP Tools (`ai/tools/mcp/__init__.py`)

This file serves as the entry point for the MCP tools, acting as a namespace that exposes functionality related to MCP servers, configuration management, and administrative controls.

## Look here to
- find the module responsible for starting configured MCP servers and exposing gateway tools
- locate the code for reading and writing the `mcp_config.json` file
- access the administrative functions like `list_mcp_servers` or `enable_mcp_server`
- understand how the MCP tools are registered with the agent orchestrator

## Not here
- The specific implementation details of starting MCP servers (see `bridge.py`).
- The exact structure of the `mcp_config.json` (see `config.py`).
- The full implementation of administrative actions (see `admin.py`).

## How it works
Definitions only: no runtime flow. This file primarily acts as a package initializer, grouping related modules (`bridge.py`, `config.py`, `admin.py`) for the agent orchestrator to discover and use the MCP tools.

## Changing it
No extension points: change the code directly.

## Contracts & pitfalls
The module is registered by the agent orchestrator; changes here affect tool discovery.

## Configuration
No configuration.
