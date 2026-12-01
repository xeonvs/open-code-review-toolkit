"""Bounded inert Markdown presentation, after independent material admission."""

from __future__ import annotations

import re
import string
from collections.abc import Iterable
from typing import Any
from urllib.parse import unquote, urlsplit

from mistune import BlockState
from mistune.renderers.markdown import MarkdownRenderer

from ocr_toolkit.common.value_boundaries import complete_value
from ocr_toolkit.context.contracts import TextBudgets
from ocr_toolkit.context.dlp.datetimes import dated_anchor_phone_view
from ocr_toolkit.context.dlp.decoding import RepresentationLimit, _html_decode, bounded_nfkc
from ocr_toolkit.context.dlp.markup import _PARSER, interpret_markdown
from ocr_toolkit.context.dlp.presentation import has_unsafe_controls


class UnsafeDestination(ValueError):
    """A link cannot be delivered as an active destination."""


_HTML_LITERAL = {ord(c): f"&#{ord(c)};" for c in string.punctuation}
_HTML_LITERAL.update({ord("<"): "&lt;", ord(">"): "&gt;", ord("&"): "&amp;"})
_TEXT_LITERAL = {ord(c): f"&#{ord(c)};" for c in "\\[]!`"}
_BARE_DESTINATION = re.compile(r"(?i)(?<![\w+.-])(?:https?://|mailto:)[^\s<>\"`]+")
_QUOTED_DESTINATION_SEPARATOR = re.compile(r"'[,;]'")


def _bare_destinations(source: str) -> Iterable[tuple[str, tuple[str, ...]]]:
    for match in _BARE_DESTINATION.finditer(source):
        destination = match[0]
        start = match.start()
        if not start or source[start - 1] != "'":
            yield destination, ()
            continue
        address, closing_quote, tail = destination.rpartition("'")
        if not closing_quote or tail.strip(".,;:!?)]}"):
            yield destination, ()
            continue
        # A bare URL may contain apostrophes. Split only an explicitly
        # delimited sequence of quoted URLs with a complete outer boundary.
        parts = _QUOTED_DESTINATION_SEPARATOR.split(address)
        before_quote = source[start - 2] if start > 1 else " "
        if (
            len(parts) > 1
            and (before_quote.isspace() or before_quote in "([{=:;,")
            and all(
                not part.endswith(("\\", "'")) and _BARE_DESTINATION.fullmatch(part) is not None
                for part in parts
            )
            and complete_value(source, match.end())
        ):
            yield address, tuple(parts)
        else:
            yield address, ()


def _decode_destinations(destinations: Iterable[str], maximum: int) -> dict[str, None]:
    views: dict[str, None] = {}
    used = 0
    for material in destinations:
        for _ in range(3):
            # Active URLs separately require strict valid Unicode.
            transformed = _html_decode(unquote(material))
            if transformed == material:
                break
            if transformed not in views:
                used += len(transformed)
                if used > maximum:
                    raise RepresentationLimit("destination material budget")
                views[transformed] = None
            material = transformed
        else:
            if _html_decode(unquote(material)) != material:
                raise RepresentationLimit("destination material decoding depth")
    return views


