"""Bounded phone candidates and complete technical-number interpretation."""

from __future__ import annotations

import ipaddress
import re
import unicodedata
import uuid
from decimal import Decimal

import regex

from ocr_toolkit.context.dlp.contact_labels import _contact_context, _explicit_context
from ocr_toolkit.context.dlp.datetimes import (
    CALENDAR_DAY_PATTERN,
    _word_part,
    calendar_day,
    complete_count_day,
    complete_date_range,
    complete_datetime,
)
from ocr_toolkit.context.dlp.decoding import _technical_decode, bounded_nfkc

_DIGIT_MARKS = regex.compile(r"(?<=\p{Nd})\p{M}+")
_ESCAPED_PUNCTUATION = re.compile(r"\\([\\`*{}\[\]()#+\-.!_>~|])")


def phone_markup_view(value: str, *, formatting: bool = True) -> str:
    """Preserve separators when removing decoration instead of joining an ID."""

    value = bounded_nfkc(value)
    value = _ESCAPED_PUNCTUATION.sub(r"\1", value)
    if formatting:
        # CommonMark does not activate intra-word underscores. Treating numeric
        # separators as emphasis invents contacts such as 1_000_000.
        value = re.sub(r"[`*~]|(?<!\w)_|_(?!\w)", " ", value)
    return _DIGIT_MARKS.sub(" ", value, timeout=0.05)


PHONE_RE = re.compile(
    rf"(?<!\w)(?:\+?{CALENDAR_DAY_PATTERN}(?=[Tt]\d{{2}}:)|"
    r"(?:\+?\d[\d .()/-]{5,62}\d)(?!\w))"
)
MIN_PHONE_DIGITS = 7


def _phone_shape(value: str, match: re.Match[str]) -> bool:
    """Keep legacy long six-digit layouts and recognize short national phones."""

    if match[0].startswith("+") or _explicit_context(value, match.start()):
        return True
    digits = sum(c.isdecimal() for c in match[0])
    return digits >= MIN_PHONE_DIGITS or (digits >= 6 and len(match[0]) >= 9)


_NETWORK_TOKEN_CHARS = frozenset("0123456789abcdefABCDEF:./")


_NETWORK_LABEL_RE = re.compile(
    r"(?i)(?<![\w:])(?:ip(?:v[46])?|cidr|subnet|address|host|listen|allow|network|prefix):$"
)
_IP_CONTEXT = re.compile(
    r"(?i)(?:\b|_)(?:ipv4|ip|cidr|subnet|address|host|loginhost|listen|allow|network)\b[ \t:=\x22\x27]*\Z"
)
_BARE_TECHNICAL_NETWORKS = tuple(
    ipaddress.IPv4Network(cidr)
    # Private, loopback and documentation-only IPv4 ranges.
    for cidr in (
        "10.0.0.0/8",
        "172.16.0.0/12",
        "192.168.0.0/16",
        "127.0.0.0/8",
        "192.0.2.0/24",
        "198.51.100.0/24",
        "203.0.113.0/24",
    )
)


_TECHNICAL_SEPARATOR = r"(?:[ \t]+|[ \t]*(?:[<>]=?|[=!]=|=|[≤≥≠])[ \t]*)"

_MEASUREMENT_TAG = re.compile(r"(?<!\S)\[[ \t]{0,8}([A-Za-z0-9_-]{1,24})[ \t]{0,8}\][ \t]{1,8}\Z")
_ELAPSED_INTERVAL = re.compile(
    r"(?P<start>[0-9]{1,7}\.[0-9]{1,6})[ \t]{0,4}-[ \t]{0,4}(?P<end>[0-9]{1,7}\.[0-9]{1,6})"
)
_TIME_UNIT = r"(?:ns|us|µs|μs|ms|s|secs?|min|h)"
_MEASUREMENT_VALUE = r"[0-9]{1,12}(?:\.[0-9]{1,6})?"
_MEASUREMENT_UNIT = rf"(?:[KMGT]?(?:i?B|bytes?|bits?)(?:/(?:s|sec))?|{_TIME_UNIT}|[kMG]?Hz)"
_MEASUREMENT_COLUMNS = re.compile(
    rf"[ \t]{{1,8}}{_TIME_UNIT}(?:[ \t]{{1,8}}{_MEASUREMENT_VALUE}"
    rf"[ \t]{{0,8}}{_MEASUREMENT_UNIT}){{2}}(?=\s|$)",
    re.I | re.ASCII,
)


