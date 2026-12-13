"""Local-first resolution of Hugging Face models.

Before any ``from_pretrained`` call, look for the model on disk (explicit path or a complete
snapshot in the local HF hub cache). When found, the snapshot path is loaded with
``local_files_only=True`` so ``huggingface.co`` is never contacted. The network is only used when nothing usable exists locally and offline mode (``HF_HUB_OFFLINE`` / ``TRANSFORMERS_OFFLINE``)
is not forced.
"""
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterable, List, Optional, Sequence

import ai.functions as func
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    """
    Translates a key using the configured LocaleService.

    :param key: The translation key.
    :param kwargs: Additional keyword arguments to pass to the translation.
    :return: The translated string.
    """
    return LocaleService.get_instance().get(f"core.hf_cache.{key}", **kwargs)


OFFLINE_ENV_VARS = ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE")
_TRUTHY = {"1", "true", "yes", "on"}

WEIGHT_PATTERNS = ("*.safetensors", "*.bin", "*.pt", "*.pth", "*.h5", "*.msgpack", "*.ckpt")
WEIGHT_INDEX_PATTERNS = ("*.safetensors.index.json", "*.bin.index.json")

SOURCE_PATH = "path"
SOURCE_CACHE = "cache"
SOURCE_REMOTE = "remote"


class ModelNotCachedError(OSError):
    """
    Raised when offline mode is forced and the model is not available locally.
    """
    pass


@dataclass(frozen=True)
class ResolvedModel:
    """
    Represents the resolved location and loading constraints for a model.

    :param model_id: The original identifier of the model.
    :param name_or_path: The absolute path or model ID to load from.
    :param local_files_only: Whether loading should strictly use local files.
    :param source: Where the model was found (SOURCE_PATH, SOURCE_CACHE, or SOURCE_REMOTE).
    """
    model_id: str
    name_or_path: str
    local_files_only: bool
    source: str

    @property
    def is_local(self) -> bool:
        """
        Checks if the model is sourced from a local path or cache.
        :return: True if the source is not remote.
        """
        return self.source != SOURCE_REMOTE


def offline_forced() -> bool:
    """
    Checks if offline mode is enforced via environment variables.

    :return: True if HF_HUB_OFFLINE or TRANSFORMERS_OFFLINE is set to a truthy value.
    """
    return any(os.environ.get(var, "").strip().lower() in _TRUTHY for var in OFFLINE_ENV_VARS)


def hub_cache_dirs(extra_dirs: Optional[Iterable[os.PathLike]] = None) -> List[Path]:
    """
    Determines candidate Hugging Face hub cache directories.

    It checks environment variables (HF_HUB_CACHE, HUGGINGFACE_HUB_CACHE, HF_HOME, XDG_CACHE_HOME)
    and defaults to ~/.cache/huggingface/hub, prioritizing specific paths first.

    :param extra_dirs: An optional iterable of additional directories to check.
    :return: A list of unique Path objects representing potential cache locations.
    """
    candidates: List[Path] = [Path(d) for d in (extra_dirs or [])]
    for var in ("HF_HUB_CACHE", "HUGGINGFACE_HUB_CACHE"):
        if os.environ.get(var):
            candidates.append(Path(os.environ[var]))
    if os.environ.get("HF_HOME"):
        candidates.append(Path(os.environ["HF_HOME"]) / "hub")
    if os.environ.get("XDG_CACHE_HOME"):
        candidates.append(Path(os.environ["XDG_CACHE_HOME"]) / "huggingface" / "hub")
    candidates.append(Path.home() / ".cache" / "huggingface" / "hub")

    unique: List[Path] = []
    for path in candidates:
        path = path.expanduser()
        if path not in unique:
            unique.append(path)
    return unique


def repo_folder_names(model_id: str, default_org: Optional[str] = None) -> List[str]:
    """
    Generates possible cache folder names for a given model ID.

    These names follow the pattern ``models--org--repo`` or ``models--repo``.

    :param model_id: The identifier of the model (e.g., "bert-base-uncased").
    :param default_org: An optional default organization name.
    :return: A list of potential folder names.
    """
    repo_id = model_id.strip().strip("/")
    if not repo_id:
        return []
    names = []
    if "/" not in repo_id and default_org:
        names.append(f"models--{default_org}--{repo_id}")
    names.append("models--" + repo_id.replace("/", "--"))
    return names


def _has_weights(snapshot: Path) -> bool:
    """
    Checks if a snapshot directory contains usable weight files.

    It checks for index files (which require checking for corresponding shards)
    or any non-empty weight files.

    :param snapshot: The Path object pointing to the model snapshot directory.
    :return: True if usable weights are found, False otherwise.
    """
    for pattern in WEIGHT_INDEX_PATTERNS:
        for index_file in snapshot.rglob(pattern):
            try:
                weight_map = json.loads(index_file.read_text()).get("weight_map", {})
            except (OSError, ValueError):
                return False
            shards = set(weight_map.values())
            if shards and all((index_file.parent / shard).is_file() for shard in shards):
                return True
            return False
    for pattern in WEIGHT_PATTERNS:
        for weight in snapshot.rglob(pattern):
            if weight.is_file() and weight.stat().st_size > 0:
                return True
    return False


def is_complete_snapshot(snapshot: Path, required_files: Optional[Sequence[str]] = None) -> bool:
    """
    Checks that a snapshot directory is usable offline.

    If ``required_files`` is provided, every listed file must exist. Otherwise,
    it requires ``config.json`` and complete weights (including all shards of an index).

    :param snapshot: The Path object of the snapshot directory.
    :param required_files: Optional sequence of specific files that must exist.
    :return: True if the snapshot is complete and usable offline.
    """
    if not snapshot.is_dir() or not any(snapshot.iterdir()):
        return False
    if required_files is not None:
        return all((snapshot / name).is_file() for name in required_files)
    return (snapshot / "config.json").is_file() and _has_weights(snapshot)


