"""
The Studio's assets on the Brain Server: every image, sprite and uploaded reference, one folder each.

  user/studio/<id>/meta.json   {id, kind, created, title, prompt, model, seed, params, main,
                                preview, files, summary}
  user/studio/<id>/<files>     what the job wrote (sheet PNG, Aseprite JSON, GIF, raw frames...)

Only the Brain Server keeps assets: a relay forwards the Studio routes, so every client sees one
gallery. A request may name an asset as a reference image: ``asset:<id>`` (its main image) or
``asset:<id>/<file>``.
"""

import base64
import json
import os
import re
import secrets
import shutil
import threading
import time
from typing import Dict, List, Optional

from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    return LocaleService.get_instance().get(f"modules.server.services.studio_store.{key}", **kwargs)


ASSET_PREFIX = "asset:"
KINDS = ("image", "sprite", "upload")
_ID = re.compile(r"^[0-9]{8}-[0-9]{6}-[0-9a-f]{6}$")
MAX_UPLOAD_BYTES = 8 * 1024 * 1024


class StudioError(ValueError):
    """A bad asset id, file name or upload; the message is meant for the user."""


class AssetNotFound(LookupError):
    pass


def _image_type(data: bytes) -> Optional[str]:
    if data.startswith(b"\x89PNG"):
        return "png"
    if data.startswith(b"\xff\xd8"):
        return "jpg"
    if data[8:12] == b"WEBP":
        return "webp"
    return None


class StudioStore:
    """Asset folders under ``root``; safe for several threads."""

    def __init__(self, root: str):
        self.root = root
        self._lock = threading.Lock()

    # --- paths ---------------------------------------------------------------------------------

    def _folder(self, asset_id: str) -> str:
        if not _ID.match(str(asset_id or "")):
            raise StudioError(_t("error.invalid_asset_id", asset_id=asset_id))
        return os.path.join(self.root, asset_id)

    def file_path(self, asset_id: str, name: str) -> str:
        """The path of one of an asset's files; refuses names that leave its folder."""
        folder = self._folder(asset_id)
        path = os.path.realpath(os.path.join(folder, name))
        if not path.startswith(os.path.realpath(folder) + os.sep) or os.path.basename(path) == "meta.json":
            raise StudioError(_t("error.invalid_file_name", name=name))
        if not os.path.isfile(path):
            raise AssetNotFound(_t("error.file_not_found", asset_id=asset_id, name=name))
        return path

    # --- writing -------------------------------------------------------------------------------

    def _new_id(self) -> str:
        return f"{time.strftime('%Y%m%d-%H%M%S')}-{secrets.token_hex(3)}"

    def create(self, kind: str, files: Dict[str, bytes], main: str, preview: Optional[str] = None,
               **meta) -> dict:
        """Saves a new asset (``files``: name -> bytes) and returns its meta."""
        if kind not in KINDS:
            raise StudioError(_t("error.unknown_kind", kind=kind))
        if main not in files:
            raise StudioError(_t("error.invalid_file_name", name=main))
        with self._lock:
            asset_id = self._new_id()
            while os.path.exists(os.path.join(self.root, asset_id)):
                asset_id = self._new_id()
            folder = os.path.join(self.root, asset_id)
            os.makedirs(folder)
        for name, data in files.items():
            path = os.path.realpath(os.path.join(folder, name))
            if not path.startswith(os.path.realpath(folder) + os.sep) or os.path.basename(name) == "meta.json":
                shutil.rmtree(folder, ignore_errors=True)
                raise StudioError(_t("error.invalid_file_name", name=name))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as f:
                f.write(data)
        record = {"id": asset_id, "kind": kind, "created": int(time.time()), "main": main,
                  "preview": preview or main, "files": sorted(files), **meta}
        self._write_meta(folder, record)
        return record

    def upload(self, data_b64: str, name: str = "") -> dict:
        """Saves an uploaded image (base64 or data URL) as an ``upload`` asset, e.g. a reference."""
        data = str(data_b64 or "")
        if data.startswith("data:"):
            data = data.split(",", 1)[-1]
        try:
            raw = base64.b64decode(data, validate=True)
        except ValueError:
            raise StudioError(_t("error.invalid_upload"))
        if len(raw) > MAX_UPLOAD_BYTES:
            raise StudioError(_t("error.upload_too_large", mb=MAX_UPLOAD_BYTES // (1024 * 1024)))
        kind = _image_type(raw)
        if kind is None:
            raise StudioError(_t("error.invalid_upload"))
        stem = re.sub(r"[^A-Za-z0-9._-]+", "-", os.path.splitext(os.path.basename(name or ""))[0]).strip("-.")
        file_name = f"{stem or 'upload'}.{kind}"
        return self.create("upload", {file_name: raw}, main=file_name, title=name or file_name)

    def _write_meta(self, folder: str, record: dict) -> None:
        tmp = os.path.join(folder, "meta.json.tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(record, f, indent=2)
        os.replace(tmp, os.path.join(folder, "meta.json"))

    def delete(self, asset_id: str) -> None:
        folder = self._folder(asset_id)
        if not os.path.isdir(folder):
            raise AssetNotFound(_t("error.asset_not_found", asset_id=asset_id))
        shutil.rmtree(folder)

    # --- reading -------------------------------------------------------------------------------

    def get(self, asset_id: str) -> dict:
        folder = self._folder(asset_id)
        try:
            with open(os.path.join(folder, "meta.json"), encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            raise AssetNotFound(_t("error.asset_not_found", asset_id=asset_id))

    def list(self, kind: Optional[str] = None, limit: int = 0) -> List[dict]:
        """The assets, newest first (ids start with their time)."""
        if not os.path.isdir(self.root):
            return []
        out = []
        for name in sorted(os.listdir(self.root), reverse=True):
            if not _ID.match(name):
                continue
            try:
                record = self.get(name)
            except AssetNotFound:
                continue
            if kind and record.get("kind") != kind:
                continue
            out.append(record)
            if limit and len(out) >= limit:
                break
        return out

    def read_b64(self, ref: str) -> str:
        """``asset:<id>`` (the main image) or ``asset:<id>/<file>`` as base64."""
        spec = ref[len(ASSET_PREFIX):] if ref.startswith(ASSET_PREFIX) else ref
        asset_id, _, name = spec.partition("/")
        record = self.get(asset_id)
        path = self.file_path(asset_id, name or record["main"])
        with open(path, "rb") as f:
            return base64.b64encode(f.read()).decode("ascii")

    def resolve_refs(self, refs: Optional[list]) -> Optional[list]:
        """Reference images with every ``asset:`` reference read from the store; others as they are."""
        if not refs:
            return refs
        return [self.read_b64(r) if isinstance(r, str) and r.startswith(ASSET_PREFIX) else r for r in refs]
