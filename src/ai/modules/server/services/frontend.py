"""Which jarvis-web build the server serves, and the per-version cache that allows rolling back.

Sources, first that exists wins:
  1. SERVER_FRONTEND_DIR: a folder with a build, served as it is (development).
  2. SERVER_FRONTEND_VERSION: a version already in the cache (~/Ai/system/frontend/<version>).
  3. The bundled ``frontend.tar.gz`` (shipped in this package by jarvis-web's release script),
     extracted into the cache under the version in its ``version.json``.
  4. The legacy ``frontend/`` folder (until the first tar.gz is committed).
  5. None: the server runs the API only.
"""

import json
import os
import shutil
import tarfile
import tempfile
from pathlib import Path
from typing import Optional, Tuple

import ai.functions as func
from ai.config import ProgramSetting
from ai.services.directory_manager import DirectoryManager
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    """
    Translates a given key using the configured LocaleService.

    :param key: The translation key.
    :param kwargs: Keyword arguments to format the translation string.
    :return: The translated string.
    """
    return LocaleService.get_instance().get(f"modules.server.services.frontend.{key}", **kwargs)


API_LEVEL = 12         # raise when the server adds endpoints a frontend may depend on
KEEP_VERSIONS = 5
PACKAGE_DIR = Path(__file__).resolve().parent.parent
BUNDLED_TAR = PACKAGE_DIR / "frontend.tar.gz"
LEGACY_DIR = PACKAGE_DIR / "frontend"


class FrontendError(Exception):
    """A frontend archive or folder that cannot be used."""


def cache_root() -> Path:
    """
    Determines and returns the root directory for storing frontend versions in the cache.

    :return: The Path object pointing to the frontend cache root.
    """
    return Path(DirectoryManager().get_system_dir()) / "frontend"


def read_version(folder: Path) -> dict:
    """
    Reads the version information from the version.json file within a specified frontend folder.

    :param folder: The Path to the frontend directory containing version.json.
    :return: A dictionary containing version metadata, or an empty dictionary if reading fails.
    """
    try:
        with open(folder / "version.json", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _safe_members(archive: tarfile.TarFile):
    """
    Validates all members within a tar archive to ensure they do not contain unsafe paths
    that could lead to directory traversal attacks.

    :param archive: The open tarfile.TarFile object.
    :raises FrontendError: If an unsafe path or non-file/directory member is found.
    :return: A list of validated tarfile.TarInfo members.
    """
    members = archive.getmembers()
    for m in members:
        name = m.name
        if name.startswith("/") or ".." in Path(name).parts:
            raise FrontendError(_t("error.unsafe_path_in_archive", name=name))
        if not (m.isfile() or m.isdir()):
            raise FrontendError(_t("error.links_and_special_files_not_allowed", name=name))
    return members


def archive_version(tar_path: Path) -> dict:
    """
    Extracts the version information from the root of a bundled tar archive.

    :param tar_path: The Path to the frontend tar.gz file.
    :raises FrontendError: If the archive cannot be opened, or if version.json is missing or invalid.
    :return: A dictionary containing the version information from version.json.
    """
    with tarfile.open(tar_path, "r:gz") as archive:
        for m in archive.getmembers():
            if m.isfile() and m.name.lstrip("./") == "version.json":
                data = json.load(archive.extractfile(m))
                if not isinstance(data, dict) or not data.get("version"):
                    raise FrontendError(_t("error.version_json_no_version"))
                return data
    raise FrontendError(_t("error.archive_no_version_json"))


def extract(tar_path: Path, root: Optional[Path] = None) -> Tuple[Path, dict]:
    """
    Extracts a tar archive into a versioned directory within the cache.

    This process is atomic: it extracts to a temporary folder and then renames it to the final target.
    It reuses an existing version if the target directory already contains index.html.

    :param tar_path: The Path to the source tar.gz archive.
    :param root: The root directory where versions should be stored (defaults to cache_root).
    :return: A tuple containing the Path to the extracted folder and its version metadata dictionary.
    :raises FrontendError: If extraction fails, the archive is invalid, or the version is unsafe.
    """
    root = root or cache_root()
    info = archive_version(tar_path)
    version = str(info["version"])
    if "/" in version or version in ("", ".", "..", "bundled"):
        raise FrontendError(_t("error.invalid_version", version=version))
    target = root / version
    if (target / "index.html").is_file():
        return target, info
    root.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix=f".{version}-", dir=root))
    try:
        with tarfile.open(tar_path, "r:gz") as archive:
            members = _safe_members(archive)
            if hasattr(tarfile, "data_filter"):  # Python 3.12+: the standard library's own guard too
                archive.extractall(tmp, members=members, filter="data")
            else:
                archive.extractall(tmp, members=members)
        if not (tmp / "index.html").is_file():
            raise FrontendError(_t("error.archive_no_index_html"))
        if target.exists():
            shutil.rmtree(target)
        os.replace(tmp, target)
    except Exception:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    func.out(_t("status.frontend_extracted", version=version, target=target))
    return target, info