def _ordered_snapshots(repo_dir: Path) -> List[Path]:
    """
    Finds all snapshots within a repository directory and orders them.

    Snapshots are primarily ordered by modification time (newest first).
    If a 'main' reference file exists, the snapshot pointed to by 'main' is
    moved to the front of the list.

    :param repo_dir: The path to the repository directory (containing 'snapshots').
    :return: A list of Path objects pointing to snapshots, ordered by preference.
    """
    snapshots_dir = repo_dir / "snapshots"
    if not snapshots_dir.is_dir():
        return []
    snapshots = sorted(
        (p for p in snapshots_dir.iterdir() if p.is_dir()),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    ref_main = repo_dir / "refs" / "main"
    if ref_main.is_file():
        preferred = snapshots_dir / ref_main.read_text().strip()
        if preferred in snapshots:
            snapshots.remove(preferred)
            snapshots.insert(0, preferred)
    return snapshots


def find_local_snapshot(
    model_id: str,
    required_files: Optional[Sequence[str]] = None,
    default_org: Optional[str] = None,
    cache_dirs: Optional[Iterable[os.PathLike]] = None,
) -> Optional[Path]:
    """
    Searches all configured cache directories for a complete local snapshot of the model.

    It iterates through cache directories, then possible repository folder names,
    and finally checks ordered snapshots for completeness.

    :param model_id: The ID of the model to find.
    :param required_files: Optional list of files that must be present for the snapshot to be considered complete.
    :param default_org: Optional default organization name.
    :param cache_dirs: Optional list of specific cache directories to check.
    :return: The absolute Path to the complete snapshot, or None if not found.
    """
    for cache_dir in hub_cache_dirs(cache_dirs):
        for folder in repo_folder_names(model_id, default_org):
            for snapshot in _ordered_snapshots(cache_dir / folder):
                if is_complete_snapshot(snapshot, required_files):
                    return snapshot.resolve()
    return None


def resolve_model(
    model_id_or_path: str,
    required_files: Optional[Sequence[str]] = None,
    default_org: Optional[str] = None,
    cache_dirs: Optional[Iterable[os.PathLike]] = None,
) -> ResolvedModel:
    """
    Resolves a model ID or path to a concrete loading location, prioritizing local sources.

    If the path exists directly, it is treated as local. Otherwise, it searches the
    local HF cache. If offline mode is forced and no local copy is found, it raises
    ModelNotCachedError.

    :param model_id_or_path: The model identifier string or a local file path.
    :param required_files: Optional sequence of files required for offline completeness.
    :param default_org: Optional default organization name.
    :param cache_dirs: Optional list of specific cache directories to check.
    :raises ModelNotCachedError: If offline mode is active and no local copy is found.
    :return: A ResolvedModel object detailing where and how to load the model.
    """
    model_id = str(model_id_or_path)
    direct = Path(model_id).expanduser()
    if direct.exists():
        return ResolvedModel(model_id, str(direct.resolve()), True, SOURCE_PATH)

    snapshot = find_local_snapshot(model_id, required_files, default_org, cache_dirs)
    if snapshot is not None:
        return ResolvedModel(model_id, str(snapshot), True, SOURCE_CACHE)

    if offline_forced():
        searched = ", ".join(str(d) for d in hub_cache_dirs(cache_dirs))
        raise ModelNotCachedError(
            _t("error.model_not_found_offline", model_id=model_id, OFFLINE_ENV_VARS='/'.join(OFFLINE_ENV_VARS), searched=searched)
        )
    return ResolvedModel(model_id, model_id, False, SOURCE_REMOTE)


def load_pretrained(
    loader: Callable[..., Any],
    model_id_or_path: str,
    *args: Any,
    required_files: Optional[Sequence[str]] = None,
    default_org: Optional[str] = None,
    **kwargs: Any,
) -> Any:
    """
    Calls the provided loader function, ensuring local-first loading behavior.

    If ``local_files_only=True`` is explicitly requested, it forces a local search.
    If the initial load from a cached snapshot fails (OSError) and the network
    is permitted, it retries the load against the remote hub to repair a stale cache.

    :param loader: The function responsible for loading the model (e.g., from transformers).
    :param model_id_or_path: The model identifier or path.
    :param args: Positional arguments to pass to the loader.
    :param required_files: Optional files required for offline completeness.
    :param default_org: Optional default organization name.
    :param kwargs: Keyword arguments to pass to the loader.
    :return: The loaded model object returned by the loader.
    :raises OSError: If loading fails and retries are not possible or permitted.
    """
    if kwargs.pop("local_files_only", False):
        snapshot = find_local_snapshot(str(model_id_or_path), required_files, default_org)
        target = str(snapshot) if snapshot else str(model_id_or_path)
        return loader(target, *args, local_files_only=True, **kwargs)

    resolved = resolve_model(model_id_or_path, required_files, default_org)
    if resolved.is_local:
        func.debug(f"Loading '{resolved.model_id}' from local files: {resolved.name_or_path}")
    try:
        return loader(resolved.name_or_path, *args, local_files_only=resolved.local_files_only, **kwargs)
    except OSError:
        if resolved.source != SOURCE_CACHE or offline_forced():
            raise
        func.log(f"Cached snapshot of '{resolved.model_id}' could not be loaded; retrying from Hugging Face.")
        return loader(resolved.model_id, *args, local_files_only=False, **kwargs)