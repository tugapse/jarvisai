"""
Detects the language of the user's machine, on Linux and Windows (macOS through its POSIX
environment), and normalizes locale names to the ``ll-RR`` tags used by the locale folders.

- POSIX: the gettext variables, in gettext's order: ``LANGUAGE`` (first entry), ``LC_ALL``,
  ``LC_MESSAGES``, ``LANG``. ``C`` and ``POSIX`` mean "no language". These are also checked
  first on Windows, where a shell like Git Bash or MSYS sets them on purpose.
- Windows: the user's display language (``GetUserDefaultUILanguage``), then the user's
  regional format (``GetUserDefaultLocaleName``).
- Last resort: ``locale.getlocale()``.
"""

import locale
import os
import re
import sys
from typing import Callable, Mapping, Optional

POSIX_VARS = ("LC_ALL", "LC_MESSAGES", "LANG")
NO_LANGUAGE = {"c", "posix"}
LOCALE_NAME_MAX_LENGTH = 85

_LANG_RE = re.compile(r"^[a-z]{2,3}$")
_REGION_RE = re.compile(r"^(?:[a-z]{2}|\d{3})$")


def normalize_tag(raw: Optional[str]) -> Optional[str]:
    """
    'pt_PT.UTF-8', 'pt-pt', 'en_US@euro', 'zh-Hans-CN' -> 'pt-PT', 'pt-PT', 'en-US', 'zh-CN';
    'pt' -> 'pt'. None for empty, 'C', 'POSIX' or names that are not tags ('Portuguese_Portugal').
    """
    if not raw:
        return None
    name = re.split(r"[.@]", str(raw).strip(), maxsplit=1)[0].strip()
    if not name or name.lower() in NO_LANGUAGE:
        return None
    parts = name.replace("_", "-").lower().split("-")
    if not _LANG_RE.match(parts[0]):
        return None
    region = next((p for p in parts[1:] if _REGION_RE.match(p)), None)
    return f"{parts[0]}-{region.upper()}" if region else parts[0]


def _from_environment(environ: Mapping[str, str]) -> Optional[str]:
    posix = next((environ[v] for v in POSIX_VARS if environ.get(v)), "")
    if posix.split(".")[0].strip().lower() in NO_LANGUAGE:
        return None  # gettext ignores LANGUAGE when the locale is C/POSIX
    for entry in (environ.get("LANGUAGE") or "").split(":"):
        tag = normalize_tag(entry)
        if tag:
            return tag
    return normalize_tag(posix)


def _from_windows() -> Optional[str]:
    try:
        import ctypes
        kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
    except (ImportError, AttributeError, OSError):
        return None
    try:
        tag = normalize_tag(locale.windows_locale.get(kernel32.GetUserDefaultUILanguage()))
        if tag:
            return tag
        buffer = ctypes.create_unicode_buffer(LOCALE_NAME_MAX_LENGTH)
        if kernel32.GetUserDefaultLocaleName(buffer, LOCALE_NAME_MAX_LENGTH):
            return normalize_tag(buffer.value)
    except (OSError, ValueError, AttributeError):
        pass
    return None


def _from_python_locale() -> Optional[str]:
    try:
        return normalize_tag(locale.getlocale()[0])
    except (ValueError, TypeError):
        return None


def detect_system_locale(
    environ: Optional[Mapping[str, str]] = None,
    platform: Optional[str] = None,
    windows_reader: Callable[[], Optional[str]] = _from_windows,
) -> Optional[str]:
    """The machine's language as 'll-RR' (or 'll'), or None when it can't be told."""
    environ = os.environ if environ is None else environ
    platform = sys.platform if platform is None else platform
    tag = _from_environment(environ)
    if tag:
        return tag
    if platform.startswith("win"):
        tag = windows_reader()
        if tag:
            return tag
    return _from_python_locale()