def cached_versions(root: Optional[Path] = None) -> list:
    """
    Scans the cache directory and returns a list of all available frontend versions.

    The list is sorted by modification time, newest first.

    :param root: The root directory to scan (defaults to cache_root).
    :return: A list of dictionaries, each describing a cached version.
    """
    root = root or cache_root()
    found = []
    if root.is_dir():
        for folder in root.iterdir():
            if folder.is_dir() and not folder.name.startswith(".") and (folder / "index.html").is_file():
                info = read_version(folder)
                found.append({"version": folder.name, "path": str(folder), "api_level": info.get("api_level"),
                              "built_at": info.get("built_at"), "mtime": folder.stat().st_mtime})
    found.sort(key=lambda v: v["mtime"], reverse=True)
    return found


def prune(keep: int = KEEP_VERSIONS, protect: tuple = (), root: Optional[Path] = None) -> None:
    """
    Removes older versions from the cache, keeping only the specified number of newest versions
    and any versions listed in the 'protect' tuple.

    :param keep: The minimum number of newest versions to retain.
    :param protect: A tuple of version names that must not be deleted.
    :param root: The root directory of the cache to prune.
    """
    for entry in cached_versions(root)[keep:]:
        if entry["version"] not in protect:
            shutil.rmtree(entry["path"], ignore_errors=True)


def _setting(config, key: ProgramSetting) -> Optional[str]:
    """
    Safely retrieves a configuration setting value.

    :param config: The configuration object.
    :param key: The ProgramSetting key to look up.
    :return: The string value of the setting, or None if not found or empty.
    """
    try:
        value = config.get(key) if config is not None else None
    except Exception:
        value = None
    return str(value).strip() if value not in (None, "") else None


def resolve(config=None, bundled: Path = BUNDLED_TAR, legacy: Path = LEGACY_DIR,
            root: Optional[Path] = None) -> Tuple[Optional[Path], dict]:
    """
    Determines which frontend build to serve based on configuration precedence.

    The search order is:
    1. SERVER_FRONTEND_DIR (Development/Local build)
    2. SERVER_FRONTEND_VERSION (Pinned cache version)
    3. Bundled frontend.tar.gz (If available and successfully extracted)
    4. Legacy frontend/ folder
    5. None (API only)

    :param config: The configuration object containing settings.
    :param bundled: The Path to the bundled frontend tar.gz file.
    :param legacy: The Path to the legacy frontend folder.
    :param root: The root directory for the cache.
    :return: A tuple containing the Path to the chosen frontend folder and a dictionary
             describing the selection (version and source).
    """
    folder = _setting(config, ProgramSetting.SERVER_FRONTEND_DIR)
    if folder:
        path = Path(os.path.expanduser(folder))
        if (path / "index.html").is_file():
            return path, {"version": read_version(path).get("version"), "source": "dir"}
        func.out(_t("warn.dir_no_index_html", folder=folder), level="WARNING")

    root = root or cache_root()
    bundled_version = None
    if bundled.is_file():
        try:
            bundled_path, info = extract(bundled, root)
            bundled_version = str(info["version"])
        except Exception as e:
            func.error(_t("error.bundled_frontend_unusable", e=e))
            bundled_path = None
    else:
        bundled_path = None

    pinned = _setting(config, ProgramSetting.SERVER_FRONTEND_VERSION)
    if pinned and pinned != "bundled":
        path = root / pinned
        info = read_version(path)
        if not (path / "index.html").is_file():
            func.out(_t("warn.pinned_frontend_not_in_cache", pinned=pinned), level="WARNING")
        elif int(info.get("api_level") or 0) > API_LEVEL:
            func.out(_t("warn.pinned_frontend_api_level_mismatch", pinned=pinned, info=info.get('api_level'), API_LEVEL=API_LEVEL), level="WARNING")
        else:
            prune(protect=(pinned, bundled_version or ""), root=root)
            return path, {"version": pinned, "source": "pinned"}

    if bundled_path is not None:
        prune(protect=(bundled_version,), root=root)
        return bundled_path, {"version": bundled_version, "source": "bundled"}

    if (legacy / "index.html").is_file():
        return legacy, {"version": read_version(legacy).get("version"), "source": "legacy"}

    func.out(_t("warn.no_frontend_found"), level="WARNING")
    return None, {"version": None, "source": "none"}


def web_locales_dir(config, frontend_dir: Optional[Path]) -> Optional[Path]:
    """
    Determines the directory containing web UI localization files.

    It prioritizes the setting SERVER_WEB_LOCALES_DIR; otherwise, it defaults to
    the 'locales' subdirectory within the selected frontend build.

    :param config: The configuration object.
    :param frontend_dir: The Path to the currently selected frontend directory.
    :return: The Path to the locales directory, or None if no suitable directory can be determined.
    """
    folder = _setting(config, ProgramSetting.SERVER_WEB_LOCALES_DIR)
    if folder:
        return Path(os.path.expanduser(folder))
    return frontend_dir / "locales" if frontend_dir is not None else None