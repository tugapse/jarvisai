import json
import os
import threading
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path
from typing import ClassVar, Protocol

import ai.functions as func
from ai.services.lang_format import parse_lang
from ai.services.system_locale import detect_system_locale, normalize_tag

DEFAULT_LOCALES_DIR = Path(__file__).resolve().parents[3] / "assets" / "locales"
DEFAULT_LOCALE = "en-EN"
LOCALE_ENV = "JARVIS_LOCALE"        # overrides everything: JARVIS_LOCALE=pt-PT ai ...
LOCALE_SETTING = "LOCALE"           # config.json setting (ProgramSetting.LOCALE)

# The language of the request being served (the server sets it from Accept-Language): get()
# answers in it instead of the process's own language. Unset outside a request.
_request_locale: ContextVar["str | None"] = ContextVar("jarvis_request_locale", default=None)


def request_locale() -> "str | None":
    """The language of the request being served, or None."""
    return _request_locale.get()


@contextmanager
def use_locale(locale: "str | None"):
    """
    Lookups inside the block answer in ``locale`` (None: the process's own language).

    Args:
        locale: The locale string to use within the context, or None to use the system default.
    """
    token = _request_locale.set(locale)
    try:
        yield
    finally:
        _request_locale.reset(token)


def language_headers() -> dict[str, str]:
    """
    The Accept-Language header for a request to a Jarvis server, so its errors come in the user's
    language: the language of the request being served (a relay), else the process's own.

    Returns:
        A dictionary containing the 'Accept-Language' header key-value pair.
    """
    locale = _request_locale.get() or LocaleService.get_instance().current_locale
    return {"Accept-Language": locale}


@dataclass(frozen=True)
class LocaleInfo:
    """Represents a single available locale with its key and display label."""
    key: str
    label: str


@dataclass(frozen=True)
class LocalePayload:
    """
    A container holding all necessary locale information for an API response.

    Attributes:
        locale: The locale currently being used or requested.
        default_locale: The fallback locale used by the service.
        available_locales: A list of all supported locales.
        translations: A dictionary containing the translated strings for the requested scopes.
    """
    locale: str
    default_locale: str
    available_locales: list[LocaleInfo]
    translations: dict[str, str]


class LocaleServiceProtocol(Protocol):
    """Defines the interface for the LocaleService."""
    def load(self) -> None: ...
    def set_locale(self, locale: str) -> None: ...
    def get_available_locales(self) -> list[LocaleInfo]: ...
    def get(self, key: str, locale: str | None = None, /, **kwargs: object) -> str: ...
    def get_locale_data(
        self, locale: str, scopes: list[str] | None = None
    ) -> dict[str, str]: ...
    def get_api_payload(
        self, locale: str | None = None, scopes: list[str] | None = None
    ) -> LocalePayload: ...


