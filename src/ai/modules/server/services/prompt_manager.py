"""Prompt files for the web editor: list, read, create, update and delete.

Prompts live in two folders with the same layout: ``<root>/user`` and ``<root>/system``. The user
folder wins (as when a chat or a pipeline loads a prompt). ``system/`` holds JARVIS's shipped
defaults and is rewritten from the templates on every start, so every write goes to ``user/``:
saving a system prompt creates a user copy that overrides it, and deleting that copy brings the
default back. A prompt that exists only in ``system/`` can't be deleted (it would come back).
"""

from pathlib import Path
from typing import List, Dict, Optional, Any
import os
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    """
    Translates a localized string key.

    Args:
        key: The localization key.
        **kwargs: Additional arguments to format into the string.

    Returns:
        The translated string.
    """
    return LocaleService.get_instance().get(f"modules.server.services.prompt_manager.{key}", **kwargs)


class PromptError(Exception):
    """Base exception for prompt-related errors."""
    pass


class PromptNotFoundError(PromptError):
    """Raised when a requested prompt file does not exist."""
    pass


class InvalidPathError(PromptError):
    """Raised when a provided path would escape the root prompt directory."""
    pass


class PromptAccessError(PromptError):
    """Raised on generic access/IO errors while handling prompts."""
    pass


class PromptConflictError(PromptError):
    """Raised for a change that can't be made, e.g. deleting a shipped default prompt."""
    pass


