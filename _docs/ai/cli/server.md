## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **server** | [ai/cli/server.py](/ai/cli/server.py) |

This component serves as the primary command-line interface entry point for the "Brain Server," responsible for managing and running the core server functionality, including model serving, agent orchestration, and hosting the web UI. It provides various subcommands to control the server's operational modes, such as starting the main server, relaying inference requests to a remote server, or configuring security features.

Architecturally, this file acts as a high-level CLI dispatcher. It delegates specific tasks to specialized services and modules, such as using [ai/modules/server/services/auth.md] for TOTP setup or [ai/modules/server/services/frontend.md] for managing web UI versions. It relies on [ai/cli/base.md] for command registration and [ai/services/directory_manager.md] to manage configuration persistence.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `register` | Function | Registers the main "server" command structure with the provided subparsers. |
| `add_legacy` | Function | Adds legacy command-line arguments to an existing parser. |
| `totp_setup` | Function | Creates or replaces the server's TOTP secret and prints the provisioning URI for authenticator apps. |
| `frontend` | Function | Handles commands related to managing web UI versions, allowing users to list available versions or pin a specific version in the configuration. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The component initializes and structures the CLI using `add_command` and `add_actions`. The `totp_setup` function checks for existing TOTP secrets before generating a new one via `AuthService`. The `frontend` function reads and writes the `config.json` file to determine and set the active frontend version based on user input (`list` or `use`).
- **Side Effects:** Reads and writes to the filesystem (specifically `config.json` via `DirectoryManager`). Interacts with standard input (`input()`) for user confirmation during TOTP setup.
- **Error Handling:** `totp_setup` handles the case where a secret already exists, prompting the user for confirmation before overwriting. `frontend` handles cases where requested frontend versions are missing from the cache or if the requested version's API level is incompatible with the server's current API level, raising errors and exiting.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- None

**Module Dependencies:**
- **Standard/External:** `sys`, `os`, `json`, `qrcode` (optional)
- **Internal:** [ai/cli/base.md], [ai/color.md], [ai/functions.md], [ai/modules/server/services/auth.md], [ai/modules/server/services/totp.md], [ai/modules/server/services/frontend.md], [ai/services/directory_manager.md]