class LocaleService(LocaleServiceProtocol):
    """
    Manages the loading, retrieval, and application of localized strings based on system,
    environment, or request context. Implements the Singleton pattern.
    """
    _instance: ClassVar["LocaleService | None"] = None
    _lock: ClassVar[threading.Lock] = threading.Lock()

    def __init__(
        self,
        locales_dir: str | Path = DEFAULT_LOCALES_DIR,
        default_locale: str = DEFAULT_LOCALE,
        extension: str = ".lang",
        label_key: str = "meta.label",
    ) -> None:
        """
        Initializes the LocaleService.

        Args:
            locales_dir: The root directory where locale folders are located.
            default_locale: The fallback locale code.
            extension: The file extension for language files.
            label_key: The key used in locale files to provide a human-readable label.
        """
        self.locales_dir = Path(locales_dir)
        self.default_locale = default_locale
        self.current_locale = default_locale
        self.extension = extension
        self.label_key = label_key
        self._translations: dict[str, dict[str, str]] = {}

    @classmethod
    def get_instance(
        cls,
        locales_dir: str | Path = DEFAULT_LOCALES_DIR,
        default_locale: str = DEFAULT_LOCALE,
    ) -> "LocaleService":
        """
        The shared service, created on first use with the user's language already active, so
        strings looked up at import time (``HELP = _t(...)``) are in the right language whatever
        the import order.

        Args:
            locales_dir: Directory for locale files.
            default_locale: The default locale.

        Returns:
            The singleton instance of LocaleService.
        """
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    instance = cls(locales_dir=locales_dir, default_locale=default_locale)
                    instance.load()
                    instance.apply_preferred_locale()
                    cls._instance = instance
        return cls._instance

    @classmethod
    def reset_instance(cls) -> None:
        """Resets the singleton instance, useful for testing."""
        with cls._lock:
            cls._instance = None

    def match_locale(self, tag: str | None) -> str | None:
        """
        The available locale for a tag: the exact one ('pt_PT.UTF-8' -> 'pt-PT'), else one of the
        same language ('en-US' -> 'en-EN', the default first). None when nothing fits.

        Args:
            tag: The locale tag to match (e.g., from environment variables).

        Returns:
            The best matching locale code, or None if no match is found.
        """
        wanted = normalize_tag(tag)
        if not wanted:
            return None
        by_tag = {normalize_tag(code): code for code in self._translations}
        if wanted in by_tag:
            return by_tag[wanted]
        language = wanted.split("-")[0]
        same_language = [code for norm, code in by_tag.items() if norm and norm.split("-")[0] == language]
        if self.default_locale in same_language:
            return self.default_locale
        return sorted(same_language)[0] if same_language else None

    def preferred_locale(self, environ: dict[str, str] | None = None) -> tuple[str, str]:
        """
        The locale to start with and where it came from, first match wins:
        JARVIS_LOCALE, the LOCALE setting in config.json, the machine's language, the default.

        Args:
            environ: Optional dictionary of environment variables to use for checking.

        Returns:
            A tuple containing the determined locale string and the source of that determination.
        """
        environ = dict(os.environ) if environ is None else environ
        candidates = (
            (LOCALE_ENV, environ.get(LOCALE_ENV)),
            (LOCALE_SETTING, _configured_locale(environ)),
            ("system", detect_system_locale(environ)),
        )
        for source, tag in candidates:
            if not tag:
                continue
            match = self.match_locale(tag)
            if match:
                return match, source
            if source != "system":
                func.log(f"[LocaleService] {source}='{tag}' has no locale files; trying the next choice",
                         level="WARN")
        return self.default_locale, "default"

    def apply_preferred_locale(self, environ: dict[str, str] | None = None) -> None:
        """
        Determines the preferred locale based on environment and sets the service's current locale.

        Args:
            environ: Optional dictionary of environment variables to use for checking.
        """
        locale, source = self.preferred_locale(environ)
        self.current_locale = locale
        func.debug(f"[LocaleService] Active locale '{locale}' (from {source})")

    def set_locale(self, locale: str) -> None:
        """
        Manually sets the current locale if the provided locale is recognized by the service.

        Args:
            locale: The locale string to set.
        """
        match = self.match_locale(locale)
        if match:
            self.current_locale = match
            func.debug(f"[LocaleService] Active locale set to '{match}'")
        else:
            func.log(
                f"[LocaleService] Locale '{locale}' not found. Available: {list(self._translations.keys())}",
                level="WARN",
            )

    def get_available_locales(self) -> list[LocaleInfo]:
        """
        Retrieves a list of all locales that have been successfully loaded.

        Returns:
            A list of LocaleInfo objects for each available locale.
        """
        return [
            LocaleInfo(
                key=locale_code,
                label=entries.get(self.label_key, locale_code),
            )
            for locale_code, entries in self._translations.items()
        ]

    def load(self) -> None:
        """
        Scans the configured locales directory, parses all language files, and populates
        the internal translation dictionary.
        """
        self._translations.clear()
        func.debug(f"[LocaleService] Loading locales from: {self.locales_dir}")

        if not self.locales_dir.is_dir():
            func.log(f"[LocaleService] Locales directory not found: {self.locales_dir}", level="WARN")
            return

        for locale_dir in sorted(self.locales_dir.iterdir()):
            if not locale_dir.is_dir():
                continue

            locale_code = locale_dir.name
            self._translations[locale_code] = {}
            files = list(locale_dir.rglob(f"*{self.extension}"))
            func.debug(f"[LocaleService] '{locale_code}': found {len(files)} '{self.extension}' file(s)")

            for file_path in files:
                namespace = self._build_namespace(locale_dir, file_path)
                entries = self._parse_file(file_path)
                func.debug(f"[LocaleService] Parsed {file_path} -> namespace='{namespace}' ({len(entries)} keys)")

                for key, value in entries.items():
                    full_key = f"{namespace}.{key}" if namespace else key
                    self._translations[locale_code][full_key] = value

        summary = {code: len(entries) for code, entries in self._translations.items()}
        func.debug(f"[LocaleService] Loaded locales: {summary}")

    def get(self, key: str, locale: str | None = None, /, **kwargs: object) -> str:
        """
        Retrieves a translated string for a given key.

        If the key is not found in the target locale, it falls back to the default locale.
        If the key is still not found, the key itself is returned.

        Args:
            key: The translation key (e.g., "greeting.hello").
            locale: The specific locale to use for this call. If None, uses the request context or current service locale.
            **kwargs: Dictionary of arguments to format into the translation string.

        Returns:
            The translated string, or the key if translation fails.
        """
        target_locale = locale or _request_locale.get() or self.current_locale

        value = self._translations.get(target_locale, {}).get(key)

        if value is None and target_locale != self.default_locale:
            value = self._translations.get(self.default_locale, {}).get(key)

        if value is None:
            func.debug(
                f"[LocaleService] Missing key '{key}' (locale='{target_locale}', default='{self.default_locale}')"
            )
            return key

        if kwargs:
            try:
                return value.format(**kwargs)
            except (KeyError, IndexError, ValueError) as e:
                # A bad translation must never break the program: show it unformatted.
                func.log(f"[LocaleService] Format error for key '{key}': {type(e).__name__}: {e}", level="WARN")
                return value

        return value

    def get_locale_data(
        self, locale: str, scopes: list[str] | None = None
    ) -> dict[str, str]:
        """
        Retrieves all translations for a specific locale, merging with the default locale,
        and optionally filtering by scope.

        Args:
            locale: The locale to retrieve data for.
            scopes: A list of namespace prefixes to filter the results by.

        Returns:
            A dictionary containing the requested translations.
        """
        merged = dict(self._translations.get(self.default_locale, {}))
        if locale != self.default_locale:
            merged.update(self._translations.get(locale, {}))

        if not scopes:
            return merged

        prefixes = tuple(f"{scope}." for scope in scopes)
        return {k: v for k, v in merged.items() if k.startswith(prefixes)}

    def get_api_payload(
        self, locale: str | None = None, scopes: list[str] | None = None
    ) -> LocalePayload:
        """
        Generates a complete payload object containing locale metadata and translations.

        Args:
            locale: The desired locale for the payload. If None, uses the service's current locale.
            scopes: Optional list of namespaces to restrict the returned translations to.

        Returns:
            A LocalePayload object.
        """
        target_locale = (
            locale if locale in self._translations else self.default_locale
        )

        return LocalePayload(
            locale=target_locale,
            default_locale=self.default_locale,
            available_locales=self.get_available_locales(),
            translations=self.get_locale_data(target_locale, scopes=scopes),
        )

    def _build_namespace(self, locale_dir: Path, file_path: Path) -> str:
        """
        Constructs a dot-separated namespace path from a file's location relative to the locale directory.

        Args:
            locale_dir: The directory containing the locale code.
            file_path: The path to the language file.

        Returns:
            The constructed namespace string.
        """
        relative = file_path.relative_to(locale_dir).with_suffix("")
        return ".".join(relative.parts)

    def _parse_file(self, file_path: Path) -> dict[str, str]:
        """
        Parses the content of a language file using the external parse_lang function.

        Args:
            file_path: The path to the language file.

        Returns:
            A dictionary mapping keys to their translated values.
        """
        return parse_lang(file_path.read_text(encoding="utf-8"))

def _configured_locale(environ: dict[str, str]) -> str | None:
    """
    Reads the LOCALE setting from the user's configuration file (config.json)
    to determine the preferred locale before the main service is fully initialized.

    Args:
        environ: The environment variables dictionary.

    Returns:
        The locale string found in the config, or None if reading fails.
    """
    root = environ.get("AI_ASSISTANT_DIRECTORY") or os.path.join(os.path.expanduser("~"), "Ai")
    path = os.path.join(root, "config.json")
    try:
        with open(path, "r", encoding="utf-8") as f:
            value = json.load(f).get(LOCALE_SETTING)
    except (OSError, ValueError, AttributeError):
        return None
    return str(value).strip() if value else None