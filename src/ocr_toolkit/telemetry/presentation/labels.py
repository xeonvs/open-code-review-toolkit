"""Resolve supported report languages and load packaged translation catalogs."""

import json
from functools import cache
from importlib.resources import files

DEFAULT_LANGUAGE = "en"
LANGUAGES = {
    "en": ("english", "english (uk)", "english (us)"),
    "ru": ("russian",),
}


def language_code(label: str) -> str | None:
    base = label.lower().split("-")[0]
    return next((code for code, names in LANGUAGES.items() if base == code or base in names), None)


@cache
def catalog(code: str) -> dict[str, str]:
    if code not in LANGUAGES:
        raise ValueError("invalid telemetry report language")
    resource = files("ocr_toolkit.telemetry").joinpath("locales", f"{code}.json")
    return json.loads(resource.read_text(encoding="utf-8"))
