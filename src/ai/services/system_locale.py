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
    Normalizes a raw locale string into the 'll-RR' or 'll' tag format.

    This function strips non-tag components (like '@euro') and standardizes separators
    from underscores to hyphens, ensuring the language part matches a 2-3 letter
    code and the region part matches a 2-letter code or 3-digit number.

    Args:
        raw: The raw locale string (e.g., 'pt_PT.UTF-8', 'en_US@euro').

    Returns:
        The normalized locale tag string (e.g., 'pt-PT', 'en-US'), or None if
        the input is empty, 'C', 'POSIX', or does not conform to expected tag patterns.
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
    """
    Attempts to determine the locale tag by checking POSIX environment variables
    in the specified order: LANGUAGE, LC_ALL, LC_MESSAGES, LANG.

    Args:
        environ: A mapping representing the environment variables.

    Returns:
        The normalized locale tag found in the environment, or None.
    """
    posix = next((environ[v] for v in POSIX_VARS if environ.get(v)), "")
    if posix.split(".")[0].strip().lower() in NO_LANGUAGE:
        return None  # gettext ignores LANGUAGE when the locale is C/POSIX
    for entry in (environ.get("LANGUAGE") or "").split(":"):
        tag = normalize_tag(entry)
        if tag:
            return tag
    return normalize_tag(posix)


def _from_windows() -> Optional[str]:
    """
    Attempts to determine the locale tag using Windows-specific APIs (ctypes)
    to retrieve the default UI and regional locale names.

    Returns:
        The normalized locale tag found via Windows APIs, or None if unsuccessful.
    """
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
    """
    Attempts to determine the locale tag by querying the current locale settings
    using locale.getlocale().

    Returns:
        The normalized locale tag from the Python locale, or None if an error occurs.
    """
    try:
        return normalize_tag(locale.getlocale()[0])
    except (ValueError, TypeError):
        return None


def detect_system_locale(
    environ: Optional[Mapping[str, str]] = None,
    platform: Optional[str] = None,
    windows_reader: Callable[[], Optional[str]] = _from_windows,
) -> Optional[str]:
    """
    Detects the machine's language and returns it as a standardized 'll-RR' (or 'll') tag.

    It checks environment variables first, then platform-specific methods (Windows API
    if applicable), and finally falls back to the Python locale settings.

    Args:
        environ: An optional mapping of environment variables to use for detection.
        platform: An optional string representing the operating system platform (e.g., 'linux', 'win32').
        windows_reader: A callable function to use for Windows-specific locale reading.

    Returns:
        The detected locale tag string, or None if the locale cannot be determined.
    """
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