"""
Prompt files for the web editor: list, read, create, update and delete.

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
    Prompt files under a system folder, with an optional user folder that overrides it.

    Paths are relative to either folder, without ``.md`` ("system-prompt/chat/brief"). Every
    path is checked so that it can't escape its folder. Without ``user_dir`` the system folder
    is the only one and writes go there (older behaviour, used by tests and tools).
    """

    def __init__(self, root_dir: Path, logger: Optional[Any] = None, user_dir: Optional[Path] = None):
        """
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
        return self.user_dir or self.root_dir

    def _folders(self) -> List[tuple]:
        """``(source, folder)`` in lookup order."""
        if self.user_dir is None:
            return [("system", self.root_dir)]
        return [("user", self.user_dir), ("system", self.root_dir)]

    def _log(self, message: str) -> None:
        if callable(self.logger):
            try:
                self.logger(message)
            except Exception:
                pass  # Avoid logging failures from breaking flow

    def _resolve_in(self, base: Path, prompt_path: str) -> Path:
        """
        The absolute ``.md`` file of ``prompt_path`` inside ``base``.

        Raises:
            InvalidPathError: The path contains '..' or resolves outside ``base``.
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
        """The file a write of ``prompt_path`` goes to (kept for older callers)."""
        return self._resolve_in(self.write_dir, prompt_path)

    def _existing(self, prompt_path: str) -> Dict[str, Path]:
        """``{source: file}`` of every folder that has ``prompt_path``."""
        found = {}
        for source, base in self._folders():
            path = self._resolve_in(base, prompt_path)
            if path.is_file():
                found[source] = path
        return found

    def list_prompts(self, sub_folder: Optional[str] = None) -> List[Dict]:
        """
        Every prompt under both folders (or under ``sub_folder`` of them), sorted by name.

        Returns:
            Dicts with ``name``, ``path``, ``last_modified``, ``source`` ("user" or "system",
            the file a load uses) and ``has_default`` (a system copy exists under the user one,
            so deleting the user copy reverts to it).

        Raises:
            InvalidPathError: ``sub_folder`` is outside the prompt folders.
            PromptAccessError: A folder can't be read.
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
        The content of a prompt, user copy first.

        Raises:
            PromptNotFoundError: Neither folder has it.
            PromptAccessError: The file can't be read.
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
        Writes a prompt to the user folder (a user copy overrides a system one).

        Raises:
            PromptAccessError: The file can't be written.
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
        """Saves a new prompt in the user folder."""
        self.save_prompt(prompt_path, content)
        return {"message": _t("status.prompt_created_successfully", prompt_path=prompt_path), "path": prompt_path,
                "source": "user" if self.user_dir else "system"}

    def update_prompt(self, prompt_path: str, content: str) -> Dict[str, str]:
        """Saves a prompt in the user folder, overriding a system default of the same path."""
        self.save_prompt(prompt_path, content)
        return {"message": _t("status.prompt_saved", prompt_path=prompt_path), "path": prompt_path,
                "source": "user" if self.user_dir else "system"}

    def delete_prompt(self, prompt_path: str) -> Dict[str, Any]:
        """
        Deletes the user copy of a prompt; a system default of the same path then applies again.

        Returns:
            ``{reverted: True}`` when a system default now applies.

        Raises:
            PromptNotFoundError: Neither folder has it.
            PromptConflictError: Only a shipped default exists (it would come back on the next start).
            PromptAccessError: The file can't be deleted.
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
