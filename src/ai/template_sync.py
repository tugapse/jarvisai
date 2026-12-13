"""Keeps ``<root>/system`` in step with the shipped templates (``assets/templates/system``).

``system/`` holds JARVIS's own defaults; customisations belong in ``user/``, which is looked up first
and is never touched here. On every start each shipped file is compared with the copy in
``system/``:

- missing                → copied;
- same as shipped        → nothing to do;
- different, and still the copy JARVIS wrote last time (hash in the manifest) → replaced;
- different, and edited by hand (or no manifest yet, from an older install) → the old file is
  kept in ``system/backup/<date>/`` and then replaced.

The manifest (``system/.templates.json``) records the hash of every file as written, so later
template changes can tell "untouched" from "edited".
"""
import hashlib
import json
import logging
import os
import shutil
import time
from typing import Callable, Dict, Iterable, List, Optional
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    """
    Translates a given key using the LocaleService.

    Args:
        key: The translation key.
        **kwargs: Additional arguments to format into the string.

    Returns:
        The translated string.
    """
    return LocaleService.get_instance().get(f"template_sync.{key}", **kwargs)


MANIFEST_NAME = ".templates.json"
BACKUP_DIR = "backup"

logger = logging.getLogger(__name__)


def _sha256(path: str) -> str:
    """
    Calculates the SHA256 hash of a file at the given path.

    Args:
        path: The full path to the file.

    Returns:
        The hexadecimal representation of the file's SHA256 hash.
    """
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _template_files(src_root: str, skip: Callable[[str], bool]) -> Iterable[str]:
    """
    Generates relative paths of every file found under src_root, respecting a skip function.

    Args:
        src_root: The root directory to scan.
        skip: A callable function that takes a relative path and returns True if it should be skipped.

    Yields:
        The relative path (as a string with '/' separators) of each file.
    """
    for directory, dirs, files in os.walk(src_root):
        rel_dir = os.path.relpath(directory, src_root).replace(os.sep, "/")
        prefix = "" if rel_dir == "." else rel_dir + "/"
        dirs[:] = sorted(d for d in dirs if not skip(prefix + d))
        for name in sorted(files):
            if not skip(prefix + name):
                yield prefix + name


def _load_manifest(path: str) -> Dict[str, str]:
    """
    Loads the template manifest from the specified JSON file path.

    If the file does not exist or is invalid JSON, an empty dictionary is returned.

    Args:
        path: The full path to the manifest file.

    Returns:
        A dictionary mapping relative file paths to their recorded SHA256 hashes.
    """
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return {k: v for k, v in data.items() if isinstance(v, str)} if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def sync_system_templates(src_root: str, dst_root: str,
                          skip: Optional[Callable[[str], bool]] = None) -> List[str]:
    """
    Synchronizes the destination system templates directory with the source shipped templates directory.

    This function ensures that the files in dst_root match the state of src_root,
    while preserving user modifications by backing them up before overwriting.

    Args:
        src_root: The path to the shipped templates folder (source).
        dst_root: The path to the system templates folder (destination).
        skip: An optional function (fn(relative_path) -> bool) used to exclude specific paths from synchronization.

    Returns:
        A list of relative paths of files that were detected as user-edited and subsequently backed up.
    """
    if not os.path.isdir(src_root):
        return []
    skip = skip or (lambda rel: False)
    manifest_path = os.path.join(dst_root, MANIFEST_NAME)
    manifest = _load_manifest(manifest_path)
    new_manifest: Dict[str, str] = {}
    backed_up: List[str] = []
    backup_root = os.path.join(dst_root, BACKUP_DIR, time.strftime("%Y%m%d-%H%M%S"))
    changed = False

    for rel in _template_files(src_root, skip):
        src = os.path.join(src_root, *rel.split("/"))
        dst = os.path.join(dst_root, *rel.split("/"))
        shipped = _sha256(src)
        new_manifest[rel] = shipped
        try:
            current = _sha256(dst) if os.path.isfile(dst) else None
            if current == shipped:
                continue
            if current is not None and manifest.get(rel) != current:
                backup = os.path.join(backup_root, *rel.split("/"))
                os.makedirs(os.path.dirname(backup), exist_ok=True)
                shutil.copy2(dst, backup)
                backed_up.append(rel)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(src, dst)
            changed = True
        except OSError as e:
            logger.error(_t("error.update_failed", dst=dst, e=e))
            if rel in manifest:
                new_manifest[rel] = manifest[rel]
            else:
                new_manifest.pop(rel, None)

    if changed or new_manifest != manifest:
        try:
            os.makedirs(dst_root, exist_ok=True)
            with open(manifest_path, "w", encoding="utf-8") as f:
                json.dump(new_manifest, f, indent=2, sort_keys=True)
        except OSError as e:
            logger.error(_t("error.manifest_write_failed", manifest_path=manifest_path, e=e))

    if backed_up:
        logger.warning(_t("warn.user_edited_files_backed_up", backed_up=len(backed_up), dst_root=dst_root, backed_up1=', '.join(backed_up), backup_root=backup_root))
    return backed_up