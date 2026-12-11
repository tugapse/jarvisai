# ai/cli/server.py (`ai/cli/server.py`)

This file defines the command-line interface (CLI) structure for the Brain Server, handling server startup, relay mode configuration, web UI version management, and TOTP authenticator setup.

## Look here to
- How to run the Brain Server in relay mode pointing to a specific URL.
- Where to find the command to generate the TOTP secret for web agent tools.
- How to list or pin a specific version of the cached web UI frontend.
- How to enable or disable the local model fallback when the main Brain Server is unavailable.
- What the default values are for server operation settings.

## Not here
- The core logic for model serving or agent execution is handled elsewhere.
- The specific implementation details of TOTP provisioning are in [ai/modules/server/services/totp.py](/ai/modules/server/services/totp.md).
- The logic for managing cached frontend versions is in [ai/modules/server/services/frontend.py](/ai/modules/server/services/frontend.md).
- The underlying configuration file structure is detailed in [ai/config.md](/ai/config.md).

## How it works
### Registering CLI Commands
1. `register` is called to set up the main parser, defining the primary `server` command.
2. Sub-commands like `totp-setup`, `frontend`, and `fallback` are added to the main parser actions.
3. `add_legacy` provides compatibility arguments for older CLI usage.

### TOTP Setup Flow
1. `totp_setup` is executed if `server_totp_setup` is true.
2. It checks if TOTP is already enabled via `AuthService().totp`. If so, it prompts for replacement confirmation.
3. `guard.setup()` generates the secret.
4. The secret and provisioning URI are outputted, and an optional QR code is printed if `qrcode` is installed.
5. The secret is stored in the path specified by `guard.path` with mode 600.

### Frontend Version Management Flow
1. `frontend` is called with an action (`list` or `use`).
2. If `list`, it reads `config.json` to find the `pinned` version, checks the bundled version, and iterates through `fe.cached_versions()` to print details.
3. If `use <version>`, it validates the version against the cache and the server's `API_LEVEL`.
4. It updates `SERVER_FRONTEND_VERSION` in `config.json` and exits, requiring a server restart.

### Relay Fallback Flow
1. `fallback` is called with an action (`status`, `on [MODEL]`, `off`, or `model MODEL`).
2. The appropriate `body` dictionary is constructed based on the action.
3. `_fallback_request` attempts to contact the local server at `http://127.0.0.1:{port}/api/v1/brain/fallback`.
4. If the request succeeds and returns valid data, `_print_fallback` displays the live status.
5. If the request fails (no server running), `RelayFallback` is initialized using `prog.config`.
6. `offline.configure` applies the settings to the local configuration.
7. `_print_fallback` displays the offline status derived from the configuration.

## Changing it
### Modifying the Relay Fallback Logic
1. Adjust the logic within `_fallback_request` to change the endpoint or timeout parameters.
2. If changing the endpoint, ensure the corresponding API structure is available in the server implementation.
3. If changing the timeout, update the `httpx.Timeout` parameters in `_fallback_request`.

### Changing Frontend Version Validation
1. Modify the API level check in `frontend` when `command[0] == "use"`.
2. If the validation logic changes, ensure the dependency on `fe.API_LEVEL` in [ai/modules/server/services/frontend.py](/ai/modules/server/services/frontend.py) is understood.
3. Update the error messages in `frontend` to reflect new validation constraints.

## Contracts & pitfalls
- The `totp_setup` function always calls `sys.exit(0)` after printing the secret, regardless of success, meaning it cannot return control flow.
- The `frontend` command requires a server restart to apply changes made to `config.json` via the `use` action.
- `_fallback_request` relies on `ai.config.ProgramSetting.SERVER_PORT` being correctly set in `config.json` (defaulting to 9999).
- The fallback mechanism assumes the local server endpoint is `http://127.0.0.1:{port}/api/v1/brain/fallback`.

## Configuration
SERVER_PORT: Controls the port used by the local server when checking for fallback status. Default is 9999.
SERVER_TOTP_ENABLED: Controls whether TOTP setup is relevant (checked in `totp_setup`). Default is not explicitly set here, but implied by configuration.
SERVER_FRONTEND_VERSION: Controls which frontend version is used by the server. Default is "bundled" if not set.
