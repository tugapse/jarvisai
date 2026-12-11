"""
/api/v1/locale: the web UI's texts in one language.

The catalogs are jarvis-web's own (``locales/<lang>/**/*.lang`` inside the served build, or
SERVER_WEB_LOCALES_DIR while developing), so every frontend version brings the keys it uses.
No pairing needed: the pairing screen needs its texts too.

Language, first match wins: ``?lang=``, the browser's Accept-Language, the server's own language,
the default (en-EN). Missing keys fall back to en-EN.
"""

from dataclasses import asdict
from pathlib import Path
from typing import List, Optional

from fastapi import APIRouter, Request

from ai.services.locale_service import DEFAULT_LOCALE, LocaleService

router = APIRouter(prefix="/api/v1/locale")


def web_locales(folder: Optional[Path]) -> Optional[LocaleService]:
    """The web UI's catalogs in ``folder`` (None when it has none)."""
    if folder is None or not Path(folder).is_dir():
        return None
    service = LocaleService(locales_dir=folder, default_locale=DEFAULT_LOCALE)
    service.load()
    return service


def accepted_languages(header: Optional[str]) -> List[str]:
    """'pt-PT,pt;q=0.9,en;q=0.8' -> ['pt-PT', 'pt', 'en'] (by weight; q=0 and '*' left out)."""
    weighted = []
    for index, part in enumerate((header or "").split(",")):
        tag, _, params = part.strip().partition(";")
        tag = tag.strip()
        if not tag or tag == "*":
            continue
        weight = 1.0
        for param in params.split(";"):
            name, _, value = param.strip().partition("=")
            if name.strip() == "q":
                try:
                    weight = float(value)
                except ValueError:
                    weight = 0.0
        if weight > 0:
            weighted.append((-weight, index, tag))
    return [tag for _, _, tag in sorted(weighted)]


def pick_locale(service: LocaleService, lang: Optional[str], accept_language: Optional[str]) -> str:
    candidates = [lang, *accepted_languages(accept_language), LocaleService.get_instance().current_locale]
    for tag in candidates:
        match = service.match_locale(tag)
        if match:
            return match
    return service.default_locale


@router.get("")
async def get_locale(request: Request, lang: Optional[str] = None):
    """
    ``{locale, default_locale, available_locales: [{key, label}], translations: {key: text}}``.
    Without catalogs: the default locale and no translations (the web UI keeps its built-in English).
    """
    service: Optional[LocaleService] = getattr(request.app.state, "web_locales", None)
    if service is None:
        return {"locale": DEFAULT_LOCALE, "default_locale": DEFAULT_LOCALE,
                "available_locales": [], "translations": {}}
    locale = pick_locale(service, lang, request.headers.get("accept-language"))
    return asdict(service.get_api_payload(locale))