def decoded_markup_material(value: str, decoded: str) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Return bounded independent material and joined destinations for registered matches."""

    destinations: dict[str, None] = {}
    joined: dict[str, None] = {}
    for source in dict.fromkeys((value, decoded, bounded_nfkc(decoded, original=value))):
        if "[" in source or "<" in source:
            markup = interpret_markdown(source)
            destinations.update(dict.fromkeys((*markup.links, *markup.hidden)))
        if "%" in source:
            for destination, parts in _bare_destinations(source):
                if parts:
                    destinations.update(dict.fromkeys(parts))
                    joined[destination] = None
                else:
                    destinations[destination] = None
    maximum = 4 * len(value) + 4096
    material = _decode_destinations(destinations, maximum)
    # Reserve separate bounded space for registered matching so retaining the
    # original separators cannot exhaust the independent material budget.
    joined_material = _decode_destinations(joined, maximum)
    return tuple(material), tuple(text for text in joined_material if text not in material)


def validate_destination(value: str) -> None:
    """Validate both wire and decoded destinations without resolving a host."""

    if re.search(r"%(?![0-9A-Fa-f]{2})", value):
        raise UnsafeDestination("malformed URL encoding")
    candidate = value
    for _ in range(3):
        if (
            has_unsafe_controls(candidate, display=True)
            or any(c.isspace() and c != " " for c in candidate)
            or any(c in candidate for c in '\\<>"`')
            or candidate.startswith("//")
            or candidate != candidate.lstrip()
        ):
            raise UnsafeDestination("unsafe URL characters")
        try:
            parsed = urlsplit(candidate)
            if parsed.scheme.lower() not in {"", "http", "https"}:
                raise UnsafeDestination("unsafe URL scheme")
            if parsed.netloc and not parsed.scheme:
                raise UnsafeDestination("URL authority requires an allowed scheme")
            if parsed.username is not None or parsed.password is not None:
                raise UnsafeDestination("URL user information")
            if parsed.scheme and (not parsed.hostname or not parsed.netloc):
                raise UnsafeDestination("missing URL authority")
            if parsed.netloc and (
                " " in parsed.netloc or (parsed.port is not None and not 0 <= parsed.port <= 65535)
            ):
                raise UnsafeDestination("invalid URL authority")
        except ValueError as exc:
            raise UnsafeDestination("malformed URL") from exc
        try:
            decoded = _html_decode(unquote(candidate, errors="strict"))
        except UnicodeError as exc:
            raise UnsafeDestination("invalid URL Unicode") from exc
        if decoded == candidate:
            return
        candidate = decoded
    raise UnsafeDestination("URL decoding depth")


def _join(parts: Iterable[str], budgets: TextBudgets) -> str:
    chunks: list[str] = []
    chars = size = lines = 0
    for part in parts:
        chars += len(part)
        size += len(part.encode("utf-8"))
        lines += part.count("\n")
        if chars > budgets.max_chars or size > budgets.max_bytes or lines + 1 > budgets.max_lines:
            raise RepresentationLimit("safe presentation expansion")
        chunks.append(part)
    return "".join(chunks)


class _SafeRenderer(MarkdownRenderer):
    def __init__(self, budgets: TextBudgets) -> None:
        super().__init__()
        self.budgets = budgets

    def render_tokens(self, tokens: Iterable[dict[str, Any]], state: BlockState) -> str:
        return _join(self.iter_tokens(tokens, state), self.budgets)

    def text(self, token: dict[str, Any], state: BlockState) -> str:
        # Entity spelling preserves literal punctuation without introducing a
        # backslash into an otherwise valid numeric or credential boundary.
        return re.sub(
            r"\\([\\`<!&*_\[\]~])",
            lambda m: f"&#{ord(m[1])};",
            super().text(token, state),
        ).translate(_TEXT_LITERAL)

    def __call__(self, tokens: Iterable[dict[str, Any]], state: BlockState) -> str:
        def parts() -> Iterable[str]:
            yield self.render_tokens(tokens, state).rstrip()
            for reference in self.render_referrences(state):
                yield "\n\n"
                yield reference

        return _join(parts(), self.budgets).strip()

    def inline_html(self, token: dict[str, Any], state: BlockState) -> str:
        raw: str = token["raw"]
        # HTML escaping alone could activate Markdown hidden in comments or
        # attributes. Encode punctuation as literal text too, preserving every
        # character without creating images, links or code delimiters.
        count = sum(len(_HTML_LITERAL.get(ord(c), c)) for c in raw)
        if (
            count > self.budgets.max_chars
            or count + len(raw.encode()) - len(raw) > self.budgets.max_bytes
        ):
            raise RepresentationLimit("HTML escaping expansion")
        return raw.translate(_HTML_LITERAL)

    def block_html(self, token: dict[str, Any], state: BlockState) -> str:
        return self.inline_html(token, state) + "\n\n"

    def image(self, token: dict[str, Any], state: BlockState) -> str:
        # An ordinary link retains the alt text, URL and title without fetching.
        token = dict(token, type="link")
        return self.link(token, state)

    def block_code(self, token: dict[str, Any], state: BlockState) -> str:
        # Model prose cannot activate a host's executable/diagram fence handler.
        # Literal source bytes are kept; the typed diagram has its own renderer.
        return super().block_code(dict(token, attrs={"info": "text"}), state)


def _project_once(value: str, budgets: TextBudgets) -> str:
    """Project admitted prose; parser and output construction are independently bounded."""

    if not any(c in value for c in "<>&`*_~[]\\!"):
        return value
    tokens, state = _PARSER.parse(value)
    assert isinstance(tokens, list)
    stack = list(tokens)
    rewrite = False
    validated: dict[str, str] = {}

    def validate(attrs: dict[str, Any]) -> None:
        url = attrs["url"]
        if url not in validated:
            validate_destination(url)
            # Keep equivalent letter spelling through the rendered material recheck.
            validated[url] = dated_anchor_phone_view(url)
        attrs["url"] = validated[url]

    while stack:
        token = stack.pop()
        if token["type"] in {"link", "image"}:
            validate(token["attrs"])
        rewrite = (
            rewrite
            or token["type"] in {"inline_html", "block_html", "image"}
            or token["type"] == "block_code"
            or (
                token["type"] == "text"
                and (
                    any(c in token.get("raw", "") for c in "!`")
                    or re.search(r"<[!/?A-Za-z]", token.get("raw", "")) is not None
                )
            )
        )
        stack.extend(token.get("children", ()))
    # Unused definitions are still supplied material, not invisible exceptions.
    for attrs in state.env["ref_links"].values():
        validate(attrs)
    if not rewrite:
        # Keep existing harmless syntax and literal carriers exactly. Rewriting
        # them merely to canonicalize Markdown can invent credential material.
        return value
    return _SafeRenderer(budgets)(tokens, state)


def project_prose(value: str, budgets: TextBudgets) -> str:
    """Deliver only a stable projection; at most three bounded parser passes."""

    for _ in range(3):
        projected = _project_once(value, budgets)
        if projected == value:
            return projected
        value = projected
    raise RepresentationLimit("noncanonical Markdown presentation")
