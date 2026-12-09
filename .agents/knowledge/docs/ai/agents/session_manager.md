# AgentSessionManager (`src/ai/agents/session_manager.py`)

This file manages the persistence, storage, and retrieval of agent session states, ensuring that agent runs can be resumed and tracked across different working directories.

## Look here to
- How do I find the storage path for a session based on its working directory hash?
- Where is the logic to migrate old session storage from system logs to the new agent storage location?
- How can I commit a new orchestrator state to a session journal, including compression options?
- How do I list all active sessions and retrieve their initial user request?
- What is the process for reading a specific state (turn) from a session journal file?

## Not here
- The definition of the agent's working directory: handled by [ai/tools/base.md](/ai/tools/base.md).
- The core logging mechanism: handled by [ai/functions.md](/ai/functions.md).
- Directory structure management and root path resolution: handled by [ai/services/directory_manager.md](/ai/services/directory_manager.md).

## How it works
### Initializing a Session Manager
1. `AgentSessionManager.__init__` is called with a `session_id` and optional `working_directory`.
2. The `working_directory` is normalized and hashed to create `self.parent_dir` (16-char SHA256 prefix).
3. `self.storage_dir` is constructed using `AgentSessionManager._get_agents_storage_root()`.
4. `_ensure_storage` is called to create `self.storage_dir` and write the `MANIFEST_FILE` if it doesn't exist.

### Committing a State
1. `AgentSessionManager.commit` is called with `orchestrator_state`.
2. `_read_lines` reads existing journal entries from `self.session_path`.
3. The next `turn` number is calculated using `_entry_turn`.
4. The payload is created, optionally compressed using `zlib` and `base64` if `compress=True`.
5. The new entry is appended to the lines, and the list is truncated to keep only the first state and the last `KEEP_STATES` (3).
6. The file is atomically updated using `os.replace` to `self.session_path`.

### Retrieving a Session State
1. `AgentSessionManager.get_session` is called with an optional `turn_index`.
2. It reads all lines from `self.session_path`.
3. The entry at `turn_index` is loaded.
4. If the entry is compressed, it is decompressed and deserialized; otherwise, it is deserialized directly.
5. The state dictionary is returned.

### Listing Sessions by Directory
1. `AgentSessionManager.list_sessions` normalizes the input `working_directory` and calculates the corresponding `parent_dir`.
2. It iterates through files in the derived `storage_dir`.
3. For each JSON file, it reads line-by-line, attempting to extract the initial user request using `_extract_user_request_from_entry` on the first non-empty line.

## Changing it
### Modifying State Retention Policy
1. Change the `KEEP_STATES` class attribute in `AgentSessionManager`.
2. This affects how many past states are kept in the journal during `commit`.

### Changing Storage Location Logic
1. Modify `AgentSessionManager._get_agents_storage_root` to alter how `DirectoryManager().get_agent_sessions_directory()` is called or to change the legacy migration path.
2. If the legacy path changes, update `AgentSessionManager._migrate_legacy_storage` accordingly.

### Altering State Extraction Logic
1. Modify `AgentSessionManager._extract_user_request_from_entry` to look for new keys or structures within the `orchestrator_state` dictionary when determining the initial user request.

## Contracts & pitfalls
- The session journal (`.json` file) must maintain a newline-delimited JSON format for `_read_lines` and `list_sessions` to function correctly.
- `commit` relies on `_entry_turn` correctly parsing the `turn` field; older journals lacking this field will default to `fallback` (current line count).
- `get_session` assumes that if a state is compressed, the structure will contain `"compressed": True` and `"data"`.
- `list_sessions_detailed` relies on `os.path.getmtime` being accurate for sorting; file system metadata changes can affect ordering.
- `_extract_user_request_from_entry` has complex fallback logic; if the state structure changes significantly, this method may fail to find the initial request.

## Configuration
No configuration.
