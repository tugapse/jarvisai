## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| AgentSessionManager | /ai/agents/session_manager.py |

This component is responsible for the complete lifecycle management of agent sessions, including persistence, retrieval, and metadata tracking. Its primary responsibility is to serialize the complex state of an orchestrator into a durable, versioned journal file (`.json`) associated with a specific session ID and working directory hash. It handles the logic for state commitment, ensuring that only the initial state and the most recent $N$ states are retained to manage storage overhead.

The `AgentSessionManager` acts as a core state persistence service within the application architecture. It relies on hashing the user's working directory to create a unique project context, which is then used to locate and manage session files. It integrates with [DirectoryManager](/ai/services/directory_manager.md) to locate storage roots and utilizes [ai.functions](/ai/functions.md) for logging and error reporting, fitting into the system's state management layer.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `AgentSessionManager` | Class | Manages persistence for agent sessions. |
| `AgentSessionManager.get_agents_storage_root()` | Static Method | Returns the root folder path for all agent sessions after migrating legacy storage. |
| `AgentSessionManager.list_all_projects()` | Static Method | Returns a list of all tracked projects, mapping their hash to the original working directory. |
| `AgentSessionManager.get_working_directory_for_hash(hash_code)` | Static Method | Resolves the original working directory path given a session hash code by reading the session manifest. |
| `AgentSessionManager.list_sessions(working_directory)` | Static Method | Lists all sessions in a given directory, attempting to extract the initial user request for each. |
| `AgentSessionManager.list_sessions_detailed(working_directory)` | Static Method | Lists sessions with detailed metadata, sorted by last modification time. |
| `AgentSessionManager.extract_transcript(state, limit)` | Static Method | Rebuilds the visible conversation transcript from a loaded session state dictionary. |
| `AgentSessionManager.get_history_summary()` | Method | Returns a turn-by-turn summary of the session journal file for debugging. |
| `AgentSessionManager.__init__(session_id, working_directory)` | Constructor | Initializes the manager for a specific session, setting up necessary storage paths. |
| `AgentSessionManager.commit(orchestrator_state, compress)` | Method | Persists the current orchestrator state into the session journal, managing state retention. |
| `AgentSessionManager.get_session(turn_index)` | Method | Hydrates and returns a specific orchestrator state from the session journal file. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The manager uses SHA256 hashing on the working directory to create a project context. Session state is committed by appending JSON objects (potentially compressed) to a journal file, ensuring only the first and last $N$ states are kept. State retrieval involves reading the journal and deserializing the correct entry, handling both compressed (zlib/base64) and plain JSON formats.
- **Side Effects:** Reads and writes to the filesystem (creating directories, reading/writing `.json` files, using `shutil.move` during migration).
- **Error Handling:** Catches `OSError` during storage migration and file operations. Catches general `Exception` during state commitment and hydration, logging errors via `ai.functions.error`. `_entry_turn` handles JSON decoding errors gracefully by falling back to a provided value.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- None

**Module Dependencies:**
- **Standard/External:** `os`, `json`, `zlib`, `base64`, `hashlib`, `shutil`, `datetime`, `typing`
- **Internal:** [ai.functions](/ai/functions.md), [ai.services.directory_manager](/ai/services/directory_manager.md)