def _measurement_interval(value: str, match: re.Match[str]) -> bool:
    """Keep a closed elapsed interval with two independently typed quantities."""
    interval = _ELAPSED_INTERVAL.fullmatch(match[0])
    if interval is None:
        return False
    tag = _MEASUREMENT_TAG.search(value, max(0, match.start() - 48), match.start())
    if tag and (_contact_context(tag[1]) or _explicit_context(value, tag.start())):
        return False
    return bool(
        Decimal(interval["end"]) > Decimal(interval["start"])
        and _MEASUREMENT_COLUMNS.match(value, match.end(), match.end() + 128)
    )


VERSION_CONTEXT_RE = re.compile(
    rf"(?i)\b(?:version|release|build|pin){_TECHNICAL_SEPARATOR}(?:v)?$"
)


_VERSION = r"(?:0|[1-9][0-9]{0,2})(?:\.(?:0|[1-9][0-9]{0,2})){1,3}"
_DATE = r"[0-9]{4}-[0-9]{2}-[0-9]{2}"
_TECHNICAL_BLOCK = re.compile(
    rf"(?<![\w.])(?:"
    rf"(?P<uuid>[0-9a-f]{{8}}-(?:[0-9a-f]{{4}}-){{3}}[0-9a-f]{{12}})|"
    rf"(?P<version_date>{_VERSION}[ \t]+[-\u2013\u2014][ \t]+(?P<release_date>{_DATE}))|"
    rf"(?P<versions>{_VERSION}(?:/|-|\.\.\.){_VERSION})|"
    r"(?P<iteration>for[ \t]+[A-Za-z_][A-Za-z0-9_]{0,63}[ \t]+in[ \t]+"
    r"[0-9](?:[ \t]+[0-9]){1,31}[ \t]*;[ \t]*do)|"
    rf"(?P<date>{CALENDAR_DAY_PATTERN})"
    rf")(?!\w)",
    re.IGNORECASE,
)


def _complete_technical_block(value: str, start: int, end: int) -> bool:
    """Require complete bounded typed syntax around the whole phone candidate."""

    left, right = max(0, start - 128), min(len(value), end + 128)
    for block in _TECHNICAL_BLOCK.finditer(value[left:right]):
        if not left + block.start() <= start <= end <= left + block.end():
            continue
        try:
            if block["uuid"]:
                uuid.UUID(block["uuid"])
            elif block["date"] or block["release_date"]:
                calendar_day(block["date"] or block["release_date"])
            elif block["iteration"]:
                return True
            else:
                versions = re.split(r"/|-|\.\.\.", block["versions"])
                # Each side is a short dotted version, not a whole phone.
                if any(sum(c.isdecimal() for c in part) >= MIN_PHONE_DIGITS for part in versions):
                    continue
            return True
        except ValueError:
            continue
    return False


def _contains_phone(value: str, *, publication: bool = False) -> bool:
    """Recognize formatted phone-like values without classifying bare identifiers."""

    return any(
        (
            match.group(0).startswith("+")
            or _explicit_context(value, match.start())
            or any(separator in match.group(0) for separator in " .()/-")
        )
        and _phone_shape(value, match)
        and not _technical_number(value, match, publication=publication)
        for match in PHONE_RE.finditer(value)
    )


def _network_number(value: str, start: int, end: int) -> bool:
    """Parse a complete bounded network, not a phone-regex-sized fragment."""

    candidate_start = start
    while start and end - start < 64 and value[start - 1] in _NETWORK_TOKEN_CHARS:
        start -= 1
    label_separator = False
    # Only a recognized delimited label may precede the complete network.
    # A lone hextet such as ffff: must not grant an IPv4-tail exception.
    colon = value.find(":", start, candidate_start)
    if colon >= 0 and _NETWORK_LABEL_RE.search(value[max(0, colon - 16) : colon + 1]):
        start = colon + 1
        label_separator = True
    while end < len(value) and end - start < 64 and value[end] in _NETWORK_TOKEN_CHARS:
        end += 1
    contact_prefix = value[max(0, start - 25) : start].rstrip(": \t")
    if _contact_context(contact_prefix):
        return False
    left = value[start - 1] if start and not label_separator else ""
    for neighbor in (left, value[end : end + 1]):
        if neighbor and (neighbor.isalnum() or neighbor in "_:./%-"):
            return False
    token = value[start:end]
    if "/" not in token:
        return False
    if token.endswith("."):
        # Remove one prose period; dotted/word continuations still fail parsing.
        token = token[:-1]
    try:
        ipaddress.ip_network(token, strict=False)
    except ValueError:
        return False
    return True


