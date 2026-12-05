# ai/cli/server.py (`ai/cli/server.py`)

This file manages the command-line interface for starting and configuring the Brain Server, handling server startup modes, TOTP setup, and frontend version pinning.

## Look here to
- How do I run the server in relay mode pointing to a specific URL?
- Where is the logic to generate or replace the TOTP secret for the server?
- How can I list or pin a specific version of the web UI frontend?
- What are the available server commands besides just starting the server?
- How does the server determine which frontend version is currently active?

## Not here
- The core logic for serving models or agents is not in this file; check the main server execution path.
- Details on the structure of the cached frontend versions are in [ai/modules/server/services/frontend.py](/ai/modules/server/services/frontend.md).
- The authentication service implementation details are in [ai/modules/server/services/auth.py](/ai/modules/server/services/auth.md).
- The general CLI argument parsing structure is defined in [ai/cli/base.py](/ai/cli/base.md).

## How it works
### Server Startup and Command Dispatch
1. The script initializes the command parser using `add_command` from [ai/cli/base.py](/ai/cli/base.md).
2. It registers the main `server` command, which defaults to `server=True`.
3. Sub-commands like `totp-setup` and `frontend` are registered under the main command structure.
4. If `totp-setup` is selected, `totp_setup` is called, which checks for existing secrets in `AuthService` and prompts for replacement before generating and printing the secret via `provisioning_uri` from [ai/modules/server/services/totp.py](/ai/modules/server/services/totp.md).
5. If `frontend` is selected, `frontend` is called, which reads `config.json` via `DirectoryManager` from [ai/services/directory_manager.py](/ai/services/directory_manager.md) to determine the pinned version.
6. If the action is `list`, it reads the bundled version and iterates over cached versions from [ai/modules/server/services/frontend.py](/ai/modules/server/services/frontend.md) to display status.
7. If the action is `use <version>`, it validates the version against the cache and server API level before updating `SERVER_FRONTEND_VERSION` in `config.json`.

### Legacy Argument Handling
1. The `add_legacy` function registers arguments that map old CLI flags to the modern command structure, using `SUPPRESS` from [ai/cli/base.py](/ai/cli/base.md).

## Changing it
### Modifying Server Startup Behavior
1. Adjust the `DEFAULTS` dictionary in `ai/cli/server.py` to change the default value for `server` or `relay`.
2. If changing default behavior requires new CLI flags, use `add_command` and `add_argument` within `register` to define the new parser structure.
3. Ensure any new flags are also registered in `add_legacy` if backward compatibility is required.

### Changing Frontend Version Validation Logic
1. Modify the logic within `frontend` in `ai/cli/server.py` where it checks `if int(level) > fe.API_LEVEL:` to alter the API level compatibility check.
2. If the check relies on external data, ensure the necessary reading functions in [ai/modules/server/services/frontend.py](/ai/modules/server/services/frontend.md) are updated or that the `fe.API_LEVEL` constant is correctly set.

## Contracts & pitfalls
- The `totp_setup` function always calls `sys.exit(0)` or `sys.exit(1)` after execution, meaning it is a terminal command.
- The `frontend` command requires `config.json` to exist in the root directory managed by `DirectoryManager` for reading/writing settings.
- When using `frontend use <version>`, the server must be restarted for the change to take effect.
- The TOTP secret is stored with mode 600 in the path specified by `AuthService().totp.path`.

## Configuration
No configuration.
