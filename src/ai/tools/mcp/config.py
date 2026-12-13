"""
MCP server configuration: the shipped ``system/config/mcp_config.json`` merged with the user's
``user/config/mcp_config.json`` (by server name, user wins), and turning servers on or off.

Shipped servers start disabled. They are turned on per user — ``ai mcp enable NAME`` or the agent
tool ``enable_mcp_server`` — which writes only ``{"NAME": {"enabled": true}}`` to the user file, so
the rest of the shipped definition still comes from the system file.
"""
import json
import os
from typing import Any, Dict, List, Optional

CONFIG_NAME = "mcp_config.json"


def config_paths(directory=None) -> List[str]:
    """
    Determines the paths for the system and user configuration files.

    Args:
        directory: An optional DirectoryManager instance to use for path resolution.

    Returns:
        A list of two strings: [system file path, user file path].
    """
    if directory is None:
        from ai.services.directory_manager import DirectoryManager
        directory = DirectoryManager()
    return [os.path.join(directory.get_system_config_dir(), CONFIG_NAME),
            os.path.join(directory.get_user_config_directory(), CONFIG_NAME)]


def _read_servers(path: str) -> Dict[str, Any]:
    """
    Reads and parses the server configuration from a given file path.

    Args:
        path: The full path to the configuration JSON file.

    Returns:
        A dictionary where keys are server names and values are their configuration details.
        Returns an empty dictionary if the file does not exist.
    """
    if not os.path.exists(path):
        return {}
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f) or {}
    servers = data.get("mcpServers", {}) or {}
    return {name: details for name, details in servers.items() if isinstance(details, dict)}


def merge(paths: List[str], on_error=None) -> Dict[str, Dict[str, Any]]:
    """
    Merges server configurations from a list of file paths.

    The merge order is sequential: later files overwrite earlier ones for conflicting keys.
    The merge is performed key by key for server details.

    Args:
        paths: A list of configuration file paths to merge.
        on_error: An optional callable to handle exceptions encountered while reading a file.

    Returns:
        A dictionary containing all merged server configurations.
    """
    merged: Dict[str, Dict[str, Any]] = {}
    for path in paths:
        try:
            servers = _read_servers(path)
        except Exception as e:
            if on_error:
                on_error(path, e)
            continue
        for name, details in servers.items():
            merged[name] = {**merged.get(name, {}), **details}
    return merged


def load_servers(directory=None) -> Dict[str, Dict[str, Any]]:
    """
    Loads and merges all MCP server configurations from both system and user files.

    Args:
        directory: An optional DirectoryManager instance to use for path resolution.

    Returns:
        A dictionary containing the complete, merged server configurations.
    """
    return merge(config_paths(directory))


def is_enabled(details: Dict[str, Any]) -> bool:
    """
    Checks if a specific server configuration is enabled.

    By default, if the 'enabled' key is missing, the server is considered enabled.

    Args:
        details: The configuration dictionary for a single server.

    Returns:
        True if the server is enabled, False otherwise.
    """
    return details.get("enabled", True) is not False


def describe(servers: Dict[str, Dict[str, Any]], running: Optional[set] = None) -> List[Dict[str, Any]]:
    """
    Generates a list of descriptive rows for all configured servers.

    Each row includes status information such as enabled state, running status,
    auto-allow setting, description, and the constructed command string.

    Args:
        servers: The dictionary of all loaded server configurations.
        running: An optional set of server names currently running. Defaults to an empty set.

    Returns:
        A list of dictionaries, where each dictionary represents a server row.
    """
    running = running or set()
    rows = []
    for name in sorted(servers):
        d = servers[name]
        rows.append({
            "name": name,
            "enabled": is_enabled(d),
            "running": name in running,
            "auto_allow": d.get("auto_allow", True) is not False,
            "description": d.get("description", ""),
            "command": " ".join([str(d.get("command", ""))] + [str(a) for a in d.get("args", [])]).strip(),
        })
    return rows


def set_enabled(name: str, enabled: bool, directory=None) -> str:
    """
    Updates the user's configuration file to enable or disable a specific server.

    This function writes only the necessary enablement status to the user's config file,
    preserving the system configuration for all other details.

    Args:
        name: The name of the server to modify.
        enabled: The desired state (True for enabled, False for disabled).
        directory: An optional DirectoryManager instance to use for path resolution.

    Returns:
        The path to the user's configuration file that was modified.

    Raises:
        KeyError: If no server matching the provided name exists in either the system or user configuration.
    """
    system_path, user_path = config_paths(directory)
    if name not in merge([system_path, user_path]):
        raise KeyError(name)
    data: Dict[str, Any] = {}
    if os.path.exists(user_path):
        with open(user_path, "r", encoding="utf-8") as f:
            data = json.load(f) or {}
    servers = data.setdefault("mcpServers", {})
    servers.setdefault(name, {})["enabled"] = bool(enabled)
    os.makedirs(os.path.dirname(user_path), exist_ok=True)
    with open(user_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    return user_path