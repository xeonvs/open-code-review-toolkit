"""Historical disclosure decisions, checked against both roles of a real audit."""

from __future__ import annotations

import time

import pytest

from ocr_toolkit import review_runner
from ocr_toolkit.context.code_text import TextSink
from ocr_toolkit.context.contracts import TextBudgets
from ocr_toolkit.context.dlp import check_text
from ocr_toolkit.dlp_audit import cli, corpus, scanner
from ocr_toolkit.dlp_audit.state import State

BUDGETS = TextBudgets(64_000, 256_000, 4096)

WHEEL = (
    '{ url = "https://packages.example.invalid/files/demo_pkg-2024.2.29-py3-none-any.whl", '
    'hash = "sha256:' + "f" * 64 + '" }'
)
SPECIFIER = '{ name = "demo-pkg", specifier = ">=2026.11.20,<2027" }'
PACKAGE_ROWS = {
    "wheel": WHEEL,
    "source": WHEEL.replace("2024.2.29-py3-none-any.whl", "2026.9.21.13.tar.gz"),
    "constraint": SPECIFIER,
    "types": SPECIFIER.replace("2026.11.20,<2027", "4.26.0.20260518"),
    "dated-types": SPECIFIER.replace("2026.11.20,<2027", "2026.9.29.20261030"),
}

# Expected to be safe in both roles without any source or schema exception.
TECHNICAL = {
    **PACKAGE_ROWS,
    "manifest-requirement": '"demo-pkg>=2026.11.20,<2027",',
    "manifest-types": '"demo-types>=4.26.0.20260518",',
    "byte-limit": "MAX_FILE_BYTES = 128 * 1024",
    "byte-limit-mib": "MAX_TOTAL_BYTES = 384 * 1024 * 1024",
    "loopback-template": 'url = f"http://127.0.0.1:{server.server_port}/v1"',
    "decimal-248": "0.000077",
    "network-248": "10.0.0.0/8",
    "version-248": "Release 1.14.15",
    "reference-251": "API_KEY: ${KEY}",
    "markup-253": "The limit is **0.135**.",
    "timestamp-292": "2024-02-29T04:05:06Z",
    "grouping-314": "60 000.00",
    "calendar-314": "25.10.2026 23:59 UTC",
    "loopback-338": "127.0.0.1:8080",
    "range-358": "2026-02-28…2026-03-01",
    "assignment-358": "size = 16 * 1024 * 1024",
    "prose-427": "The version is wrong.",
}
PROTECTED = {
    "phone": ("+1 202 555 0114", "pii"),
    "rendered": ("contact 202 **555** 0114", "pii"),
    "email": ("person@example.invalid", "pii"),
    "credential": ('password="synthetic-private-value"', "secret"),
}
# The owner approved all of these. Keep their oracle separate from the observed
# pre-fix failures so a new protected example cannot disappear into the total.
DATE_COUNTS = (
    "moved from section 7 2026-01-15.",
    "§7 2026-01-15.",
    "item 12 2026-01-15",
    "8-2026-01-15",
    "2026-01-15 12",
    "on 2026-01-15 3 items",
)
CLEAR_CONTROLS = ("2026-01-15", "§7 on 2026-01-15.", "see §7, 2026-01-15.")


@pytest.mark.parametrize("sink", [TextSink.PROSE, TextSink.LITERAL_CODE])
def test_technical_forms_require_the_complete_role(sink):
    for family in ("manifest-requirement", "manifest-types", "loopback-template"):
        assert check_text(TECHNICAL[family], budgets=BUDGETS, sink=sink).reason == "pii"
    for value in (
        '"phone>=2026.11.20",',
        'Contact: "demo-pkg>=2026.11.20",',
        '"demo-pkg>=2026.2.29",',
        '"demo-pkg>=2026.11.20.555",',
        '"demo-pkg>=2026.11.20',
        "demo-pkg>=2026.11.20",
        '"demo-pkg>=202.555.0114",',
        "MAX_PHONE_BYTES = 128 * 1024",
        "MAX_PHONE_BYTES = 384 * 1024 * 1024",
        "MAX_BYTES = 202 * 1024",
        "MAX_BYTES = 128 * 1025",
        "MAX_BYTES = 128 ** 1024",
        "MAX_BYTES = 128 * 1024 * 512",
        "value = 128 * 1024",
        'f"http://127.0.0.1:{server.phone}"',
        'f"http://127.0.0.1:{server.server_port}22"',
        'f"http://127.0.0.1:{server.server_port"',
        'f"http://192.0.2.1:{server.server_port}"',
        'f"http://127.0.0.1:99999"',
    ):
        assert not check_text(value, budgets=BUDGETS, publication=True, sink=sink).admitted, value


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("IP 192.0.2.1:1`", "IP 192.0.2.1:1&#96;"),
        ("IP 192.0.2.1:65535!", "IP 192.0.2.1:65535&#33;"),
        ("<span>IP 192.0.2.1:1</span>", "&lt;span&gt;IP 192.0.2.1:1&lt;&#47;span&gt;"),
        ("version != 2020.0.0", "version &#33;= 2020.0.0"),
    ],
)
def test_publication_rechecks_projected_technical_values(value, expected):
    result = check_text(value, budgets=BUDGETS, publication=True)
    assert result.admitted and result.text == expected
    assert check_text(result.text, budgets=BUDGETS, publication=True).admitted


