# AgentSessionManager (`src/ai/agents/session_manager.py`)

This file manages the persistence, storage structure, and retrieval of agent session states, ensuring that session history is maintained according to defined limits.

## Look here to
- How do I find the storage path for a session based on its working directory hash?
- What is the process for migrating old agent session storage locations?
- How can I commit a new orchestrator state to the session journal, including compression options?
- Where can I find a list of all tracked projects and their associated working directories?
- How do I retrieve the full orchestrator state for a specific turn index?
- How is the initial user request extracted from a saved session state?

## Not here
- The definition of the orchestrator state structure itself (it is passed in).
- The implementation details of file system operations outside of session storage (e.g., general directory creation is handled by [ai/services/directory_manager.py](/ai/services/directory_manager.md)).
- The definition of the `DirectoryManager` class.

## How it works
### Initializing Session Storage
1. `AgentSessionManager.__init__` calculates the session's parent directory hash (`self.parent_dir`) from the provided `working_directory`.
2. It determines the storage directory path using `AgentSessionManager._get_agents_storage_root()`.
3. `AgentSessionManager._get_agents_storage_root()` calls `DirectoryManager().get_agent_sessions_directory()` and executes `AgentSessionManager._migrate_legacy_storage` to ensure legacy data is moved.
4. `AgentSessionManager.__init__` calls `self._ensure_storage()` to create the directory and write the `manifest.json` if it doesn't exist.

### Committing State
1. `AgentSessionManager.commit` reads existing journal lines using `self._read_lines`.
2. It calculates the next `turn` number using `self._entry_turn`.
3. The state is packaged into a payload, which may be compressed and base64 encoded if `compress=True`.
4. The new entry is appended to the list of lines.
5. If the total number of lines exceeds `KEEP_STATES + 1`, the list is truncated to keep the first state and the last `KEEP_STATES`.
6. The lines are written atomically to a temporary file (`.tmp`) and then renamed to `self.session_path`.

### Retrieving State
1. `AgentSessionManager.get_session` reads all lines from `self.session_path`.
2. It selects the line at `turn_index`.
3. It checks for the `"compressed"` flag; if present, it decodes and decompresses the data before returning the `"state"`.
4. `AgentSessionManager.list_sessions_detailed` iterates over all session files, reads the last line, and uses `AgentSessionManager._read_entry_state` to get the last state, then falls back to `AgentSessionManager._extract_user_request_from_entry` on the first line if the last state lacks a user request.

## Changing it
### Changing State Retention Policy
1. Modify the `KEEP_STATES` class attribute in `AgentSessionManager`.
2. This change affects how many historical states are kept in the journal file during `AgentSessionManager.commit`.

### Modifying Session Path Derivation
1. Update the logic within `AgentSessionManager._get_agents_storage_root` if the root storage location needs to change.
2. This may require updating how `DirectoryManager` is called or how `AgentSessionManager._migrate_legacy_storage` is invoked.

## Contracts & pitfalls
- The session journal file (`.json`) must contain newline-separated JSON objects, where the first entry is the initial request state.
- `AgentSessionManager.commit` relies on `_entry_turn` correctly parsing the `"turn"` field; older journals lacking this field will use the fallback count.
- `AgentSessionManager.get_session` assumes that if the file exists, the line at `turn_index` is valid JSON, or it will return `None` upon failure.
- `AgentSessionManager._extract_user_request_from_entry` relies on specific keys (`"user_request"`, `"request"`, `"prompt"`, or structures within `"agents"`/`"memory"`) being present in the state dictionary.

## Configuration
No configuration.
