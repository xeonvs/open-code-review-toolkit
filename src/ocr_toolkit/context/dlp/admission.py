"""Independent normalization and closed DLP checks for context projections."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from functools import cache, wraps
from typing import ParamSpec

import regex

from ocr_toolkit.common.redaction import (
    environment_secret_values,
    has_sensitive_material,
    redact_env_secret_values,
)
from ocr_toolkit.context.code_text import CodeTextContext, TextSink
from ocr_toolkit.context.contracts import TextBudgets
from ocr_toolkit.context.dlp.arithmetic import binary_size_phone_view
from ocr_toolkit.context.dlp.credentials import credential_reference_view
from ocr_toolkit.context.dlp.datetimes import dated_anchor_phone_view
from ocr_toolkit.context.dlp.decoding import _html_decode, _mermaid_decode, bounded_nfkc
from ocr_toolkit.context.dlp.email import contains_email
from ocr_toolkit.context.dlp.markup import (
    RepresentationLimit,
    interpret_markdown,
    strip_format_markers,
)
from ocr_toolkit.context.dlp.numeric import (
    _contains_phone,
    _explicit_contact_phone,
    phone_markup_view,
)
from ocr_toolkit.context.dlp.presentation import canonical_whitespace, has_unsafe_controls
from ocr_toolkit.context.dlp.projection import (
    UnsafeDestination,
    decoded_markup_material,
    project_prose,
)
from ocr_toolkit.result_contract import FORBIDDEN_SOURCE_CLASSES

MARKDOWN_DEST_RE = re.compile(
    r"(?:\]\(\s*<?(?:https?://|mailto:)|^\s*\[[^\]\n]+\]:\s*<?(?:https?://|mailto:)|"
    r"<(?:https?://|mailto:))",
    re.IGNORECASE | re.MULTILINE,
)
HTML_COMMENT_RE = regex.compile(r"<!--[\s\S]*?-->")
HTML_TAG_RE = regex.compile(r"</?[A-Za-z][^>\n]*>")
MARKDOWN_ESCAPE_RE = re.compile(r"\\([\\`*{}\[\]()#+\-.!_>~|])")
MARKDOWN_FORMAT_RE = re.compile(r"[`*_~]")
DISPLAY_WHITESPACE_RE = re.compile(r"\s+")
MIN_EXACT_EXCERPT_CHARS = 24
MAX_FORBIDDEN_MATCH_WORK = 50_000_000
EXCERPT_INDEX_WINDOWS = 128 * 1024
DLP_ENV_NAME = "OCR_DLP_ENABLED"
TRUE_VALUES = frozenset({"1", "true", "yes", "on"})
FALSE_VALUES = frozenset({"0", "false", "no", "off"})
_DLP_ENABLED: ContextVar[bool] = ContextVar("ocr_dlp_enabled", default=True)
_STORE_SECRETS: ContextVar[Callable[[], tuple[str, ...]] | None] = ContextVar(
    "ocr_store_secrets", default=None
)


@contextmanager
def store_admission_scope() -> Iterator[None]:
    """Snapshot lazily for exactly one synchronous context store validation."""
    token = _STORE_SECRETS.set(cache(environment_secret_values))
    try:
        yield
    finally:
        _STORE_SECRETS.reset(token)


@dataclass(frozen=True, slots=True)
class DLPResult:
    """Return admitted normalized text or one closed failure reason."""

    admitted: bool
    text: str | None
    reason: str
    detector: str | None = None
    source_classes: tuple[str, ...] = ()


def resolve_dlp_enabled(environment: Mapping[str, str]) -> bool:
    """Resolve the public DLP switch once without exposing its raw value."""

    raw = environment.get(DLP_ENV_NAME, "").strip().lower()
    if not raw:
        return True
    if raw in TRUE_VALUES:
        return True
    if raw in FALSE_VALUES:
        return False
    raise ValueError(f"{DLP_ENV_NAME} must be one of true/false, 1/0, yes/no, or on/off")


@contextmanager
def dlp_mode(enabled: bool) -> Iterator[None]:
    """Apply one already-resolved DLP mode to synchronous review boundaries."""

    token = _DLP_ENABLED.set(enabled)
    try:
        yield
    finally:
        _DLP_ENABLED.reset(token)


def _semantic_secret_text(value: str) -> str:
    """Remove proven no-value assignments only from generic secret classification."""

    return credential_reference_view(value)


def _display_normalize(value: str) -> str:
    """Approximate closed text rendered by common Markdown/HTML constructs."""

    normalized = bounded_nfkc(_html_decode(value), original=value)
    normalized = interpret_markdown(normalized).visible
    normalized = MARKDOWN_ESCAPE_RE.sub(r"\1", normalized)
    normalized = canonical_whitespace(normalized)
    normalized = bounded_nfkc(normalized, original=value, fold=True)
    return DISPLAY_WHITESPACE_RE.sub(" ", normalized).strip()


def _source_normalize(value: str) -> str:
    """Normalize publishable source without discarding hidden HTML source text."""

    normalized = bounded_nfkc(_html_decode(value), original=value)
    normalized = MARKDOWN_ESCAPE_RE.sub(r"\1", normalized)
    normalized = strip_format_markers(normalized)
    normalized = canonical_whitespace(normalized)
    normalized = bounded_nfkc(normalized, original=value, fold=True)
    return DISPLAY_WHITESPACE_RE.sub(" ", normalized).strip()


@dataclass(frozen=True, slots=True)
class ForbiddenValue:
    """Attribute a private value when its owning source registers it."""

    value: str
    source_class: str
    structural_key: bool = False
    schema_word: bool = False

    def __post_init__(self) -> None:
        if self.source_class not in FORBIDDEN_SOURCE_CLASSES:
            raise ValueError("unknown forbidden source class")
        if self.schema_word and not (
            self.structural_key
            and self.source_class == "external_context"
            and len(self.value) < MIN_EXACT_EXCERPT_CHARS
            and re.fullmatch(r"[a-z]+", self.value)
        ):
            raise ValueError("invalid schema word registration")


@dataclass(frozen=True, slots=True)
class ForbiddenMatcher:
    """Compile protected values and their closed provenance once."""

    limited: bool = False
    short: dict[tuple[int, bool], dict[str, frozenset[str]]] = field(default_factory=dict)
    long: tuple[tuple[str, frozenset[str]], ...] = ()
    long_windows: int = 0
    schema_words: frozenset[str] = frozenset()

    @classmethod
    def compile(cls, values: tuple[str | ForbiddenValue, ...]) -> ForbiddenMatcher:
        registered: dict[tuple[str, bool], set[str]] = {}
        schema_words: set[str] = set()
        for item in values:
            if isinstance(item, ForbiddenValue) and item.schema_word:
                # Never remove a strict registration of the same word. A
                # delivered key, value or independent secret still wins.
                schema_words.add(item.value)
                continue
            value = item.value if isinstance(item, ForbiddenValue) else item
            source = item.source_class if isinstance(item, ForbiddenValue) else "other"
            structural_key = isinstance(item, ForbiddenValue) and item.structural_key
            candidate = normalize_text(value, allow_horizontal_tabs=True)
            if not candidate:
                continue
            try:
                representations = (_display_normalize(candidate), _source_normalize(candidate))
            except (RepresentationLimit, TimeoutError):
                return cls(limited=True)
            for representation in representations:
                if representation:
                    short_key = structural_key and len(representation) < MIN_EXACT_EXCERPT_CHARS
                    registered.setdefault((representation, short_key), set()).add(source)
        short: dict[tuple[int, bool], dict[str, frozenset[str]]] = {}
        long: list[tuple[str, frozenset[str]]] = []
        long_windows = 0
        for (text, short_key), classes in registered.items():
            if len(text) < MIN_EXACT_EXCERPT_CHARS:
                short.setdefault((len(text), short_key), {})[text] = frozenset(classes)
            else:
                long.append((text, frozenset(classes)))
                long_windows += len(text) - MIN_EXACT_EXCERPT_CHARS + 1
        return cls(
            short=short,
            long=tuple(long),
            long_windows=long_windows,
            schema_words=frozenset(schema_words),
        )

    def _match_short(self, value: str, matched: set[str]) -> None:
        for (width, tokens), rules in self.short.items():
            if len(rules) <= 4:
                for candidate, classes in rules.items():
                    found = candidate in value
                    if found and tokens:
                        found = (
                            re.search(rf"(?<!\w){re.escape(candidate)}(?!\w)", value) is not None
                        )
                    if found:
                        matched.update(classes)
                continue
            for start in range(len(value) - width + 1):
                end = start + width
                classes = rules.get(value[start:end])
                if classes and (not tokens or _token_boundaries(value, start, end)):
                    matched.update(classes)

    def _match_long(self, value: str, windows: int, matched: set[str]) -> None:
        width = MIN_EXACT_EXCERPT_CHARS
        for start in range(0, windows, EXCERPT_INDEX_WINDOWS):
            end = min(windows, start + EXCERPT_INDEX_WINDOWS)
            excerpts = {value[i : i + width] for i in range(start, end)}
            for candidate, classes in self.long:
                if not classes <= matched and any(
                    candidate[i : i + width] in excerpts for i in range(len(candidate) - width + 1)
                ):
                    matched.update(classes)

    def match_details(
        self, value: str, *, publication_prose: bool = False
    ) -> tuple[str | None, tuple[str, ...]]:
        """Return rejection and aggregate classes without retaining rejected content."""

        if self.limited:
            return "limit", ()
        if not self.short and not self.long and not self.schema_words:
            return None, ()
        matched: set[str] = set()
        try:
            representations = {_display_normalize(value), _source_normalize(value)}
            if self.schema_words and publication_prose:
                # Display and source normalization can both lose backticks.
                literal = _literal_normalize(value)
                if len(literal) > MAX_FORBIDDEN_MATCH_WORK:
                    return "limit", ()
                if _schema_reference(literal, self.schema_words, prose=True):
                    matched.add("external_context")
                # The prose exception ends at Markdown code and hidden metadata.
                for source in dict.fromkeys((value, _html_decode(value))):
                    markup = interpret_markdown(source)
                    if any(
                        _schema_reference(
                            _literal_normalize(fragment), self.schema_words, prose=False
                        )
                        for fragment in (*markup.hidden, *markup.code_fragments)
                    ):
                        matched.add("external_context")
                        break
        except (RepresentationLimit, TimeoutError):
            return "limit", ()
        for normalized in representations:
            windows = max(0, len(normalized) - MIN_EXACT_EXCERPT_CHARS + 1) if self.long else 0
            chunks = (windows + EXCERPT_INDEX_WINDOWS - 1) // EXCERPT_INDEX_WINDOWS
            work = (
                windows
                + chunks * self.long_windows
                + len(normalized)
                * (
                    bool(self.schema_words)
                    + sum(len(rules) if len(rules) <= 4 else 1 for rules in self.short.values())
                )
            )
            if work > MAX_FORBIDDEN_MATCH_WORK:
                return "limit", ()
            if self.schema_words and _schema_reference(
                normalized, self.schema_words, prose=publication_prose
            ):
                matched.add("external_context")
            self._match_short(normalized, matched)
            self._match_long(normalized, windows, matched)
        return ("forbidden", tuple(sorted(matched))) if matched else (None, ())

    def match_reason(self, value: str) -> str | None:
        return self.match_details(value)[0]

    def matches(self, value: str) -> bool:
        return self.match_reason(value) is not None


_QUOTE_PAIRS = {
    "`": "`",
    "'": "'",
    '"': '"',
    "«": "»",
    "“": "”",
    "\u2018": "\u2019",
    "„": "“",
    "\u2039": "\u203a",
}


_PROSE_ASIDE = re.compile(r"\([^\W\d_]+(?: [^\W\d_]+)*\)(?=[.,!?;]?(?: |$))")


def _schema_reference(text: str, words: frozenset[str], *, prose: bool) -> bool:
    """Allow bare public vocabulary in prose, retaining explicit field references."""
    for token in re.finditer(r"\w+", text):
        if token[0] not in words:
            continue
        if not prose:
            return True
        start, end = token.span()
        if text[max(0, start - 3) : start] == " . " or (start == 2 and text.startswith(". ")):
            return True
        if (start and text[start - 1] == "(") or text[end : end + 1] == ")":
            # Only a short standalone aside made entirely of words. Keep
            # calls, member access, quotes and assignments strict.
            opening = text.rfind("(", max(0, start - 128), start)
            if (
                opening >= 0
                and (not opening or text[opening - 1] == " ")
                and (opening < 2 or text[opening - 2].isalpha())
                and (aside := _PROSE_ASIDE.match(text, opening, opening + 129))
                and end < aside.end() <= opening + 128
            ):
                continue
        if start and text[start - 1] != " ":
            return True
        # Canonical whitespace has collapsed any padding inside quotes.
        if (
            start >= 2
            and text[start - 2] in _QUOTE_PAIRS
            and text[end : end + 2] == " " + _QUOTE_PAIRS[text[start - 2]]
        ):
            return True
        if text[end : end + 1] in (".", ",", "!", "?", ";"):
            end += 1
        if end < len(text) and (text[end] != " " or text[end + 1 : end + 2] in ("=", ":")):
            return True
    return False


def _token_boundaries(value: str, start: int, end: int) -> bool:
    before = value[start - 1] if start else ""
    after = value[end] if end < len(value) else ""
    return not (before == "_" or before.isalnum() or after == "_" or after.isalnum())


def normalize_text(value: object, *, allow_horizontal_tabs: bool = False) -> str | None:
    """Normalize NFC/newlines and reject unsupported controls."""

    if not isinstance(value, str):
        return None
    normalized = unicodedata.normalize("NFC", value.replace("\r\n", "\n").replace("\r", "\n"))
    allowed_controls = "\n\t" if allow_horizontal_tabs else "\n"
    if has_unsafe_controls(normalized, allowed=allowed_controls):
        return None
    return normalized.strip()


def _literal_normalize(value: str) -> str:
    """Security canonicalization for a fixed literal sink, preserving operators."""

    normalized = _html_decode(value)
    normalized = canonical_whitespace(normalized)
    return DISPLAY_WHITESPACE_RE.sub(
        " ", bounded_nfkc(normalized, original=value, fold=True)
    ).strip()


def _literal_contact_view(value: str, *, visible: bool, formatting: bool = True) -> str:
    """Sweep arbitrary markup in the already source-bound contact view."""

    normalized = bounded_nfkc(_html_decode(value), original=value)
    normalized = phone_markup_view(normalized, formatting=formatting)
    if visible:
        # Preserve actual formatting boundaries for contact detection. An
        # unmatched multiplication star stays literal; paired emphasis cannot
        # join an obfuscated phone into an apparently bare identifier.
        return _literal_normalize(interpret_markdown(normalized).contacts)
    return _source_normalize(normalized)


def _markup_phone(value: str, *, literal: bool, publication: bool) -> bool:
    markup = interpret_markdown(phone_markup_view(value, formatting=False))
    # Visible formatting is interpreted by the parser. Hidden HTML material
    # needs an independent sweep; stripping it or joining its digits would
    # silently make an obfuscated contact look like an opaque identifier.
    hidden = (
        (*markup.hidden_nonlinks, *(dated_anchor_phone_view(link) for link in markup.links))
        if publication and not literal
        else markup.hidden
    )
    return (
        not literal
        and _contains_phone(_literal_normalize(markup.contacts), publication=publication)
    ) or any(
        _contains_phone(phone_markup_view(_literal_normalize(fragment)), publication=publication)
        for fragment in hidden
    )


_P = ParamSpec("_P")


def _bounded_check(function: Callable[_P, DLPResult]) -> Callable[_P, DLPResult]:
    @wraps(function)
    def guarded(*args: _P.args, **kwargs: _P.kwargs) -> DLPResult:
        try:
            return function(*args, **kwargs)
        except (RepresentationLimit, TimeoutError):
            return DLPResult(False, None, "limit", "representation")

    return guarded


@_bounded_check
def _check_material(
    value: object,
    *,
    budgets: TextBudgets,
    publication: bool = False,
    model_egress: bool = False,
    forbidden: tuple[str | ForbiddenValue, ...] = (),
    forbidden_matcher: ForbiddenMatcher | None = None,
    allow_horizontal_tabs: bool = False,
    allow_opaque_code: bool = False,
    code_context: CodeTextContext | None = None,
    sink: TextSink = TextSink.PROSE,
    enabled: bool | None = None,
) -> DLPResult:
    """Check original values independently of proven source roles and sink syntax."""

    normalized = normalize_text(value, allow_horizontal_tabs=allow_horizontal_tabs)
    if normalized is None or not isinstance(sink, TextSink):
        return DLPResult(False, None, "invalid_text", "type_or_control")
    normalized_bytes = normalized.encode("utf-8")
    if (
        len(normalized) > budgets.max_chars
        or len(normalized_bytes) > budgets.max_bytes
        or normalized.count("\n") + 1 > budgets.max_lines
    ):
        detector = (
            "characters"
            if len(normalized) > budgets.max_chars
            else "bytes"
            if len(normalized_bytes) > budgets.max_bytes
            else "lines"
        )
        return DLPResult(False, None, "limit", detector)
    if not (_DLP_ENABLED.get() if enabled is None else enabled):
        return DLPResult(True, normalized, "disabled")
    secrets = (_STORE_SECRETS.get() or environment_secret_values)()
    if (
        isinstance(value, str) and redact_env_secret_values(value, values=secrets) != value
    ) or redact_env_secret_values(normalized, values=secrets) != normalized:
        return DLPResult(False, None, "secret", "normalized")
    credential = (
        code_context.credential_view(normalized)
        if code_context is not None and allow_opaque_code
        else normalized
    )
    semantic = _semantic_secret_text(credential)
    if has_sensitive_material(normalized, credential_view=semantic, values=secrets):
        return DLPResult(False, None, "secret", "normalized")
    compatible = bounded_nfkc(normalized)
    if compatible != normalized and has_sensitive_material(
        compatible, credential_view=bounded_nfkc(semantic), values=secrets
    ):
        return DLPResult(False, None, "secret", "compatible")
    literal = sink != TextSink.PROSE or allow_opaque_code
    display_transform = _literal_normalize if literal else _display_normalize
    source_transform = _literal_normalize if literal else _source_normalize
    interpret_security_views = publication or model_egress
    decoded = _html_decode(normalized) if interpret_security_views else normalized
    decoded_semantic = (
        _semantic_secret_text(_html_decode(semantic)) if interpret_security_views else semantic
    )
    if (
        decoded.replace("\r\n", "\n").replace("\r", "\n").strip().count("\n") + 1
        > budgets.max_lines
    ):
        return DLPResult(False, None, "limit", "lines")
    displayed = display_transform(normalized) if interpret_security_views else normalized
    source = source_transform(normalized) if interpret_security_views else normalized
    views = []
    markup_material: tuple[str, ...] = ()
    joined_destinations: tuple[str, ...] = ()
    if interpret_security_views:
        views.extend(
            (
                ("decoded", decoded, decoded_semantic),
                ("displayed", displayed, display_transform(decoded_semantic)),
                ("source", source, source_transform(decoded_semantic)),
            )
        )
        markup_material, joined_destinations = decoded_markup_material(normalized, decoded)
        for text in markup_material:
            views.append(("decoded_markup", text, _semantic_secret_text(text)))
            compatible_markup = bounded_nfkc(text)
            if compatible_markup != text:
                # Composed decoding/normalization carries no source delimiter
                # proof. It remains an independent complete material view.
                views.append(
                    (
                        "compatible_markup",
                        compatible_markup,
                        _semantic_secret_text(compatible_markup),
                    )
                )
    mermaid = _mermaid_decode(decoded)
    has_mermaid = mermaid != decoded
    if has_mermaid:
        mermaid_original = _html_decode(mermaid)
        mermaid = normalize_text(mermaid_original, allow_horizontal_tabs=allow_horizontal_tabs)
        if mermaid is None:
            return DLPResult(False, None, "invalid_text", "mermaid")
        if mermaid.count("\n") + 1 > budgets.max_lines:
            return DLPResult(False, None, "limit", "lines")
        if redact_env_secret_values(mermaid_original, values=secrets) != mermaid_original:
            return DLPResult(False, None, "secret", "mermaid")
        if interpret_security_views and has_unsafe_controls(mermaid, display=True):
            return DLPResult(False, None, "laundering", "display_control")
        mermaid_semantic = _semantic_secret_text(_html_decode(_mermaid_decode(decoded_semantic)))
        views.append(("mermaid", mermaid, mermaid_semantic))
        if interpret_security_views:
            views.extend(
                (
                    (
                        "mermaid_displayed",
                        display_transform(mermaid),
                        display_transform(mermaid_semantic),
                    ),
                    (
                        "mermaid_source",
                        source_transform(mermaid),
                        source_transform(mermaid_semantic),
                    ),
                )
            )
    security_views = []
    if interpret_security_views and literal:
        literal_views = [("literal", normalized, semantic)]
        if has_mermaid:
            literal_views.append(("literal_mermaid", mermaid, mermaid_semantic))
        for name, candidate, secret_view in literal_views:
            security_views.extend(
                (
                    (
                        name + "_displayed",
                        _display_normalize(candidate),
                        _display_normalize(secret_view),
                    ),
                    (
                        name + "_source",
                        _source_normalize(candidate),
                        _source_normalize(secret_view),
                    ),
                )
            )
    seen_secrets = {(normalized, semantic)}
    for representation, candidate, secret_view in (*views, *security_views):
        if (candidate, secret_view) in seen_secrets:
            continue
        seen_secrets.add((candidate, secret_view))
        if has_sensitive_material(candidate, credential_view=secret_view, values=secrets):
            return DLPResult(False, None, "secret", representation)
    if secrets:
        # A registered value can span the original separators between URLs.
        for candidate in joined_destinations:
            if has_sensitive_material(candidate, values=secrets, known_only=True):
                return DLPResult(False, None, "secret", "decoded_markup")
            compatible_destination = bounded_nfkc(candidate)
            if compatible_destination != candidate and has_sensitive_material(
                compatible_destination, values=secrets, known_only=True
            ):
                return DLPResult(False, None, "secret", "compatible_markup")
    arithmetic_phone = (
        binary_size_phone_view(normalized, prose=sink == TextSink.PROSE and not literal)
        if publication and sink != TextSink.DIAGRAM_LABEL
        else normalized
    )
    seen_pii: set[str] = set()
    for representation, candidate in (
        ("normalized", normalized),
        ("compatible", compatible),
        *((name, text) for name, text, _ in views),
    ):
        if candidate in seen_pii:
            continue
        seen_pii.add(candidate)
        email_transform = (
            bounded_nfkc
            if representation == "compatible"
            else _html_decode
            if representation == "decoded"
            else None
        )
        if contains_email(
            candidate,
            markdown=not literal and (candidate == normalized or email_transform is not None),
            original=normalized if email_transform is not None else None,
            transform=email_transform,
        ):
            return DLPResult(False, None, "pii", f"email:{representation}")
        phone_candidate = candidate
        if representation == "source" and not literal and arithmetic_phone != normalized:
            phone_candidate = _source_normalize(arithmetic_phone)
        if _contains_phone(phone_candidate, publication=publication) or _markup_phone(
            phone_candidate, literal=literal, publication=publication
        ):
            return DLPResult(False, None, "pii", f"phone:{representation}")
    # Secret/email deobfuscation remains independent of literal rendering.
    # Strong contact signals also retain the stricter arbitrary-format sweep.
    for representation, candidate, _secret_view in security_views:
        if contains_email(candidate):
            return DLPResult(False, None, "pii", f"email:{representation}")
        if _explicit_contact_phone(candidate):
            return DLPResult(False, None, "pii", f"phone:{representation}")
    if publication and literal:
        context = code_context if allow_opaque_code and sink != TextSink.DIAGRAM_LABEL else None
        phone_original = context.phone_view(normalized) if context is not None else normalized
        if phone_original == normalized:
            phone_original = arithmetic_phone
        phone_views = (
            (phone_original, _html_decode(_mermaid_decode(_html_decode(phone_original))))
            if has_mermaid
            else (phone_original,)
        )
        for candidate in phone_views:
            for visible in (True, False):
                if _contains_phone(
                    _literal_contact_view(
                        candidate,
                        visible=visible,
                        formatting=not (allow_opaque_code and sink == TextSink.LITERAL_CODE),
                    ),
                    publication=True,
                ):
                    return DLPResult(False, None, "pii", "phone:literal_markup")
    matcher = forbidden_matcher or ForbiddenMatcher.compile(forbidden)
    matcher_reason, source_classes = matcher.match_details(
        normalized, publication_prose=publication and not literal and not model_egress
    )
    if (
        matcher.schema_words
        and publication
        and not literal
        and not model_egress
        and isinstance(value, str)
        and re.match(r"(?:[ \t]*[\r\n])* {4}", value)
    ):
        # Leading whitespace is stripped for delivery. Check the original
        # Markdown too so a first-line code block cannot become ordinary prose.
        if len(value) > budgets.max_chars:
            return DLPResult(False, None, "limit", "characters")
        reason, classes = matcher.match_details(value, publication_prose=True)
        matcher_reason = matcher_reason or reason
        source_classes = tuple(sorted(set(source_classes) | set(classes)))
    for candidate in (*markup_material, *joined_destinations):
        reason, classes = matcher.match_details(candidate)
        matcher_reason = matcher_reason or reason
        source_classes = tuple(sorted(set(source_classes) | set(classes)))
    if has_mermaid:
        mermaid_reason, mermaid_sources = matcher.match_details(mermaid)
        matcher_reason = matcher_reason or mermaid_reason
        source_classes = tuple(sorted(set(source_classes) | set(mermaid_sources)))
    if matcher_reason:
        return DLPResult(False, None, matcher_reason, "forbidden_matcher", source_classes)
    if (
        interpret_security_views
        and not (allow_opaque_code and sink == TextSink.LITERAL_CODE)
        and has_unsafe_controls(decoded, display=True)
    ):
        return DLPResult(False, None, "laundering", "display_control")
    if publication and sink == TextSink.LITERAL_CODE and not allow_opaque_code:
        laundering = (
            "markdown_destination"
            if MARKDOWN_DEST_RE.search(normalized)
            or MARKDOWN_DEST_RE.search(decoded)
            or MARKDOWN_DEST_RE.search(displayed)
            else "html_comment"
            if HTML_COMMENT_RE.search(decoded, timeout=0.05)
            else "html_tag"
            if HTML_TAG_RE.search(decoded, timeout=0.05)
            and not (allow_opaque_code and decoded == normalized)
            else "display_control"
            if has_unsafe_controls(decoded, display=True)
            else None
        )
        if laundering is not None:
            return DLPResult(False, None, "laundering", laundering)
    return DLPResult(True, normalized, "admitted")


@_bounded_check
def check_text(
    value: object,
    *,
    budgets: TextBudgets,
    publication: bool = False,
    model_egress: bool = False,
    forbidden: tuple[str | ForbiddenValue, ...] = (),
    forbidden_matcher: ForbiddenMatcher | None = None,
    allow_horizontal_tabs: bool = False,
    allow_opaque_code: bool = False,
    code_context: CodeTextContext | None = None,
    sink: TextSink = TextSink.PROSE,
    enabled: bool | None = None,
) -> DLPResult:
    """Admit semantic material when enabled and always prepare publication prose."""

    checked = _check_material(
        value,
        budgets=budgets,
        publication=publication,
        model_egress=model_egress,
        forbidden=forbidden,
        forbidden_matcher=forbidden_matcher,
        allow_horizontal_tabs=allow_horizontal_tabs,
        allow_opaque_code=allow_opaque_code,
        code_context=code_context,
        sink=sink,
        enabled=enabled,
    )
    if not checked.admitted or not publication or sink != TextSink.PROSE:
        return checked
    assert checked.text is not None
    try:
        prepared = project_prose(checked.text, budgets)
    except UnsafeDestination:
        return DLPResult(False, None, "laundering", "markdown_destination")
    if prepared != checked.text:
        material = _check_material(
            prepared,
            budgets=budgets,
            publication=True,
            model_egress=model_egress,
            forbidden=forbidden,
            forbidden_matcher=forbidden_matcher,
            allow_horizontal_tabs=allow_horizontal_tabs,
            sink=TextSink.PROSE,
            enabled=enabled,
        )
        if not material.admitted:
            return material
    return DLPResult(True, prepared, checked.reason)
