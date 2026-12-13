"""Knowledge sync between two machines (``ai knowledge sync HOST``).

Each kind folder (docs, knowledge, symbols) keeps a ``.state.json`` with, per source file, the
sha of the source it was generated from. Sync exchanges those states and, file by file, copies
the version that fits the receiving machine's source best:

- the receiver has nothing for that file: take it;
- the incoming one was made from the receiver's current source and its own wasn't: take it;
- neither (or both) match the current source: the newer one wins.

A file whose source no longer exists on the receiver is skipped, unless the receiver has no
source tree for the project at all (a server that only serves the knowledge): then it keeps
everything, newer wins. Build state entries travel with the files, so a later
``ai knowledge build`` (mode changed) regenerates only what is still outdated.

Knowledge of deleted or moved sources is removed: the client prunes its own output first (see
KnowledgeBuilder.prune), then removes on the server every generated file whose source is gone
here and, when the server has a source tree, there too.
"""

import os
import re
import subprocess
from typing import Any, Dict, Iterable, List, Optional

from ai.modules.knowledge.builder import (KINDS, STATE_FILE, TASKS, BuildConfig, KnowledgeBuilder,
                                          KnowledgeService, _sha)
from ai.modules.knowledge.registry import project_key
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    """
    Translates a given localization key using the LocaleService.

    :param key: The localization key string.
    :param kwargs: Keyword arguments to format the translation string.
    :return: The translated string.
    """
    return LocaleService.get_instance().get(f"modules.knowledge.sync.{key}", **kwargs)


MAX_FILE_BYTES = 2 * 1024 * 1024
BATCH = 100


class SyncError(Exception):
    """
    Represents an error during a sync request that cannot be served.

    :ivar detail: A descriptive message of the error.
    :ivar status: The HTTP status code associated with the error.
    """

    def __init__(self, detail: str, status: int = 400):
        super().__init__(detail)
        self.detail, self.status = detail, status


# --------------------------------------------------------------------------- identity

def normalize_remote(url: Optional[str]) -> Optional[str]:
    """
    Reduces a git remote URL to a canonical form: ``host/owner/repo``.

    This function ensures that different URL formats for the same repository
    (e.g., SSH vs HTTPS) resolve to the same normalized string.

    :param url: The remote URL string, or None.
    :return: The normalized URL string, or None if the input was empty.
    """
    url = (url or "").strip()
    if not url:
        return None
    url = re.sub(r"^[a-z+]+://", "", url, flags=re.I)
    url = url.split("@", 1)[-1]
    first, _, remaining = url.partition("/")
    if ":" in first:                     # git@host:owner/repo, or host:port/owner/repo
        host, _, after = first.partition(":")
        parts = [host] + ([] if after.isdigit() else [after]) + ([remaining] if remaining else [])
        url = "/".join(p for p in parts if p)
    url = re.sub(r"\.git/?$", "", url.rstrip("/"))
    host, _, path = url.partition("/")
    return f"{host.split(':')[0].lower()}/{path}" if path else host.lower()


def git_remote(project: str) -> Optional[str]:
    """
    Retrieves the normalized 'origin' remote URL for a given project directory.

    :param project: The path to the project directory.
    :return: The normalized remote URL string, or None if the project is not a git repository or has no origin.
    """
    try:
        out = subprocess.run(["git", "-C", project, "remote", "get-url", "origin"],
                             capture_output=True, text=True, timeout=10)
    except Exception:
        return None
    return normalize_remote(out.stdout) if out.returncode == 0 else None


def project_identity(project: str) -> Dict[str, Any]:
    """
    Generates a dictionary containing the unique identity information for a project.

    This includes the project key, its base name, and its normalized git remote URL if applicable.

    :param project: The path to the project directory.
    :return: A dictionary containing project identity details.
    """
    key = project_key(project)
    return {"project": key, "name": os.path.basename(key.rstrip(os.sep)) or key,
            "git_remote": git_remote(key) if os.path.isdir(key) else None}