def _decoded_network_number(before: str, candidate: str, after: str) -> bool:
    """Bind an encoded fragment to its complete parsed network, not another value."""

    # A 64-character token and contact prefix fit here even with decimal escapes.
    raw_before, raw_after = before[-1024:], after[:1024]
    if not any(marker in raw_before or marker in raw_after for marker in ("#", "&")):
        return False
    decoded_before = _technical_decode(raw_before)
    decoded_after = _technical_decode(raw_after)
    if decoded_before == raw_before and decoded_after == raw_after:
        return False
    start = len(decoded_before)
    return _network_number(
        decoded_before + candidate + decoded_after, start, start + len(candidate)
    )


_DECIMAL_TOKEN = re.compile(r"(?<![\w.])(?:\d{1,3}(?: \d{3})+|\d+)\.\d+")


def _decimal_partition(value: str, start: int, end: int) -> bool:
    """Cover complete decimals independently, never join adjacent numeric spans."""

    cursor = start
    found = False
    for token in _DECIMAL_TOKEN.finditer(value, max(0, start - 64), min(len(value), end + 64)):
        if token.end() <= start or token.start() >= end:
            continue
        # Validate real neighbors beyond the bounded search window. A prefix
        # match or a network/timestamp fragment does not prove a complete token.
        left = value[token.start() - 1] if token.start() else ""
        tail = value[token.end() : token.end() + 2]
        right = tail[:1]
        if (left and (_word_part(left) or left in "_.:/+")) or (
            right and (_word_part(right) or right in "_:/+-")
        ):
            continue
        if right == "." and len(tail) > 1 and (_word_part(tail[1]) or tail[1] in "_.:/+-"):
            continue
        if any(char not in " ()" for char in value[cursor : max(cursor, token.start())]):
            return False
        cursor = min(end, token.end())
        found = True
        if cursor == end:
            return True
    return found and all(char in " ()" for char in value[cursor:end])


_PACKAGE_VERSION = re.compile(
    r"(?:(?P<year>20[0-9]{2})\.(?P<month>[0-9]{1,2})\.(?P<day>[0-9]{1,2})"
    r"(?:\.(?:[0-9]{1,2}|(?P<build>20[0-9]{6})))?"
    r"|(?:[0-9]{1,2}\.){3}(?P<stamp>20[0-9]{6}))"
)
_PACKAGE_NAME = r"(?P<name>[a-z][a-z0-9_-]{0,62}[a-z0-9])"
_SPECIFIER_PREFIX = re.compile(
    rf'\{{ *name *= *"{_PACKAGE_NAME}", *specifier *= *">=\Z', re.ASCII | re.I
)
_SPECIFIER_END = re.compile(r'(?:,<20[0-9]{2})?" *\}')
_REQUIREMENT_PREFIX = re.compile(rf'^[ \t]{{0,32}}"{_PACKAGE_NAME}>=\Z', re.ASCII | re.I | re.M)
_REQUIREMENT_END = re.compile(r'(?:,<20[0-9]{2})?",?[ \t]{0,32}$', re.M)
_ARTIFACT_PREFIX = re.compile(
    rf'\{{ *url *= *"https://[a-z0-9.-]{{1,128}}/[a-z0-9_./-]{{1,256}}/{_PACKAGE_NAME}-\Z',
    re.ASCII | re.I,
)
_ARTIFACT_END = re.compile(
    r"(?:\.tar\.gz|-[a-z][a-z0-9_.]{0,31}-[a-z0-9_.]{1,32}-[a-z0-9_.]{1,128}\.whl)"
    r'", *hash *= *"sha256:[0-9a-f]{64}"'
    r'(?:, *size *= *[0-9]{1,12}, *upload-time *= *"20[0-9]{2}-[0-9]{2}-[0-9]{2}'
    r't[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,9})?z")? *\}',
    re.ASCII | re.I,
)


def _package_version(value: str, match: re.Match[str]) -> bool:
    """Bind the whole candidate to a dated package constraint or hashed distribution."""
    version = _PACKAGE_VERSION.fullmatch(match[0])
    if not version:
        return False
    try:
        if stamp := version["stamp"]:
            calendar_day(stamp)
        else:
            day = calendar_day(f"{version['year']}-{version['month']:0>2}-{version['day']:0>2}")
            if version["build"] and calendar_day(version["build"]) < day:
                return False
    except ValueError:
        return False
    for prefix, suffix in (
        (_SPECIFIER_PREFIX, _SPECIFIER_END),
        (_REQUIREMENT_PREFIX, _REQUIREMENT_END),
        (_ARTIFACT_PREFIX, _ARTIFACT_END),
    ):
        if not suffix.match(value, match.end(), match.end() + 384):
            continue
        entry = prefix.search(value, max(0, match.start() - 512), match.start())
        if (
            entry
            and not _explicit_context(value, entry.start())
            and not any(_contact_context(part) for part in re.split("[-_]", entry["name"]))
        ):
            return True
    return False


