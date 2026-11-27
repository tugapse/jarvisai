## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **AgentSessionManager** | [agents/session_manager.py](/agents/session_manager.py) |

This component is responsible for the persistence layer of agent sessions. It manages the lifecycle of an agent's state by saving, loading, and tracking the history of an orchestrator's execution across multiple turns. It ensures that long-running processes can be resumed exactly where they left off by maintaining a journal of state snapshots.

It functions as a core service within the application architecture, acting as the state management backbone for agents. It relies on `DirectoryManager` from [ai.services.directory_manager](/ai/services/directory_manager.md) to handle file system locations and interacts with [ai.functions](/ai/functions.md) for logging operations.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `AgentSessionManager` | Class | Manages persistence for agent sessions, handling storage setup and state serialization/deserialization. |
| `AgentSessionManager._get_agents_storage_root` | Static Method | Determines and returns the root directory where all agent sessions are stored, handling legacy migration. |
| `AgentSessionManager._migrate_legacy_storage` | Static Method | Moves agent session directories from an old system log location to the new, standardized storage location. |
| `AgentSessionManager.__init__` | Method | Initializes the manager for a specific session ID, calculating necessary storage paths based on the working directory hash. |
| `AgentSessionManager.commit` | Method | Persists the current orchestrator state to the session's journal file, optionally compressing the data. |
| `AgentSessionManager._read_lines` | Static Method | Reads all non-empty lines from the session journal file. |
| `AgentSessionManager._entry_turn` | Static Method | Parses a journal line to determine the committed turn number, providing a fallback if parsing fails. |
| `AgentSessionManager.get_session` | Method | Retrieves and deserializes the orchestrator state from the session file at a specified turn index. |
| `AgentSessionManager.get_working_directory_for_hash` | Static Method | Resolves the original working directory path given a 16-character hash prefix. |
| `AgentSessionManager.list_all_projects` | Static Method | Scans the entire agent storage root to list all tracked projects, mapping hashes to their original working directories. |
| `AgentSessionManager._extract_user_request_from_entry` | Static Method | Searches a session state dictionary for the initial user request across various structured fields. |
| `AgentSessionManager.list_sessions` | Static Method | Lists all sessions within a specified working directory, attempting to extract the initial user request for each. |
| `AgentSessionManager._read_entry_state` | Static Method | Decodes a single journal line, handling both plain text and compressed (zlib/base64) entries. |
| `AgentSessionManager.list_sessions_detailed` | Static Method | Lists sessions for a directory, providing detailed metadata like last update time, turn count, and user request. |
| `AgentSessionManager.extract_transcript` | Static Method | Reconstructs the conversation history from a loaded session state, limiting the output to the most recent entries. |
| `AgentSessionManager.get_history_summary` | Method | Reads the entire session journal to provide a turn-by-turn summary of key session metadata. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The manager uses a hash of the working directory to create a unique storage subdirectory. State persistence is achieved by appending JSON-encoded entries (which may be compressed) to a journal file (`.json`). The `commit` method enforces state retention by keeping only the first state and the last `KEEP_STATES` entries. State retrieval (`get_session`) relies on reading specific lines from this journal.
- **Side Effects:** Reads and writes to the filesystem extensively (creating directories, reading/writing JSON files, using `shutil.move`). It interacts with the filesystem to manage session state persistence.
- **Error Handling:** Catches `OSError` during migration and file operations. `commit` and `get_session` wrap logic in broad `try...except` blocks, logging errors via `ai.functions.error` upon failure to maintain operational continuity. `_entry_turn` handles JSON decoding errors gracefully by using a fallback value.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `os`, `json`, `zlib`, `base64`, `hashlib`, `shutil`, `datetime`, `typing`.
- **Internal:** [ai.functions](/ai/functions.md), [ai.services.directory_manager](/ai/services/directory_manager.md).