def match_project(local: Dict[str, Any], remote_projects: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """
    Finds the corresponding remote project matching the local project identity.

    Matching prioritizes: 1) identical git remote, 2) identical project key, 3) identical name.

    :param local: The identity dictionary of the local project.
    :param remote_projects: A list of identity dictionaries from remote projects.
    :return: The matching remote project dictionary, or None if no match is found.
    :raises SyncError: If multiple remote projects share the same git remote or name, preventing a unique match.
    """
    if local.get("git_remote"):
        same = [p for p in remote_projects if p.get("git_remote") == local["git_remote"]]
        if len(same) == 1:
            return same[0]
        if len(same) > 1:
            exact = [p for p in same if p.get("project") == local["project"]]
            if exact:
                return exact[0]
            raise SyncError(_t("error.several_projects_same_git_remote", p=", ".join(p["project"] for p in same)))
    exact = [p for p in remote_projects if p.get("project") == local["project"]]
    if exact:
        return exact[0]
    named = [p for p in remote_projects if p.get("name") == local["name"]]
    if len(named) > 1:
        raise SyncError(_t("error.several_projects_same_name", local=local["name"], p=", ".join(p["project"] for p in named)))
    return named[0] if named else None


def list_projects(service: KnowledgeService) -> List[Dict[str, Any]]:
    """
    Retrieves a list of all projects that have built knowledge on the current machine.

    :param service: The KnowledgeService instance.
    :return: A list of dictionaries, each representing a project's identity.
    """
    out = []
    for key, entry in sorted(service.registry.projects().items()):
        if (entry or {}).get("build"):
            out.append(project_identity(key))
    return out


# --------------------------------------------------------------------------- state

def sync_state(cfg: BuildConfig) -> Dict[str, Any]:
    """
    Generates the current state snapshot for the local machine for a project.

    This includes project identity, source file SHAs, and the state of all generated files
    for each knowledge kind, mapping generated files back to their source files.

    :param cfg: The current Build Configuration for the project.
    :return: A dictionary containing the complete local sync state.
    """
    builder = KnowledgeBuilder(cfg)
    has_sources = os.path.isdir(cfg.source_root)
    sources: Dict[str, str] = {}
    if has_sources:
        for rel in builder.scan():
            try:
                sources[rel] = _sha(os.path.join(cfg.source_root, rel))
            except OSError:
                continue
    kinds = {kind: {rel: {k: v for k, v in item.items() if k != "path"}
                    for rel, item in generated(cfg, builder, kind, sources).items()} for kind in KINDS}
    return {**project_identity(cfg),
            "source_root": os.path.relpath(cfg.source_root, cfg.project).replace(os.sep, "/"),
            "extensions": cfg.extensions, "has_sources": has_sources, "sources": sources, "kinds": kinds}


def generated(cfg: BuildConfig, builder: KnowledgeBuilder, kind: str, source_rels: Iterable[str]) -> Dict[str, Any]:
    """
    Determines the set of generated files for a specific knowledge kind and their metadata.

    It checks both the recorded state and scans the actual kind directory to find files
    that might not be in the state (e.g., from older builds).

    :param cfg: The current Build Configuration.
    :param builder: The KnowledgeBuilder instance.
    :param kind: The knowledge kind (e.g., 'docs', 'knowledge').
    :param source_rels: An iterable of relative paths to source files.
    :return: A dictionary mapping relative file paths (rel) to their metadata (sha, at, target).
    """
    kind_dir = cfg.kind_dir(kind)
    out: Dict[str, Any] = {}
    claimed = set()
    for rel, entry in (builder._state(kind).get("files") or {}).items():
        if entry.get("status") == "error":
            continue
        target = _target_from_state(cfg, kind, rel, entry)
        if target is not None:
            out[rel] = {"sha": entry.get("sha"), "at": float(entry.get("at") or 0), "target": target}
            claimed.add(target)
    suffix = TASKS[kind][1]
    by_target = {}
    for rel in source_rels:
        for target in (os.path.splitext(rel)[0] + suffix, rel + suffix):
            by_target.setdefault(target, rel)
    if os.path.isdir(kind_dir):
        for dirpath, _, names in os.walk(kind_dir):
            for name in names:
                if name == STATE_FILE or name.endswith(".tmp"):
                    continue
                target = os.path.relpath(os.path.join(dirpath, name), kind_dir).replace(os.sep, "/")
                rel = by_target.get(target)
                if target in claimed or rel is None or rel in out:
                    continue
                out[rel] = {"sha": None, "at": os.path.getmtime(os.path.join(dirpath, name)), "target": target}
    for item in out.values():
        item["path"] = os.path.join(kind_dir, item["target"])
        item["hash"] = _sha(item["path"])
    return out


def _target_from_state(cfg: BuildConfig, kind: str, rel: str, entry: Dict[str, Any]) -> Optional[str]:
    """
    Determines the expected target path for a generated file based on its state entry.

    :param cfg: The current Build Configuration.
    :param kind: The knowledge kind.
    :param rel: The relative path of the source file.
    :param entry: The state entry dictionary for the source file.
    :return: The relative target path string, or None if it cannot be determined.
    """
    candidates = [entry.get("target")] if entry.get("target") else []
    base = os.path.splitext(rel)[0]
    suffix = TASKS[kind][1]
    candidates += [base + suffix, rel + suffix]
    for target in candidates:
        if target and os.path.isfile(os.path.join(cfg.kind_dir(kind), target)):
            return target.replace(os.sep, "/")
    return None


def should_take(incoming: Dict[str, Any], mine: Optional[Dict[str, Any]], source_sha: Optional[str],
                has_sources: bool) -> bool:
    """
    Decides whether the receiver should adopt the incoming version of a generated file.

    This logic implements the core synchronization rules:
    1. If the receiver has no source tree and the incoming file is new, take it.
    2. If the incoming file matches the receiver's source SHA, take it if the receiver's version doesn't match.
    3. If neither matches the source, the newer file wins (based on modification time 'at').

    :param incoming: The metadata of the file from the sender.
    :param mine: The metadata of the file currently on the receiver.
    :param source_sha: The SHA of the source file on the receiver's machine.
    :param has_sources: Boolean indicating if the receiver has a source tree.
    :return: True if the incoming file should replace the receiver's version.
    """
    if has_sources and source_sha is None:
        return False                     # the source is gone here: its knowledge is no use
    if mine is None:
        return True
    if incoming.get("hash") and incoming.get("hash") == mine.get("hash"):
        return False                     # same content
    if incoming.get("sha") and incoming.get("sha") == mine.get("sha"):
        return False
    if has_sources and source_sha:
        if incoming.get("sha") == source_sha:
            return True
        if mine.get("sha") == source_sha:
            return False
    return incoming["at"] > mine["at"]


def plan(sender: Dict[str, Any], receiver: Dict[str, Any]) -> Dict[str, List[str]]:
    """
    Plans which generated files the receiver should pull from the sender for each knowledge kind.

    :param sender: The state dictionary of the sending machine.
    :param receiver: The state dictionary of the receiving machine.
    :return: A dictionary where keys are knowledge kinds and values are sorted lists of relative file paths to pull.
    """
    out = {}
    for kind in KINDS:
        mine = receiver["kinds"].get(kind, {})
        out[kind] = sorted(rel for rel, entry in sender["kinds"].get(kind, {}).items()
                           if should_take(entry, mine.get(rel), receiver["sources"].get(rel), receiver["has_sources"]))
    return out


# --------------------------------------------------------------------------- files

def _safe_target(target: str) -> str:
    """
    Validates and sanitizes a target path string to prevent path traversal attacks.

    :param target: The raw target path string.
    :return: The sanitized target path string.
    :raises SyncError: If the target path is invalid or attempts to traverse directories.
    """
    target = str(target or "").replace("\\", "/")
    parts = target.split("/")
    if not target or target.startswith("/") or re.match(r"^[A-Za-z]:", target) or ".." in parts \
            or any(p in ("", ".") for p in parts) or parts[-1] == STATE_FILE:
        raise SyncError(_t("error.invalid_target_path", target=target))
    return target


def read_files(cfg: BuildConfig, kind: str, rels: Iterable[str]) -> List[Dict[str, Any]]:
    """
    Reads the content and state metadata for a list of specified generated files.

    :param cfg: The current Build Configuration.
    :param kind: The knowledge kind.
    :param rels: An iterable of relative paths of the files to read.
    :return: A list of dictionaries, each containing the file's relative path, target, SHA, modification time, and content.
    :raises SyncError: If the kind is unknown or if file reading fails due to path issues.
    """
    if kind not in KINDS:
        raise SyncError(_t("error.unknown_kind", kind=kind))
    builder = KnowledgeBuilder(cfg)
    source_rels = builder.scan() if os.path.isdir(cfg.source_root) else []
    files = generated(cfg, builder, kind, source_rels)
    out = []
    for rel in rels:
        item = files.get(rel)
        if item is None:
            continue
        with open(item["path"], "r", encoding="utf-8") as f:
            content = f.read()
        out.append({"rel": rel, "target": item["target"], "sha": item["sha"], "at": item["at"], "content": content})
    return out


def write_files(cfg: BuildConfig, kind: str, files: Iterable[Dict[str, Any]]) -> int:
    """
    Writes a batch of received generated files into the appropriate kind folder and updates the state.

    :param cfg: The current Build Configuration.
    :param kind: The knowledge kind.
    :param files: An iterable of file dictionaries containing content and metadata.
    :return: The count of files successfully written.
    :raises SyncError: If the kind is unknown, file size exceeds limits, or paths are invalid.
    """
    if kind not in KINDS:
        raise SyncError(_t("error.unknown_kind", kind=kind))
    builder = KnowledgeBuilder(cfg)
    state = builder._state(kind)
    kind_dir = os.path.realpath(cfg.kind_dir(kind))
    written = 0
    for item in files:
        rel, sha, content = str(item.get("rel") or ""), item.get("sha"), item.get("content")
        if not rel or not isinstance(content, str):
            raise SyncError(_t("error.missing_file_data"))
        if len(content.encode("utf-8")) > MAX_FILE_BYTES:
            raise SyncError(_t("error.file_too_large", rel=rel, MAX_FILE_BYTES=MAX_FILE_BYTES))
        target = _safe_target(item.get("target"))
        path = os.path.realpath(os.path.join(kind_dir, target))
        if not path.startswith(kind_dir + os.sep):
            raise SyncError(_t("error.invalid_target_path", target=target))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(content)
        os.replace(tmp, path)
        entry = {"at": float(item.get("at") or 0), "status": "ok", "target": target}
        if sha:
            entry["sha"] = sha      # without one (an old build's file) a build treats it as up to date, as there
        state["files"][rel] = entry
        written += 1
    if written:
        builder._save_state(kind)
    return written


def delete_files(cfg: BuildConfig, kind: str, rels: Iterable[str]) -> int:
    """
    Removes specified generated files and their corresponding state entries.

    This is used when source files are deleted on the local machine.

    :param cfg: The current Build Configuration.
    :param kind: The knowledge kind.
    :param rels: An iterable of relative paths of the files to delete.
    :return: The count of files successfully removed.
    :raises SyncError: If the kind is unknown or if path operations fail.
    """
    if kind not in KINDS:
        raise SyncError(_t("error.unknown_kind", kind=kind))
    builder = KnowledgeBuilder(cfg)
    state = builder._state(kind)
    kind_dir = os.path.realpath(cfg.kind_dir(kind))
    removed = 0
    for rel in rels:
        rel = str(rel or "")
        entry = state["files"].get(rel) or {}
        target = _target_from_state(cfg, kind, rel, entry) if rel else None
        if target is not None:
            path = os.path.realpath(os.path.join(kind_dir, _safe_target(target)))
            if not path.startswith(kind_dir + os.sep):
                raise SyncError(_t("error.invalid_target_path", target=target))
            os.remove(path)
            removed += 1
        state["files"].pop(rel, None)
    if os.path.isdir(kind_dir):
        builder._save_state(kind)
        for dirpath, _, _ in os.walk(kind_dir, topdown=False):
            if dirpath != kind_dir and not os.listdir(dirpath):
                os.rmdir(dirpath)
    return removed


def stale(receiver: Dict[str, Any], cfg: BuildConfig) -> Dict[str, List[str]]:
    """
    Identifies generated files on the receiver that are no longer supported by the local source tree.

    This determines which files the receiver must delete on the remote server.

    :param receiver: The state dictionary of the remote machine.
    :param cfg: The local Build Configuration.
    :return: A dictionary mapping knowledge kinds to lists of relative paths that are stale.
    """
    if not os.path.isdir(cfg.source_root):
        return {k: [] for k in KINDS}
    theirs = receiver.get("sources") or {}

    def gone(rel: str) -> bool:
        if os.path.isfile(os.path.join(cfg.source_root, rel)):
            return False
        return not receiver.get("has_sources") or rel not in theirs

    return {kind: sorted(rel for rel in (receiver.get("kinds") or {}).get(kind, {}) if gone(rel)) for kind in KINDS}


def finish(service: KnowledgeService, cfg: BuildConfig) -> Dict[str, Any]:
    """
    Finalizes the sync operation by updating the service registry and exporting the results.

    This registers the current build configuration and outputs with the service.

    :param service: The KnowledgeService instance.
    :param cfg: The final Build Configuration.
    :return: A dictionary containing the export results from the service.
    """
    service.registry.set_build_config(
        cfg.project, source_root=os.path.relpath(cfg.source_root, cfg.project).replace(os.sep, "/"),
        extensions=cfg.extensions, output=cfg.output_dir)
    service.register_outputs(cfg)
    return service._export(cfg)


def build_config_for(service: KnowledgeService, project: str, source_root: Optional[str] = None,
                     extensions: Optional[List[str]] = None) -> BuildConfig:
    """
    Constructs or updates the project's build configuration based on remote state.

    If remote configuration values (like source_root) are missing, they are not adopted
    unless explicitly provided, ensuring local configuration takes precedence where necessary.

    :param service: The KnowledgeService instance.
    :param project: The project key.
    :param source_root: Optional remote source root to adopt.
    :param extensions: Optional remote extensions to adopt.
    :return: A fully constructed BuildConfig object.
    :raises SyncError: If provided source_root is invalid (e.g., absolute or contains '..').
    """
    saved = service.registry.build_config(project)
    overrides: Dict[str, Any] = {}
    if not saved.get("source_root") and source_root:
        root = str(source_root).replace("\\", "/")
        if root.startswith("/") or ".." in root.split("/"):
            raise SyncError(_t("error.invalid_source_root", source_root=source_root))
        overrides["source_root"] = root
    if "extensions" not in saved and extensions:
        overrides["extensions"] = extensions
    return service.build_config(project, **overrides)


# --------------------------------------------------------------------------- client

def _count(planned: Dict[str, List[str]]) -> int:
    """
    Calculates the total number of items across all lists in the planned dictionary.

    :param planned: A dictionary mapping kinds to lists of items.
    :return: The total count of items.
    """
    return sum(len(v) for v in planned.values())


def sync_with(remote: Any, service: KnowledgeService, project: str, pull: bool = True, push: bool = True,
              remote_project: Optional[str] = None, dry_run: bool = False,
              on_progress: Any = None) -> Dict[str, Any]:
    """
    Synchronizes the local project's knowledge state with a remote server.

    This function orchestrates the entire sync process: fetching remote state,
    determining differences (pull/push), transferring files, and cleaning up stale entries.

    :param remote: An object capable of making remote API calls (e.g., a RemoteServer client).
    :param service: The KnowledgeService instance managing local state.
    :param project: The local project identifier.
    :param pull: If True, pull updates from the remote.
    :param push: If True, push local updates to the remote.
    :param remote_project: Optional specific remote project identifier to sync with.
    :param dry_run: If True, performs planning without making any changes.
    :param on_progress: A callable function to report progress during the sync.
    :return: A dictionary summarizing the sync operation (e.g., counts of pulled/pushed items).
    :raises SyncError: If project matching fails or if required remote calls fail unexpectedly.
    """
    say = on_progress or (lambda message: None)
    local_id = project_identity(project)
    if remote_project:
        target = project_key(remote_project)
    else:
        projects = remote.call("GET", "/api/v1/knowledge/sync/projects").get("projects", [])
        found = match_project(local_id, projects)
        if found is None and not push:
            names = ", ".join(p["project"] for p in projects) or "none"
            raise SyncError(_t("error.no_knowledge_for_project", local_id=local_id['name'], names=names))
        target = found["project"] if found else local_id["project"]
    say(_t("status.remote_project", target=target))

    saved = service.registry.build_config(project)
    params = {"project": target}
    if saved.get("source_root"):
        params["source_root"] = saved["source_root"]
    if saved.get("extensions"):
        params["extensions"] = saved["extensions"]
    theirs = remote.call("GET", "/api/v1/knowledge/sync/state", params=params)
    cfg = build_config_for(service, project, theirs.get("source_root"), theirs.get("extensions"))
    builder = KnowledgeBuilder(cfg)
    if dry_run:
        pruned = [{"kind": k, "file": f} for k, f in builder.orphans()]
    else:
        pruned = builder.prune()["removed"]
    mine = sync_state(cfg)

    to_pull = plan(theirs, mine) if pull else {k: [] for k in KINDS}
    to_push = plan(mine, theirs) if push else {k: [] for k in KINDS}
    to_delete = stale(theirs, cfg) if push else {k: [] for k in KINDS}
    report = {"remote_project": target, "pull": {k: len(v) for k, v in to_pull.items()},
              "push": {k: len(v) for k, v in to_push.items()},
              "removed_here": len(pruned), "removed_there": {k: len(v) for k, v in to_delete.items()},
              "dry_run": dry_run}
    if dry_run:
        return report
    if pruned and not _count(to_pull):
        report["export"] = finish(service, cfg)

    if _count(to_pull):
        for kind, rels in to_pull.items():
            for start in range(0, len(rels), BATCH):
                batch = rels[start:start + BATCH]
                files = remote.call("POST", "/api/v1/knowledge/sync/read",
                                    json={"project": target, "kind": kind, "rels": batch}).get("files", [])
                write_files(cfg, kind, files)
                say(_t("status.pulled_progress", kind=kind, start=min(start + BATCH, len(rels)), rels=len(rels)))
        report["export"] = finish(service, cfg)

    source_root = os.path.relpath(cfg.source_root, cfg.project).replace(os.sep, "/")
    if _count(to_delete):
        try:
            for kind, rels in to_delete.items():
                for start in range(0, len(rels), BATCH):
                    remote.call("POST", "/api/v1/knowledge/sync/delete",
                                json={"project": target, "kind": kind, "rels": rels[start:start + BATCH]})
                if rels:
                    say(_t("status.removed_there_progress", kind=kind, rels=len(rels)))
        except Exception as e:
            # A server from before /sync/delete: the rest of the sync still goes on.
            report["removed_there_error"] = str(getattr(e, "detail", e))
            say(_t("warn.could_not_remove_stale_knowledge", report=report['removed_there_error']))
    if _count(to_push):
        for kind, rels in to_push.items():
            for start in range(0, len(rels), BATCH):
                files = read_files(cfg, kind, rels[start:start + BATCH])
                remote.call("POST", "/api/v1/knowledge/sync/write",
                            json={"project": target, "kind": kind, "files": files,
                                  "source_root": source_root, "extensions": cfg.extensions})
                say(_t("status.pushed_progress", kind=kind, start=min(start + BATCH, len(rels)), rels=len(rels)))
    if _count(to_push) or _count(to_delete):
        remote.call("POST", "/api/v1/knowledge/sync/finish",
                    json={"project": target, "source_root": source_root, "extensions": cfg.extensions})
    return report