def _technical_number(value: str, match: re.Match[str], *, publication: bool = False) -> bool:
    """Exclude only bounded, parsed technical syntax from phone candidates."""

    candidate = match.group(0)
    if (
        candidate.startswith("+")
        or candidate != candidate.strip()
        or _explicit_context(value, match.start())
    ):
        return False
    if (
        complete_datetime(value, *match.span())
        or (
            publication
            and (
                complete_date_range(value, *match.span())
                or complete_count_day(value, *match.span())
                or _package_version(value, match)
                or _measurement_interval(value, match)
            )
        )
        or _complete_technical_block(value, *match.span())
    ):
        return True
    # All contextual grammars below are bounded. Do not copy the complete
    # document per candidate when a file contains many valid technical tokens.
    before = value[max(0, match.start() - 1024) : match.start()]
    after = value[match.end() : match.end() + 1024]
    if _contact_context(before[-64:]):
        return False
    network = "/" in candidate or re.match(r"/[+-]?[0-9]", after) is not None
    if network and _network_number(value, *match.span()):
        return True
    if _decoded_network_number(before, candidate, after):
        return True
    if network:
        return False
    if _decimal_partition(value, *match.span()):
        return True
    try:
        address = ipaddress.IPv4Address(candidate)
    except ValueError:
        pass
    else:
        authority = before.lower().endswith(("http://", "https://"))
        labeled = _IP_CONTEXT.search(before[-96:]) is not None
        if not labeled and before.endswith("`") and after.startswith("`"):
            # One matched inline-code span immediately after the network label.
            labeled = (
                not before.endswith("``")
                and not after.startswith("``")
                and bool(_IP_CONTEXT.search(before[-96:-1]))
            )
        if not labeled:
            # A simple YAML binding may put its scalar on the next indented line.
            key_line, newline, indent = before.rpartition("\n")
            if newline and indent and not indent.strip(" "):
                line = key_line.rsplit("\n", 1)[-1].removesuffix("\r")
                key = line.lstrip(" ")
                labeled = len(indent) > len(line) - len(key) and bool(
                    _NETWORK_LABEL_RE.fullmatch(key.rstrip(" "))
                )
        if after.startswith("/") and not (authority or labeled):
            return False
        if before.endswith((".", "/", "-")) and not authority:
            return False
        if before.endswith(":") and not _NETWORK_LABEL_RE.search(before):
            return False
        if re.match(r"(?:\.[.\w-]|[/-]\d)", after):
            return False
        if after.startswith(":"):
            if (
                publication
                and authority
                and candidate == "127.0.0.1"
                and re.match(
                    r""":\{[a-zA-Z][a-zA-Z0-9_]{0,62}\.server_?port\}(?=[/?#"'\s]|$)""", after
                )
            ):
                return True
            # Recheck the renderer's terminal punctuation and literal closing
            # tags without treating arbitrary entities as port delimiters.
            if publication and match.end() + len(after) == len(value):
                projected = re.fullmatch(
                    r":([0-9]{1,5})(?:&#(?:96|33);|&lt;&#47;[A-Za-z][A-Za-z0-9]{0,30}&gt;)",
                    after,
                )
                if projected:
                    return 1 <= int(projected[1]) <= 65535
            # Accept URL delimiters or a prose ending after the complete port.
            port = re.match(r""":([0-9]{1,5})(?=[/#?]|[.,;!]?(?:$|[\s*"'<>\x60)\]}]))""", after)
            return bool(port and 1 <= int(port[1]) <= 65535)
        return (
            authority or labeled or any(address in network for network in _BARE_TECHNICAL_NETWORKS)
        )
    if before.endswith((".", "/", "-")) or re.match(r"(?:[./-]\d)", after):
        return False
    # Only the bounded technical prefix is decoded/normalized: other representations and
    # the complete unit still pass all secret, contact and laundering checks.
    technical_prefix = unicodedata.normalize("NFKC", _technical_decode(before[-64:]))
    if (
        VERSION_CONTEXT_RE.search(technical_prefix.rstrip("'\""))
        and len(candidate) <= 64
        and re.fullmatch(r"[0-9]+(?:\.[0-9]+){2,7}", candidate)
    ):
        return True
    return False


def _explicit_contact_phone(value: str) -> bool:
    """Preserve explicit contact priority in verified literal-code sinks."""
    for match in PHONE_RE.finditer(value):
        candidate = match.group(0)
        if (
            candidate.startswith("+") or _explicit_context(value, match.start())
        ) and not _technical_number(value, match):
            return True
    return False
