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
    return LocaleService.get_instance().get(f"modules.localize.export.{key}", **kwargs)


Texts = Dict[str, str]

DEFAULT_OUT = os.path.join(".agents", "locale", "export")
SINGLE_NAME = "locales.json"


def languages_on_disk(catalog_root: str) -> List[str]:
    """The language folders under the catalog folder."""
    if not os.path.isdir(catalog_root):
        return []
    return sorted(name for name in os.listdir(catalog_root) if os.path.isdir(os.path.join(catalog_root, name)))


def texts_of(catalog_root: str, lang: str) -> Texts:
    """Every text of one language by full key: the namespace from the file's path, then the entry's key."""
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
    """``{"a.b.c": x}`` -> ``{"a": {"b": {"c": x}}}``. A key that is also the start of another key
    (``a.b`` and ``a.b.c``) cannot be nested: ValueError names them."""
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
    """lang -> {"texts": {...}, "missing": [keys], "orphans": [keys]}. Texts are in the source
    catalog's key order; a missing key takes the source text when ``fallback``, and a key the
    source no longer has (an orphan) is left out."""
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
    """Writes the files; returns their paths. ``out``: a folder, or a ``.json`` file with ``single``."""
    def shape(texts):
        return nest(texts) if nested else texts

    def dump(path, data):
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=indent)
            f.write("\n")
        return path

    shaped = {lang: shape(info["texts"]) for lang, info in result.items()}   # a clash fails before any write
    if single:
        return [dump(out if out.endswith(".json") else os.path.join(out, SINGLE_NAME), shaped)]
    return [dump(os.path.join(out, f"{lang}.json"), data) for lang, data in shaped.items()]
