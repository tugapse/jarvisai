## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **server** | [cli/server.py](/cli/server.py) |

This component defines the command-line interface (CLI) structure and core logic for the "Brain Server." Its primary responsibility is to act as the central hub for running the server, managing different operational modes (like relaying inference), and providing administrative functions such as TOTP setup and frontend version management.

It serves as a high-level controller within the application architecture. It orchestrates interactions with various services, such as `AuthService` for security, `DirectoryManager` for configuration persistence, and `frontend` services for managing the web UI deployment, allowing external clients to interact with the server's capabilities.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `register` | Function | Registers the main `server` command structure with the provided subparsers, setting up arguments for relay, modules, and sub-commands like `totp-setup` and `frontend`. |
| `add_legacy` | Function | Adds legacy command-line arguments (`--server`, `--relay`, etc.) to an existing parser, primarily for backward compatibility. |
| `totp_setup` | Function | Handles the creation or replacement of the server's TOTP secret. It prompts the user, generates the secret and provisioning URI, and optionally prints a QR code. |
| `frontend` | Function | Manages the server's web UI versions. It can list available cached versions or pin a specific version (or 'bundled') in the configuration file. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The CLI is built using command grouping (`add_command`) and argument parsing. The `totp_setup` function manages state by checking for an existing secret before generating a new one. The `frontend` function reads and writes the `SERVER_FRONTEND_VERSION` to `config.json` based on user input.
- **Side Effects:** The code reads and writes to the filesystem (specifically `config.json` via `DirectoryManager`). `totp_setup` interacts with the user via `input()` and `sys.exit()`. `frontend` interacts with the filesystem to check for cached frontend versions.
- **Error Handling:** `totp_setup` handles the case where a TOTP secret already exists, prompting the user for confirmation before overwriting. `frontend` handles missing frontend versions by exiting with an error code (1) and checks API level compatibility before pinning a version.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- None explicitly defined in the scope, but relies on configuration loaded via `DirectoryManager` (e.g., `config.json`).

**Module Dependencies:**
- **Standard/External:** `sys`, `os`, `json`, `qrcode` (optional).
- **Internal:** [ai.cli.base](/ai/cli/base.py), [ai.functions](/ai/functions.py), [ai.color](/ai/color.py), [ai.modules.server.services.auth.AuthService](/ai/modules/server/services/auth.py), [ai.modules.server.services.totp.provisioning_uri](/ai/modules/server/services/totp.py), [ai.services.directory_manager.DirectoryManager](/ai/services/directory_manager.py), [ai.modules.server.services.frontend](/ai/modules/server/services/frontend.py).