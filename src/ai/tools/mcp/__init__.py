"""MCP servers as agent tools.

This package provides the necessary components for managing and exposing MCP servers as tools for the agent system.

Modules within this package handle:
- bridge.py: Starting configured MCP servers and exposing one gateway tool per server.
- config.py: Reading and writing configuration data from mcp_config.json (system, user, and project files).
- admin.py: Functions related to server administration, such as listing and enabling MCP servers.

Registered by the agent orchestrator.
"""