def test_publication_rejects_invalid_port_boundaries():
    for unsafe in (
        "IP 192.0.2.1:0&#33;",
        "IP 192.0.2.1:65536&lt;&#47;span&gt;",
        "IP 192.0.2.1:1&lt;&#47;span&gt;123",
        "IP 192.0.2.1:0`",
        "IP 192.0.2.1:65536`",
        "IP 192.0.2.1:1&#96;123",
        "IP 192.0.2.1:1&#97;",
        "Call 192.0.2.1:1`",
        "IP 192.0.2.1:1`; +1 202 555 0114",
    ):
        assert not check_text(unsafe, budgets=BUDGETS, publication=True).admitted, unsafe


@pytest.mark.parametrize("sink", [TextSink.PROSE, TextSink.LITERAL_CODE])
def test_package_versions_require_complete_bounded_publication_evidence(sink):
    for row in PACKAGE_ROWS.values():
        assert not check_text(row, budgets=BUDGETS, sink=sink).admitted
    for unsafe in (
        "2026.11.20",
        "demo-2026.11.20.tar.gz",
        'specifier = ">=2026.11.20"',
        "contact: " + SPECIFIER,
        SPECIFIER.replace("demo-pkg", "phone"),
        SPECIFIER.replace("demo-pkg", "contact-number"),
        SPECIFIER.replace("2026.11.20", "2026.02.29"),
        SPECIFIER.replace("2026.11.20", "2026.11.20.555"),
        SPECIFIER.replace("2026.11.20", "4.26.0.20260229"),
        SPECIFIER.replace("2026.11.20", "2026.11.20.20251120"),
        SPECIFIER.replace("2026.11.20", "202.555.0114"),
        SPECIFIER.replace("2026.11.20", "+2026.11.20"),
        WHEEL.replace("2024.2.29", "2025.02.29"),
        WHEEL.replace("demo_pkg", "contact"),
        WHEEL.replace(".whl", ".txt"),
        WHEEL.replace(".whl", ".whl?phone=202.555.0114"),
        WHEEL.replace("f" * 64, "f" * 63),
        WHEEL.replace(" }", ", "),
        WHEEL.replace("2024.2.29", "2024.02.29.555.0114"),
        WHEEL.replace("https://", "https://user@"),
    ):
        assert not check_text(unsafe, budgets=BUDGETS, publication=True, sink=sink).admitted, unsafe


def test_dated_package_rows_keep_full_lock_metadata_and_line_bounds():
    item = WHEEL.removesuffix(" }") + ', size = 1234, upload-time = "2024-03-01T10:00:00.123Z" },'
    for sink in (TextSink.PROSE, TextSink.LITERAL_CODE):
        assert check_text(item, budgets=BUDGETS, publication=True, sink=sink).admitted
        assert not check_text(
            item.replace("/files/", "/" + "a" * 600 + "/"),
            budgets=BUDGETS,
            publication=True,
            sink=sink,
        ).admitted
        assert not check_text(
            item,
            budgets=BUDGETS,
            publication=True,
            sink=sink,
            forbidden=("demo_pkg-2024.2.29-py3-none-any.whl",),
        ).admitted


@pytest.mark.parametrize("sink", [TextSink.PROSE, TextSink.LITERAL_CODE])
@pytest.mark.parametrize("value", DATE_COUNTS)
def test_short_count_day_is_publication_only(value, sink):
    assert check_text(value, budgets=BUDGETS, publication=True, sink=sink).admitted
    assert not check_text(value, budgets=BUDGETS, sink=sink).admitted
    for protected, reason in PROTECTED.values():
        for text in (f"{value}; {protected}", f"{protected}; {value}"):
            result = check_text(text, budgets=BUDGETS, publication=True, sink=sink)
            assert not result.admitted and result.reason == reason


@pytest.mark.parametrize("value", DATE_COUNTS)
def test_date_count_publication_keeps_exact_comment(value):
    projected, publication, filtered = review_runner._publication_projection(
        {"status": "success", "comments": [{"content": value}], "warnings": []},
        forbidden=(),
        allowed_tools=frozenset(),
    )
    assert projected["comments"] == [{"content": value}]
    assert not filtered and publication["state"] == "passed"


