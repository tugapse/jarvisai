# Brain Router (`src/ai/modules/server/routers/brain.py`)

This file exposes API endpoints for querying the status of the inference machine (Brain Server) and managing the local fallback model when operating in relay mode.

## Look here to
- How to get the summary status of the machine running inference (`/api/v1/brain`).
- How to check the status of the local fallback model (`/api/v1/brain/fallback`).
- How to enable or disable the local fallback model and set its model (`/api/v1/brain/fallback`).
- How to unload the model from the inference machine, either locally or remotely (`/api/v1/brain/unload`).
- What data is returned when querying the machine's status, including GPU and instance counts.

## Not here
- Detailed logic for running instances: handled by `ai/cli/ps.md`.
- GPU availability checks: handled by `ai/services/gpu_advisor.md`.
- Authentication dependency logic: handled by `ai/modules/server/routers/auth.md`.
- Remote model configuration calls: handled by `ai/modules/server/routers/model_configs.md`.

## How it works
### Getting Machine Status (Direct or Relay)
1. Request hits `brain_status` endpoint.
2. Checks `request.app.state.brain_hub` for the `hub`.
3. If `hub.relay_url` is absent, `machine_status` is called directly on the `hub` to gather local status (host, model, GPUs, etc.).
4. If `hub.relay_url` is present, `hub._relay_get` is called asynchronously to query the remote Brain Server.
5. If remote call succeeds, the remote "brain" status is returned; otherwise, an error detailing the failure is returned.

### Fallback Status Check
1. Request hits `fallback_status` endpoint, requiring device authentication via `require_device`.
2. `_fallback` verifies the request is in relay mode by checking `hub.fallback`. If not in relay mode, a 409 error is raised.
3. `fallback.status` is called asynchronously to return the fallback status.

### Fallback Model Update
1. Request hits `fallback_update` endpoint, requiring device authentication.
2. `_fallback` verifies relay mode.
3. `fallback.configure` is called asynchronously with the payload data.
4. If successful, the `auth` service is audited for the configuration change.

### Unloading Model
1. Request hits `brain_unload` endpoint, requiring device authentication.
2. Checks if `hub` exists.
3. If `hub.relay_url` is present (relay mode):
    a. `_relay` in `ai/modules/server/routers/model_configs.py` is called to send a remote unload request.
    b. The result is returned, indicating the unloaded model and host (the relay).
4. If no relay URL (local mode):
    a. Checks if the model is busy using `agents` service or `hub.busy`. If busy, a 409 error is raised.
    b. `hub.unload_brain` is called asynchronously to unload the model locally.
    c. The result is returned, indicating the unloaded model and host (local hostname).

## Changing it
### Modifying Machine Status Calculation
1. Modify `machine_status` function to include new metrics or change how existing ones (like `activity` or `slot`) are derived.
2. Ensure any new dependencies (e.g., new services) are correctly imported within `machine_status` or at the top level.

### Changing Fallback Configuration Logic
1. Modify the `FallbackUpdate` Pydantic model to accept new configuration parameters.
2. Update the `fallback.configure` call within `fallback_update` to handle the new parameters.
3. Update the audit logging in `fallback_update` if the new parameter requires tracking.

## Contracts & pitfalls
- The `brain_hub` object stored in `request.app.state` must be correctly initialized and contain `relay_url`, `fallback`, and `current_model_id` for status endpoints to function correctly.
- The `_relay_get` method on the `hub` object must correctly handle network exceptions and return a dictionary structure expected by `brain_status`.
- The `fallback` object retrieved via `_fallback` must implement a `status()` method and a `configure(enabled, model)` method.
- The `brain_unload` endpoint enforces a 409 conflict if the model is in use, relying on `hub.busy` or the `agents` service state.

## Configuration
No configuration.
