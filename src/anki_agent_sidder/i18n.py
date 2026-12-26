"""Internationalization (i18n) catalog loaded from per-locale JSON files."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

LOCALES_DIR = Path(__file__).resolve().parent / "locales"

SUPPORTED_LANGUAGES: tuple[str, ...] = (
    "zh",
    "zh-tw",
    "en",
    "ja",
    "ko",
    "es",
    "fr",
    "de",
    "pt-br",
    "ru",
    "it",
    "pl",
    "tr",
    "vi",
    "nl",
    "id",
    "uk",
    "th",
    "cs",
    "ar",
)

RTL_LANGUAGES: frozenset[str] = frozenset({"ar"})

LANGUAGE_OPTIONS: tuple[dict[str, str], ...] = (
    {"code": "auto", "label": "Auto (Anki)"},
    {"code": "en", "label": "English"},
    {"code": "zh", "label": "简体中文"},
    {"code": "zh-tw", "label": "繁體中文"},
    {"code": "ja", "label": "日本語"},
    {"code": "ko", "label": "한국어"},
    {"code": "es", "label": "Español"},
    {"code": "fr", "label": "Français"},
    {"code": "de", "label": "Deutsch"},
    {"code": "pt-br", "label": "Português (Brasil)"},
    {"code": "ru", "label": "Русский"},
    {"code": "it", "label": "Italiano"},
    {"code": "pl", "label": "Polski"},
    {"code": "tr", "label": "Türkçe"},
    {"code": "vi", "label": "Tiếng Việt"},
    {"code": "nl", "label": "Nederlands"},
    {"code": "id", "label": "Bahasa Indonesia"},
    {"code": "uk", "label": "Українська"},
    {"code": "th", "label": "ภาษาไทย"},
    {"code": "cs", "label": "Čeština"},
    {"code": "ar", "label": "العربية"},
)

_LOCALE_ALIASES: dict[str, str] = {
    "zh-cn": "zh",
    "zh-sg": "zh",
    "zh-hans": "zh",
    "zh-hans-cn": "zh",
    "zh-tw": "zh-tw",
    "zh-hk": "zh-tw",
    "zh-mo": "zh-tw",
    "zh-hant": "zh-tw",
    "zh-hant-tw": "zh-tw",
    "zh-hant-hk": "zh-tw",
    "pt": "pt-br",
    "pt-pt": "pt-br",
    "pt-br": "pt-br",
}


def _load_locale_catalogs() -> tuple[
    dict[str, dict[str, str]],
    dict[str, dict[str, dict[str, Any]]],
    dict[str, dict[str, str]],
]:
    ui_table: dict[str, dict[str, str]] = {}
    modes_table: dict[str, dict[str, dict[str, Any]]] = {}
    mcp_table: dict[str, dict[str, str]] = {}
    for code in SUPPORTED_LANGUAGES:
        path = LOCALES_DIR / f"{code}.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        ui_table[code] = dict(data.get("ui") or {})
        modes_table[code] = dict(data.get("modes") or {})
        mcp_table[code] = dict(data.get("mcp_tools") or {})
    return ui_table, modes_table, mcp_table


UI_TRANSLATIONS, BUILTIN_MODE_L10N, MCP_TOOL_DESCRIPTIONS = _load_locale_catalogs()


def detect_anki_language() -> str:
    """Detect current Anki UI language if running inside Anki."""
    try:
        from anki.lang import current_lang

        return str(current_lang or "")
    except Exception:
        return ""


def normalize_language_code(raw: str | None) -> str | None:
    """Normalize a locale string (e.g. 'zh_TW', 'pt_BR', 'fr_FR') to a supported code."""
    cleaned = (raw or "").strip().lower().replace("_", "-")
    if not cleaned:
        return None
    if cleaned in SUPPORTED_LANGUAGES:
        return cleaned
    if cleaned in _LOCALE_ALIASES:
        return _LOCALE_ALIASES[cleaned]
    prefix = cleaned.split("-", 1)[0]
    if prefix in SUPPORTED_LANGUAGES:
        return prefix
    if prefix in _LOCALE_ALIASES:
        return _LOCALE_ALIASES[prefix]
    return None


def resolve_language(configured: str | None, anki_lang: str | None = None) -> str:
    """Map configured language ('auto' or explicit code) to one of SUPPORTED_LANGUAGES."""
    raw = (configured or "auto").strip().lower()
    if raw != "auto":
        return normalize_language_code(raw) or "en"

    host_lang = anki_lang if anki_lang is not None else detect_anki_language()
    return normalize_language_code(host_lang) or "en"


def is_rtl_language(lang: str) -> bool:
    """Return True if the resolved language code uses right-to-left script."""
    return (lang or "").strip().lower() in RTL_LANGUAGES


def get_ui_strings(lang: str) -> dict[str, str]:
    resolved = lang if lang in UI_TRANSLATIONS else "en"
    merged = dict(UI_TRANSLATIONS["en"])
    merged.update(UI_TRANSLATIONS[resolved])
    return merged


def get_builtin_mode_l10n(mode_id: str, lang: str) -> dict[str, Any] | None:
    resolved = lang if lang in BUILTIN_MODE_L10N else "en"
    return BUILTIN_MODE_L10N[resolved].get(mode_id)