@pytest.mark.parametrize("family", TECHNICAL)
@pytest.mark.parametrize("sink", [TextSink.PROSE, TextSink.LITERAL_CODE])
def test_technical_forms_never_hide_adjacent_material(family, sink):
    value = TECHNICAL[family]
    assert check_text(value, budgets=BUDGETS, publication=True, sink=sink).admitted
    for material, reason in PROTECTED.values():
        # The symbolic reference qualifies only as a complete field. In a
        # compound value its credential check wins before contact detection.
        expected = "secret" if family == "reference-251" else reason
        for combined in (f"{material}; {value}", f"{value}; {material}"):
            decision = check_text(combined, budgets=BUDGETS, publication=True, sink=sink)
            assert not decision.admitted and decision.reason == expected, (family, combined)


@pytest.mark.parametrize("family", TECHNICAL)
def test_projection_keeps_independent_sibling_and_usage(family):
    safe = TECHNICAL[family]
    projected, publication, filtered = review_runner._publication_projection(
        {
            "status": "success",
            "comments": [
                {"content": safe},
                {"content": f"{safe}; {PROTECTED['phone'][0]}"},
            ],
            "warnings": [],
            "usage": {"input_tokens": 17, "output_tokens": 3},
        },
        forbidden=(),
        allowed_tools=frozenset(),
    )
    assert filtered and publication["omitted"]["comments"] == 1
    expected = "secret" if family == "reference-251" else "pii"
    assert publication["reason_counts"][expected] == 1
    assert projected["comments"] == [{"content": safe}]
    assert projected["usage"]["input_tokens"] == 17


def test_historical_roles_through_real_audit(tmp_path):
    # Prose cannot borrow code authority. A local Markdown destination has
    # different semantics in literal code, where it is never a rendered link.
    roles = {
        **dict.fromkeys(TECHNICAL.values(), (None, None)),
        "[§8](../file.md#8-замер-2026-11-30)": (None, "pii"),  # #358
        **{value: (reason, reason) for value, reason in PROTECTED.values()},
    }
    with State(tmp_path.resolve() / "audit", create=True) as state:
        identity = corpus.capture(
            state, snippet="\n".join(roles).encode(), deadline=time.monotonic() + 30
        )
        _, run = scanner.scan(state, identity, deadline=time.monotonic() + 30)
        assert run["complete"] and run["units"] == len(roles) + 1
        hits = {(hit["unit"], hit["role"]): hit["reason"] for hit in run["hits"]}
        assert (0, "text") in hits and (0, "existing_code") in hits
        for line, (value, expected) in enumerate(roles.items(), 1):
            assert (hits.get((line, "text")), hits.get((line, "existing_code"))) == expected, value
        corpus.cleanup(state, identity)


def test_date_count_audit_separates_known_false_blocks_from_lost_protection(tmp_path):
    lines = (*DATE_COUNTS, *CLEAR_CONTROLS, PROTECTED["phone"][0])
    with State(tmp_path.resolve() / "audit", create=True) as state:
        identity = corpus.capture(
            state, snippet="\n".join(lines).encode(), deadline=time.monotonic() + 30
        )
        before, run = scanner.scan(state, identity, deadline=time.monotonic() + 30)
        assert run["complete"] and run["units"] == len(lines) + 1
        protected = {0, len(lines)}
        roles = ("text", "existing_code")
        rejected = {(hit["unit"], hit["role"]) for hit in run["hits"]}
        required = {(unit, role) for unit in protected for role in roles}
        assert required <= rejected
        false_blocks = rejected - required
        assert not false_blocks
        ids = [hit["id"] for hit in run["hits"]]
        assert cli.annotate(state, before, ids, "expected-protection") == len(required)
        after, _ = scanner.scan(state, identity, deadline=time.monotonic() + 30)
        status, comparison = cli.compare(state, before, after)
        assert status == 0 and not any(comparison.values())
        corpus.cleanup(state, identity)


@pytest.mark.parametrize(
    ("source", "unit"),
    [
        ("def parse(parts, index=0, start=0, end=1):\n    token = parts[index]\n", 2),
        ("token => FetchAsync(id, token),", 1),
    ],
    ids=["parser-282", "lambda-337"],
)
def test_audit_admits_verified_identifier_only_in_its_source_role(tmp_path, source, unit):
    with State(tmp_path.resolve() / "audit", create=True) as state:
        identity = corpus.capture(state, snippet=source.encode(), deadline=time.monotonic() + 30)
        _, run = scanner.scan(state, identity, deadline=time.monotonic() + 30)
        assert run["complete"]
        assert [(h["role"], h["reason"]) for h in run["hits"] if h["unit"] == unit] == [
            ("text", "secret")
        ]
        corpus.cleanup(state, identity)