class PromptManager:
    """
    Manages prompt files stored in a system directory, with an optional user directory
    that overrides system defaults.

    Paths are relative to either folder, without ``.md`` ("system-prompt/chat/brief"). Every
    path is checked so that it can't escape its folder. Without ``user_dir`` the system folder
    is the only one and writes go there (older behaviour, used by tests and tools).
    """

    def __init__(self, root_dir: Path, logger: Optional[Any] = None, user_dir: Optional[Path] = None):
        """
        Initializes the PromptManager.

        Args:
            root_dir: The system prompts folder (shipped defaults).
            logger: Optional logger/callback for debug/info messages.
            user_dir: The user folder: looked up first and the only one written to.
        """
        self.root_dir: Path = Path(root_dir).resolve()
        self.user_dir: Optional[Path] = Path(user_dir).resolve() if user_dir else None
        self.logger = logger

    @property
    def write_dir(self) -> Path:
        """
        Gets the directory where prompts are written (user_dir if present, otherwise root_dir).

        Returns:
            The path to the directory where prompts are saved.
        """
        return self.user_dir or self.root_dir

    def _folders(self) -> List[tuple]:
        """
        Determines the lookup order of prompt folders.

        Returns:
            A list of tuples, where each tuple is (source, folder), ordered by lookup precedence.
        """
        if self.user_dir is None:
            return [("system", self.root_dir)]
        return [("user", self.user_dir), ("system", self.root_dir)]

    def _log(self, message: str) -> None:
        """
        Logs a message if a logger has been provided.

        Args:
            message: The message string to log.
        """
        if callable(self.logger):
            try:
                self.logger(message)
            except Exception:
                pass  # Avoid logging failures from breaking flow

    def _resolve_in(self, base: Path, prompt_path: str) -> Path:
        """
        Resolves the absolute path for a prompt file within a given base directory.

        This method enforces path safety to prevent directory traversal attacks.

        Args:
            base: The base directory (system or user).
            prompt_path: The path to the prompt relative to the base directory (without .md).

        Returns:
            The absolute Path object pointing to the .md file.

        Raises:
            InvalidPathError: If the path contains '..' or resolves outside the base directory.
        """
        if ".." in prompt_path.replace("\\", "/").split("/"):
            self._log(_t("error.invalid_path_component", prompt_path=prompt_path))
            raise InvalidPathError(_t("error.path_cannot_contain_dot_dot"))
        resolved = (base / prompt_path).with_suffix(".md").resolve()
        if base not in resolved.parents:
            self._log(_t("error.invalid_path_access_attempt", resolved=resolved, base=base))
            raise InvalidPathError(_t("error.access_outside_allowed_prompt_directory"))
        return resolved

    def _resolve_prompt_path(self, prompt_path: str) -> Path:
        """
        Resolves the file path where a prompt should be written, based on the write directory.

        Args:
            prompt_path: The path to the prompt.

        Returns:
            The absolute Path object where the prompt will be saved.
        """
        return self._resolve_in(self.write_dir, prompt_path)

    def _existing(self, prompt_path: str) -> Dict[str, Path]:
        """
        Checks all configured folders to find all existing instances of a given prompt path.

        Args:
            prompt_path: The path to the prompt.

        Returns:
            A dictionary mapping the source ('user' or 'system') to the absolute Path object of the file.
        """
        found = {}
        for source, base in self._folders():
            path = self._resolve_in(base, prompt_path)
            if path.is_file():
                found[source] = path
        return found

    def list_prompts(self, sub_folder: Optional[str] = None) -> List[Dict]:
        """
        Lists all available prompts across both system and user directories, optionally filtered by a sub-folder.

        The list is sorted by name. Each entry indicates the source that will be used for loading.

        Args:
            sub_folder: An optional string specifying a subdirectory within the prompt folders to search.

        Returns:
            A list of dictionaries, each containing details about a prompt:
            - 'name': The base name of the prompt file.
            - 'path': The relative path key used to reference the prompt.
            - 'last_modified': The modification timestamp of the file.
            - 'source': The source ('user' or 'system') that will be loaded.
            - 'has_default': Boolean indicating if a system default exists that the user copy overrides.

        Raises:
            InvalidPathError: If the provided sub_folder attempts to escape the prompt directories.
            PromptAccessError: If there is an I/O error reading one of the prompt folders.
        """
        entries: Dict[str, Dict] = {}
        for source, base in reversed(self._folders()):
            search = base
            if sub_folder:
                search = (base / sub_folder).resolve()
                if search != base and base not in search.parents:
                    raise InvalidPathError(_t("error.access_outside_allowed_prompt_directory"))
            if not search.is_dir():
                continue
            try:
                for file_path in search.rglob("*.md"):
                    if not file_path.is_file():
                        continue
                    relative = file_path.relative_to(base)
                    if relative.parts and relative.parts[0] == "backup":
                        continue  # template sync keeps replaced system files there
                    key = relative.with_suffix("").as_posix()
                    entries[key] = {
                        "name": relative.stem,
                        "path": key,
                        "last_modified": file_path.stat().st_mtime,
                        "source": source,
                        # system is listed first, so a user copy finds its default already here
                        "has_default": source == "user" and key in entries,
                    }
            except Exception as e:
                self._log(_t("error.failed_to_read_prompts", e=e))
                raise PromptAccessError(_t("error.failed_to_read_prompts", e=e))
        return sorted(entries.values(), key=lambda item: item["name"])

    def load_prompt(self, prompt_path: str) -> str:
        """
        Loads the content of a prompt, prioritizing the user-defined version over the system default.

        Args:
            prompt_path: The path key of the prompt to load.

        Returns:
            The full text content of the prompt.

        Raises:
            PromptNotFoundError: If the prompt does not exist in either the user or system folder.
            PromptAccessError: If there is an error reading the file content.
        """
        found = self._existing(prompt_path)
        if not found:
            raise PromptNotFoundError(_t("error.prompt_not_found", prompt_path=prompt_path))
        path = found.get("user") or found["system"]
        try:
            return path.read_text(encoding="utf-8")
        except Exception as e:
            raise PromptAccessError(_t("error.error_reading_prompt", prompt_path=prompt_path, e=e))

    def save_prompt(self, prompt_path: str, content: str) -> None:
        """
        Writes or updates a prompt in the user folder, creating a user override.

        Args:
            prompt_path: The path key of the prompt to save.
            content: The string content to write to the prompt file.

        Raises:
            PromptAccessError: If there is an error writing to the file system.
        """
        path = self._resolve_prompt_path(prompt_path)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_name(path.name + ".tmp")
            tmp.write_text(content, encoding="utf-8")
            os.replace(tmp, path)
        except Exception as e:
            raise PromptAccessError(_t("error.failed_to_save_prompt", prompt_path=prompt_path, e=e))

    def read_prompt(self, prompt_path: str) -> str:
        """Alias for load_prompt."""
        return self.load_prompt(prompt_path)

    def create_prompt(self, prompt_path: str, content: str) -> Dict[str, str]:
        """
        Creates a new prompt by saving it exclusively in the user folder.

        Args:
            prompt_path: The path key for the new prompt.
            content: The initial content of the prompt.

        Returns:
            A dictionary confirming the creation, including the message, path, and source.
        """
        self.save_prompt(prompt_path, content)
        return {"message": _t("status.prompt_created_successfully", prompt_path=prompt_path), "path": prompt_path,
                "source": "user" if self.user_dir else "system"}

    def update_prompt(self, prompt_path: str, content: str) -> Dict[str, str]:
        """
        Updates an existing prompt by saving it in the user folder, overriding any system default.

        Args:
            prompt_path: The path key of the prompt to update.
            content: The new content for the prompt.

        Returns:
            A dictionary confirming the update, including the message, path, and source.
        """
        self.save_prompt(prompt_path, content)
        return {"message": _t("status.prompt_saved", prompt_path=prompt_path), "path": prompt_path,
                "source": "user" if self.user_dir else "system"}

    def delete_prompt(self, prompt_path: str) -> Dict[str, Any]:
        """
        Deletes the user copy of a prompt. If only a system default exists, this operation is blocked.

        Args:
            prompt_path: The path key of the prompt to delete.

        Returns:
            A dictionary indicating if the deletion reverted the prompt to the system default state.

        Raises:
            PromptNotFoundError: If the prompt does not exist in either folder.
            PromptConflictError: If only a shipped default exists and cannot be deleted.
            PromptAccessError: If there is an I/O error during deletion.
        """
        found = self._existing(prompt_path)
        if not found:
            raise PromptNotFoundError(_t("error.prompt_not_found", prompt_path=prompt_path))
        if self.user_dir is not None and "user" not in found:
            raise PromptConflictError(
                _t("error.built_in_prompt_cannot_be_deleted", prompt_path=prompt_path))
        path = found.get("user") or found["system"]
        try:
            path.unlink()
        except Exception as e:
            raise PromptAccessError(_t("error.failed_to_delete_prompt", prompt_path=prompt_path, e=e))
        return {"reverted": "system" in found and "user" in found}