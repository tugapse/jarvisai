"""
``ai localize export``: the catalogs as JSON, for a project that reads its texts some other way.

One file per language (``<out>/<lang>.json``) or one file with every language
(``{"en-EN": {...}, "pt-PT": {...}}``). Keys are full keys (``namespace.group.name``), flat, or
nested by their dots (the shape i18next and ngx-translate read). Values keep their ``{name}``
placeholders and their ``{{`` / ``}}`` braces as they are: the program fills them.
"""
import json
import os
from typing import Dict, Iterable, List, Optional

from ai.services.lang_format import parse_lang
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    """
    Retrieves a translated string using a key from the locale service.

    Args:
        key: The full key to look up in the locale service.
        **kwargs: Keyword arguments to be substituted into the string placeholders.

    Returns:
        The translated string.
    """
    return LocaleService.get_instance().get(f"modules.localize.export.{key}", **kwargs)


Texts = Dict[str, str]

DEFAULT_OUT = os.path.join(".agents", "locale", "export")
SINGLE_NAME = "locales.json"


def languages_on_disk(catalog_root: str) -> List[str]:
    """
    Identifies and returns a sorted list of language directories found within the catalog root.

    Args:
        catalog_root: The root directory containing language subdirectories.

    Returns:
        A list of language codes (strings) corresponding to subdirectories.
    """
    if not os.path.isdir(catalog_root):
        return []
    return sorted(name for name in os.listdir(catalog_root) if os.path.isdir(os.path.join(catalog_root, name)))


def texts_of(catalog_root: str, lang: str) -> Texts:
    """
    Scans a specific language directory to extract all localized text entries.

    It walks through all subdirectories and .lang files, constructing full keys
    from the file path structure (namespace.group.name).

    Args:
        catalog_root: The root directory where language catalogs are stored.
        lang: The specific language code directory to process.

    Returns:
        A dictionary mapping full text keys (str) to their localized values (str).
    """
    root = os.path.join(catalog_root, lang)
    texts: Texts = {}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        for name in sorted(filenames):
            if not name.endswith(".lang"):
                continue
            path = os.path.join(dirpath, name)
            namespace = os.path.splitext(os.path.relpath(path, root))[0].replace(os.sep, ".")
            with open(path, encoding="utf-8") as f:
                for key, value in parse_lang(f.read()).items():
                    texts[f"{namespace}.{key}"] = value
    return texts


def nest(texts: Texts) -> Dict[str, object]:
    """
    Converts a flat dictionary of key-value pairs (e.g., {"a.b.c": x}) into a nested
    dictionary structure (e.g., {"a": {"b": {"c": x}}}).

    Raises:
        ValueError: If a key conflicts with a path prefix (e.g., "a.b" and "a.b.c")
                    or if a key is a prefix of another key but is not structured correctly.

    Args:
        texts: The flat dictionary of texts to be nested.

    Returns:
        A nested dictionary structure.
    """
    tree: Dict[str, object] = {}
    clashes = []
    for full in sorted(texts):
        node = tree
        parts = full.split(".")
        for i, part in enumerate(parts[:-1]):
            child = node.setdefault(part, {})
            if not isinstance(child, dict):
                clashes.append(f"{'.'.join(parts[:i + 1])} / {full}")
                break
            node = child
        else:
            if parts[-1] in node:
                clashes.append(f"{full} / {full}.*")
            else:
                node[parts[-1]] = texts[full]
    if clashes:
        raise ValueError(_t("error.nesting_clash_2", clashes=", ".join(clashes[:10]), clashes1=(" " + _t("error.nesting_clash", clashes=len(clashes) - 10)) if len(clashes) > 10 else ""))
    return tree


def build(catalog_root: str, source_lang: str, languages: Iterable[str], fallback: bool = False) -> Dict[str, Dict[str, object]]:
    """
    Builds the localization data structure for multiple languages based on a source language.

    For each target language, it compares its texts against the source language's texts.
    It tracks missing keys (which might be filled by the source if fallback is True)
    and orphaned keys (keys present in the target but not in the source).

    Args:
        catalog_root: The root directory containing all language catalogs.
        source_lang: The language catalog to use as the primary source of truth.
        languages: An iterable of language codes to process.
        fallback: If True, missing keys in a target language will be populated with the source language's text.

    Returns:
        A dictionary where keys are language codes, and values contain 'texts', 'missing', and 'orphans' lists.
    """
    source = texts_of(catalog_root, source_lang)
    out: Dict[str, Dict[str, object]] = {}
    for lang in languages:
        found = source if lang == source_lang else texts_of(catalog_root, lang)
        texts: Texts = {}
        missing = []
        for key, text in source.items():
            if key in found:
                texts[key] = found[key]
            else:
                missing.append(key)
                if fallback:
                    texts[key] = text
        out[lang] = {"texts": texts, "missing": missing, "orphans": sorted(set(found) - set(source))}
    return out


def write(result: Dict[str, Dict[str, object]], out: str, single: bool = False, nested: bool = False,
          indent: Optional[int] = 1) -> List[str]:
    """
    Writes the processed localization data into JSON files or a single JSON file.

    Args:
        result: The dictionary containing language data, generated by build().
        out: The output path. If it ends in ".json", a single file is created. Otherwise, it is treated as a directory.
        single: If True, all languages are written into one file (locales.json).
        nested: If True, the text keys are converted into a nested dictionary structure.
        indent: The indentation level for the JSON output.

    Returns:
        A list of paths to the files that were successfully written.
    """
    def shape(texts):
        """Helper to apply nesting if requested."""
        return nest(texts) if nested else texts

    def dump(path, data):
        """Helper to handle directory creation and JSON writing."""
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=indent)
            f.write("\n")
        return path

    shaped = {lang: shape(info["texts"]) for lang, info in result.items()}   # a clash fails before any write
    if single:
        return [dump(out if out.endswith(".json") else os.path.join(out, SINGLE_NAME), shaped)]
    return [dump(os.path.join(out, f"{lang}.json"), data) for lang, data in shaped.items()]