import threading
from dataclasses import dataclass
from pathlib import Path
from typing import ClassVar, Protocol

DEFAULT_LOCALES_DIR = Path(__file__).resolve().parents[3] / "assets" / "locales"


@dataclass(frozen=True)
class LocaleInfo:
    key: str
    label: str


@dataclass(frozen=True)
class LocalePayload:
    locale: str
    default_locale: str
    available_locales: list[LocaleInfo]
    translations: dict[str, str]


class LocaleServiceProtocol(Protocol):
    def load(self) -> None: ...
    def set_locale(self, locale: str) -> None: ...
    def get_available_locales(self) -> list[LocaleInfo]: ...
    def get(self, key: str, locale: str | None = None, **kwargs: object) -> str: ...
    def get_locale_data(
        self, locale: str, scopes: list[str] | None = None
    ) -> dict[str, str]: ...
    def get_api_payload(
        self, locale: str | None = None, scopes: list[str] | None = None
    ) -> LocalePayload: ...


class LocaleService(LocaleServiceProtocol):
    _instance: ClassVar["LocaleService | None"] = None
    _lock: ClassVar[threading.Lock] = threading.Lock()

    def __init__(
        self,
        locales_dir: str | Path = DEFAULT_LOCALES_DIR,
        default_locale: str = "en-US",
        extension: str = ".lang",
        label_key: str = "meta.label",
    ) -> None:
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
        default_locale: str = "en-US",
    ) -> "LocaleService":
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    instance = cls(locales_dir=locales_dir, default_locale=default_locale)
                    instance.load()
                    cls._instance = instance
        return cls._instance

    @classmethod
    def reset_instance(cls) -> None:
        with cls._lock:
            cls._instance = None

    def set_locale(self, locale: str) -> None:
        if locale in self._translations:
            self.current_locale = locale

    def get_available_locales(self) -> list[LocaleInfo]:
        return [
            LocaleInfo(
                key=locale_code,
                label=entries.get(self.label_key, locale_code),
            )
            for locale_code, entries in self._translations.items()
        ]

    def load(self) -> None:
        self._translations.clear()

        if not self.locales_dir.is_dir():
            return

        for locale_dir in sorted(self.locales_dir.iterdir()):
            if not locale_dir.is_dir():
                continue

            locale_code = locale_dir.name
            self._translations[locale_code] = {}

            for file_path in locale_dir.rglob(f"*{self.extension}"):
                namespace = self._build_namespace(locale_dir, file_path)
                entries = self._parse_file(file_path)

                for key, value in entries.items():
                    full_key = f"{namespace}.{key}" if namespace else key
                    self._translations[locale_code][full_key] = value

    def get(self, key: str, locale: str | None = None, **kwargs: object) -> str:
        target_locale = locale or self.current_locale

        value = self._translations.get(target_locale, {}).get(key)

        if value is None and target_locale != self.default_locale:
            value = self._translations.get(self.default_locale, {}).get(key)

        if value is None:
            return key

        if kwargs:
            try:
                return value.format(**kwargs)
            except KeyError:
                return value

        return value

    def get_locale_data(
        self, locale: str, scopes: list[str] | None = None
    ) -> dict[str, str]:
        # Merge base locale with target to guarantee fallback on the client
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
        relative = file_path.relative_to(locale_dir).with_suffix("")
        return ".".join(relative.parts)

    def _parse_file(self, file_path: Path) -> dict[str, str]:
        entries: dict[str, str] = {}
        current_key: str | None = None
        buffer: list[str] = []

        def flush() -> None:
            if current_key is None:
                return
            # Trim blank lines only at the edges to preserve internal paragraphs
            start = 0
            end = len(buffer)
            while start < end and buffer[start] == "":
                start += 1
            while end > start and buffer[end - 1] == "":
                end -= 1
            entries[current_key] = "\n".join(buffer[start:end])

        with file_path.open("r", encoding="utf-8") as f:
            for raw_line in f:
                stripped = raw_line.strip()

                if stripped.startswith("//"):
                    continue

                if stripped.startswith("@[") and stripped.endswith("]"):
                    flush()
                    current_key = stripped[2:-1].strip()
                    buffer = []
                elif current_key is not None:
                    buffer.append(raw_line.rstrip())

        flush()
        return entries