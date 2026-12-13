"""Language resolution and packaged report catalogs shared across adapters."""

from __future__ import annotations

import json
from functools import cache
from importlib.resources import files
from typing import Literal

from ocr_toolkit.common.language import resolve_review_language

DEFAULT_LANGUAGE = "en"
LANGUAGES = {
    "en": ("english", "english (uk)", "english (us)"),
    "ru": ("russian",),
}


def language_code(label: str) -> str | None:
    base = label.lower().split("-")[0]
    return next((code for code, names in LANGUAGES.items() if base == code or base in names), None)


@cache
def catalog(domain: Literal["reporting", "telemetry"], code: str) -> dict[str, str]:
    if code not in LANGUAGES or domain not in ("reporting", "telemetry"):
        raise ValueError("invalid report catalog")
    resource = files(f"ocr_toolkit.{domain}").joinpath("locales", f"{code}.json")
    return json.loads(resource.read_text(encoding="utf-8"))


def report_labels() -> dict[str, str]:
    return catalog(
        "reporting", language_code(resolve_review_language(warn=False)) or DEFAULT_LANGUAGE
    )
