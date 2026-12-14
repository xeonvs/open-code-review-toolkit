"""Resolve the offline telemetry report catalog."""

from ocr_toolkit.common import catalogs
from ocr_toolkit.common.catalogs import DEFAULT_LANGUAGE as DEFAULT_LANGUAGE
from ocr_toolkit.common.catalogs import LANGUAGES as LANGUAGES
from ocr_toolkit.common.catalogs import language_code as language_code


def catalog(code: str) -> dict[str, str]:
    return catalogs.catalog("telemetry", code)
