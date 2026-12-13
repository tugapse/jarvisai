import os
import json
import zlib
import base64
import hashlib
import shutil
from datetime import datetime, timezone
from typing import Dict, Any, Optional, List

import ai.functions as func
from ai.services.directory_manager import DirectoryManager
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    """
    Translates a localized string key using the LocaleService.

    Args:
        key: The translation key to look up.
        **kwargs: Keyword arguments to format into the string.

    Returns:
        str: The localized string.
    """
    return LocaleService.get_instance().get(f"agents.session_manager.{key}", **kwargs)


def _working_directory() -> str:
    """
    Retrieves the current working directory of the agent process.

    Returns:
        str: The path to the current working directory.
    """
    from ai.tools.base import working_directory
    return working_directory()

class AgentSessionManager:
    """
    Manages persistence for agent sessions.

    Sessions are stored in a structured directory format:
    <root>/sessions/agents/[hash]/[session_id].json
    """

    MANIFEST_FILE = "manifest.json"
    # The journal keeps the first state (the original request) and the last KEEP_STATES states.
    # Each state is the full orchestrator state, so keeping every step made long runs reach
    # tens of MB; only the last state is read back (resume), the first one for the request.
    KEEP_STATES = 3

    @staticmethod
    def _get_agents_storage_root() -> str:
        """
        Determines the root folder for all agent sessions.

        It ensures the necessary storage structure exists and migrates legacy session
        data from the old system logs directory if present.

        Returns:
            str: The root directory path for agent sessions.
        """
        directory_manager = DirectoryManager()
        root = directory_manager.get_agent_sessions_directory()
        AgentSessionManager._migrate_legacy_storage(
            os.path.join(directory_manager.get_system_logs_directory(), "agents"), root)
        return root

    @staticmethod
    def _migrate_legacy_storage(old_root: str, new_root: str) -> None:
        """
        Migrates session folders from an old location to the new designated storage root.

        If the old root does not exist, the function does nothing. It moves existing
        subdirectories from old_root to new_root, leaving existing files in new_root untouched.

        Args:
            old_root: The path to the legacy session storage directory.
            new_root: The path to the current, active session storage directory.
        """
        if not os.path.isdir(old_root):
            return
        try:
            os.makedirs(new_root, exist_ok=True)
            for name in os.listdir(old_root):
                src, dst = os.path.join(old_root, name), os.path.join(new_root, name)
                if not os.path.exists(dst):
                    shutil.move(src, dst)
            if not os.listdir(old_root):
                os.rmdir(old_root)
            func.log(f"AgentSessionManager: moved agent sessions from {old_root} to {new_root}")
        except OSError as e:
            func.error(_t("error.migration_failed", old_root=old_root, e=e))

    def __init__(self, session_id: str, working_directory: Optional[str] = None):
        """
        Initializes the session manager for a specific agent session.

        This sets up the necessary directory structure based on the working directory hash
        and prepares the path for the session's journal file.

        Args:
            session_id: A unique identifier for the current agent session.
            working_directory: The directory from which the agent session originated. 
                               Defaults to the current working directory if None.
        """
        # 1. User working dir (hashed)
        self.working_directory = os.path.normpath(os.path.abspath(working_directory or _working_directory()))
        self.parent_dir = hashlib.sha256(self.working_directory.encode("utf-8")).hexdigest()[:16]
        self.session_id = session_id

        # 2. Base storage folder: sessions/agents/<hash>
        self.storage_dir = os.path.join(self._get_agents_storage_root(), self.parent_dir)

        # 3. Session file: + session_id.json
        self.session_path = os.path.join(self.storage_dir, f"{self.session_id}.json")

        func.debug(f"AgentSessionManager: Init Hash='{self.parent_dir}' | Dir='{self.working_directory}'")
        self._ensure_storage()

    def _ensure_storage(self):
        """
        Ensures the agent folder and directory metadata manifest exist.

        Creates the storage directory if it does not exist and writes the manifest file
        containing metadata about the session's working directory.
        """
        if not os.path.exists(self.storage_dir):
            os.makedirs(self.storage_dir, exist_ok=True)
            func.log(f"AgentSessionManager: Created agent storage at {self.storage_dir}")
        else:
            func.debug(f"AgentSessionManager: Agent storage verified at {self.storage_dir}")

        manifest_path = os.path.join(self.storage_dir, self.MANIFEST_FILE)
        if not os.path.exists(manifest_path):
            try:
                manifest_payload = {
                    "working_directory": self.working_directory,
                    "hash": self.parent_dir,
                    "created_at": datetime.now(timezone.utc).isoformat()
                }
                with open(manifest_path, "w", encoding="utf-8") as f:
                    json.dump(manifest_payload, f, indent=2)
            except Exception as e:
                func.error(_t("error.manifest_write_failed", value1=str(e)))

    def commit(self, orchestrator_state: Dict[str, Any], compress: bool = False):
        """
        Persists orchestrator state to the session's JSON journal (one state per line).

        Only the first state and the last ``KEEP_STATES`` are kept; each entry carries ``turn``,
        the number of states committed so far.

        Args:
            orchestrator_state: The current state dictionary of the orchestrator to save.
            compress: If True, the state data will be compressed using zlib and base64 encoded.
        """
        func.debug(f"AgentSessionManager: Committing state for {self.session_id}")

        try:
            lines = self._read_lines(self.session_path)
            turn = self._entry_turn(lines[-1], len(lines)) + 1 if lines else 1
            payload = {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "state": orchestrator_state,
                "version": "1.0",
                "turn": turn,
            }
            data = json.dumps(payload)
            if compress:
                compressed_data = base64.b64encode(zlib.compress(data.encode())).decode()
                payload = {"compressed": True, "data": compressed_data,
                           "timestamp": payload["timestamp"], "turn": turn}
                data = json.dumps(payload)

            lines.append(data)
            if len(lines) > self.KEEP_STATES + 1:
                lines = lines[:1] + lines[-self.KEEP_STATES:]
            tmp_path = self.session_path + ".tmp"
            with open(tmp_path, "w", encoding="utf-8") as f:
                f.write("\n".join(lines) + "\n")
            os.replace(tmp_path, self.session_path)

            func.log(f"AgentSessionManager: State committed to {self.session_path}")

        except Exception as e:
            func.error(_t("error.commit_failed", session_id=self.session_id, value1=str(e)))

    @staticmethod
    def _read_lines(path: str) -> List[str]:
        """
        Reads all non-empty lines from a specified file path.

        Args:
            path: The path to the file.

        Returns:
            List[str]: A list of stripped lines from the file.
        """
        if not os.path.exists(path):
            return []
        with open(path, "r", encoding="utf-8") as f:
            return [line.rstrip("\n") for line in f if line.strip()]

    @staticmethod
    def _entry_turn(line: str, fallback: int) -> int:
        """
        Extracts the turn number from a journal line.

        If the line is malformed or lacks a valid 'turn' field, the fallback value is returned.

        Args:
            line: A string representing a journal entry.
            fallback: The value to return if parsing fails or the turn is invalid.

        Returns:
            int: The extracted turn number.
        """
        try:
            turn = json.loads(line).get("turn")
        except (ValueError, AttributeError):
            return fallback
        return turn if isinstance(turn, int) and turn > 0 else fallback

    def get_session(self, turn_index: int = -1) -> Optional[Dict[str, Any]]:
        """
        Re-inflates the orchestrator state from the agent file at a specific turn index.

        Args:
            turn_index: The zero-based index of the state entry to retrieve. Defaults to -1 (last entry).

        Returns:
            Optional[Dict[str, Any]]: The deserialized orchestrator state, or None if the file is missing or an error occurs.
        """
        if not os.path.exists(self.session_path):
            func.debug(f"AgentSessionManager: No state file found at {self.session_path}. Starting fresh.")
            return None

        func.log(f"AgentSessionManager: Hydrating from {self.session_path} (Index: {turn_index})")

        try:
            with open(self.session_path, "r", encoding="utf-8") as f:
                lines = f.readlines()
                if not lines:
                    return None
                
                entry = json.loads(lines[turn_index])

                if entry.get("compressed"):
                    decompressed = zlib.decompress(base64.b64decode(entry["data"]))
                    state = json.loads(decompressed)["state"]
                else:
                    state = entry["state"]
                
                return state

        except Exception as e:
            func.error(_t("error.hydration_failed", value1=str(e)))
            return None

    @staticmethod
    def get_working_directory_for_hash(hash_code: str) -> Optional[str]:
        """
        Resolves the original working directory from a parent directory hash code.

        This reads the manifest file associated with the given hash to find the original path.

        Args:
            hash_code: The 16-character SHA256 hash prefix representing the working directory.

        Returns:
            Optional[str]: The original working directory path, or None if the manifest is not found or readable.
        """
        manifest_path = os.path.join(AgentSessionManager._get_agents_storage_root(), hash_code, AgentSessionManager.MANIFEST_FILE)
        if os.path.exists(manifest_path):
            try:
                with open(manifest_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    return data.get("working_directory")
            except Exception:
                return None
        return None

    @staticmethod
    def list_all_projects() -> List[Dict[str, str]]:
        """
        Returns all tracked projects mapping their hash to the original working directory.

        Iterates through all subdirectories in the agents storage root and retrieves metadata
        from the manifest file of each directory.

        Returns:
            List[Dict[str, str]]: A list where each dictionary contains 'hash' and 'working_directory'.
        """
        agents_base = AgentSessionManager._get_agents_storage_root()
        if not os.path.exists(agents_base):
            return []

        projects = []
        for hash_dir in sorted(os.listdir(agents_base)):
            target = os.path.join(agents_base, hash_dir)
            if not os.path.isdir(target):
                continue
            
            working_dir = AgentSessionManager.get_working_directory_for_hash(hash_dir)
            projects.append({
                "hash": hash_dir,
                "working_directory": working_dir or "Unknown"
            })
        return projects

    @staticmethod
    def _extract_user_request_from_entry(entry: Dict[str, Any]) -> Optional[str]:
        """
        Extracts the initial user request from a committed session payload entry.

        It searches several common locations within the state dictionary (direct fields,
        history sequences, memory containers) for the first non-empty user message.

        Args:
            entry: A single JSON entry dictionary from the session file.

        Returns:
            Optional[str]: The extracted user request string, or None if not found.
        """
        state = entry.get("state", {}) if isinstance(entry, dict) else {}
        if not isinstance(state, dict):
            return None

        direct_value = state.get("user_request") or state.get("request") or state.get("prompt")
        if isinstance(direct_value, str) and direct_value.strip():
            return direct_value.strip()

        # [Truncated helper logic remains identical]
        def extract_from_sequence(items: Any) -> Optional[str]:
            if not isinstance(items, list): return None
            for item in items:
                if not isinstance(item, dict): continue
                if item.get("from") == "USER" and item.get("message"):
                    return str(item["message"]).strip()
                if item.get("role") == "user" and item.get("content"):
                    return str(item["content"]).strip()
            return None

        for container_name in ("agents", "memory"):
            container = state.get(container_name)
            if not isinstance(container, dict): continue
            for value in container.values():
                if isinstance(value, dict):
                    for key in ("history", "messages_received", "messages"):
                        message = extract_from_sequence(value.get(key))
                        if message: return message
                elif isinstance(value, list):
                    message = extract_from_sequence(value)
                    if message: return message

        top_level_history = state.get("history")
        message = extract_from_sequence(top_level_history)
        if message: return message

        return None

    @staticmethod
    def list_sessions(working_directory: Optional[str] = None) -> list:
        """
        Lists all agent sessions in the specified working directory.

        It scans the relevant storage directory, reads the first line of each session file,
        and attempts to extract the initial user request associated with that session.

        Args:
            working_directory: Optional path to filter sessions by their originating directory. 
                               Defaults to the current working directory.

        Returns:
            list: A list of dictionaries, each containing 'session_id', 'filename', and 'user_request'.
        """
        normalized_dir = os.path.normpath(os.path.abspath(working_directory or _working_directory()))
        parent_dir = hashlib.sha256(normalized_dir.encode("utf-8")).hexdigest()[:16]

        storage_dir = os.path.join(AgentSessionManager._get_agents_storage_root(), parent_dir)

        func.debug(f"AgentSessionManager: Searching for sessions in '{storage_dir}'")

        if not os.path.exists(storage_dir):
            return []

        sessions = []
        for filename in sorted(os.listdir(storage_dir)):
            if not filename.endswith(".json") or filename == AgentSessionManager.MANIFEST_FILE:
                continue

            session_id = filename[:-5]
            session_path = os.path.join(storage_dir, filename)
            user_request = None

            try:
                with open(session_path, "r", encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if not line:
                            continue
                        try:
                            entry = json.loads(line)
                            user_request = AgentSessionManager._extract_user_request_from_entry(entry)
                            if user_request:
                                break
                        except json.JSONDecodeError:
                            continue
            except OSError:
                user_request = None

            sessions.append({
                "session_id": session_id,
                "filename": session_id,
                "user_request": user_request,
            })

        return sessions

    @staticmethod
    def _read_entry_state(line: str) -> Optional[Dict[str, Any]]:
        """
        Decodes one journal line (plain or compressed) into its state dict.

        Args:
            line: A string representing a journal entry.

        Returns:
            Optional[Dict[str, Any]]: The deserialized state dictionary, or None if decoding fails.
        """
        entry = json.loads(line)
        if entry.get("compressed"):
            entry = json.loads(zlib.decompress(base64.b64decode(entry["data"])))
        state = entry.get("state")
        return state if isinstance(state, dict) else None

    @staticmethod
    def list_sessions_detailed(working_directory: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        Lists agent sessions for a working directory with metadata for pickers,
        most recently updated first.

        Args:
            working_directory: Directory the sessions originated from. Defaults to cwd.

        Returns:
            A list of dicts with 'session_id', 'user_request', 'last_user_message',
            'updated_at' (epoch seconds), 'turns' (committed states) and 'iteration'.
        """
        normalized_dir = os.path.normpath(os.path.abspath(working_directory or _working_directory()))
        parent_dir = hashlib.sha256(normalized_dir.encode("utf-8")).hexdigest()[:16]
        storage_dir = os.path.join(AgentSessionManager._get_agents_storage_root(), parent_dir)
        if not os.path.isdir(storage_dir):
            return []

        sessions = []
        for filename in os.listdir(storage_dir):
            if not filename.endswith(".json") or filename == AgentSessionManager.MANIFEST_FILE:
                continue
            path = os.path.join(storage_dir, filename)
            try:
                with open(path, "r", encoding="utf-8") as f:
                    lines = [line for line in f if line.strip()]
                updated_at = os.path.getmtime(path)
            except OSError:
                continue
            if not lines:
                continue

            last_state: Dict[str, Any] = {}
            try:
                last_state = AgentSessionManager._read_entry_state(lines[-1]) or {}
            except Exception:
                pass
            user_request = last_state.get("user_request")
            if not user_request:
                try:
                    user_request = AgentSessionManager._extract_user_request_from_entry(json.loads(lines[0]))
                except Exception:
                    user_request = None

            sessions.append({
                "session_id": filename[:-5],
                "user_request": user_request,
                "last_user_message": last_state.get("last_user_message") or user_request,
                "updated_at": updated_at,
                "turns": AgentSessionManager._entry_turn(lines[-1], len(lines)),
                "iteration": last_state.get("iteration", 0),
            })

        sessions.sort(key=lambda s: s["updated_at"], reverse=True)
        return sessions

    @staticmethod
    def extract_transcript(state: Optional[Dict[str, Any]], limit: int = 8) -> List[Dict[str, str]]:
        """
        Rebuilds the visible conversation (user messages and agent replies) from a saved state.

        Args:
            state: A session state as returned by ``get_session``.
            limit: Maximum number of most recent entries to return.

        Returns:
            A list of {'role': 'user'|'agent', 'agent': name, 'text': str}, oldest first.
        """
        if not state:
            return []
        agents = (state.get("memory") or {}).get("agents") or {}
        transcript: List[Dict[str, str]] = []
        for name, mem in agents.items():
            if not isinstance(mem, dict):
                continue
            for item in list(mem.get("history") or []) + list(mem.get("messages_received") or []):
                if not isinstance(item, dict):
                    continue
                if item.get("from") == "USER" and item.get("message"):
                    entry = {"role": "user", "agent": name, "text": str(item["message"])}
                elif item.get("from") == "SELF" and item.get("response"):
                    entry = {"role": "agent", "agent": name, "text": str(item["response"])}
                else:
                    continue
                # Delegated messages may be mirrored in several agents' memories.
                if not transcript or transcript[-1]["text"] != entry["text"]:
                    transcript.append(entry)
        # Sessions saved before the Sentinel kept the user's messages may have lost them all:
        # the request itself is still in the state, so the transcript starts with it.
        request = str(state.get("user_request") or "").strip()
        if request and not any(e["role"] == "user" for e in transcript):
            transcript.insert(0, {"role": "user", "agent": state.get("current_agent") or "", "text": request})
        return transcript[-limit:] if limit else transcript

    def get_history_summary(self) -> list:
        """
        Returns turn-by-turn summary for debugging purposes.

        Reads the entire session journal file and extracts key metadata (turn number, 
        timestamp, agent identity, and iteration count) from each committed state.

        Returns:
            list: A list of dictionaries summarizing each turn in the session.
        """
        if not os.path.exists(self.session_path):
            return []
        
        history = []
        with open(self.session_path, "r", encoding="utf-8") as f:
            for i, line in enumerate(f):
                try:
                    entry = json.loads(line)
                    state = entry.get("state", {})
                    history.append({
                        "turn": entry.get("turn", i + 1),
                        "timestamp": entry["timestamp"],
                        "agent": state.get("current_agent", "UNKNOWN"),
                        "iteration": state.get("iteration")
                    })
                except Exception:
                    continue
        return history