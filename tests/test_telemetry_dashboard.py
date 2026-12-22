"""Read the same synthetic snapshot as the installed offline dashboard."""

import json
from pathlib import Path
from runpy import run_path

import pytest

from ocr_toolkit.telemetry.collection.discussions import MAX_NOTES
from ocr_toolkit.telemetry.presentation import build_report
from ocr_toolkit.telemetry.presentation.markup import ReportMarkup
from ocr_toolkit.telemetry.presentation.overview import _preview, _time
from ocr_toolkit.telemetry.snapshot import TelemetryError, read_document


@pytest.fixture(scope="module")
def demo_bytes():
    script = Path(__file__).resolve().parents[1] / "scripts" / "telemetry_demo.py"
    return json.dumps(run_path(str(script))["snapshot"]()).encode()


def _read(source):
    return read_document(json.dumps(source).encode())


@pytest.mark.parametrize(
    "bad",
    [
        {"body": "<script>private</script>"},
        {"positive": True},
        {"applied": -1},
        {"severity": []},
        {"category": "raw"},
        {"resolved": 1},
        {"created_at": "yesterday"},
        {"proposals": 2, "proposals_known": 1, "applied": 2},
        {"proposals": 2, "proposals_known": 0, "applied": 0},
        {"proposals": 2, "proposals_known": False, "applied": None},
    ],
)
def test_untrusted_finding_history_is_rejected(demo_bytes, bad):
    source = json.loads(demo_bytes)
    note = next(r["findings"][0] for r in source["records"] if r.get("findings"))
    note.update(bad)
    with pytest.raises(TelemetryError) as error:
        _read(source)
    assert "private" not in str(error.value)


def test_missing_review_identity_can_render_but_cannot_reach_refresh(
    demo_bytes, tmp_path, monkeypatch, capsys
):
    from ocr_toolkit.telemetry import cli
    from tests.test_telemetry_state import _run_cli

    source = json.loads(demo_bytes)
    row = next(r for r in source["records"] if r["reviews"])
    del row["reviews"][0]["source_note_id"]
    previous = _read(source)
    assert build_report(previous, anonymize=False, costs=False, lang="en")[0]
    root = tmp_path.resolve() / "private"
    root.mkdir(mode=0o700)
    snapshot = root / cli.SNAPSHOT
    raw = json.dumps(source).encode()
    snapshot.write_bytes(raw)
    snapshot.chmod(0o600)
    monkeypatch.setattr(
        "ocr_toolkit.telemetry.checkpoint.Checkpoint", lambda *_: pytest.fail("unexpected refresh")
    )
    assert _run_cli(root, "collect", "--update") == 2
    assert "lacks review note IDs" in capsys.readouterr().err
    assert list(root.iterdir()) == [snapshot] and snapshot.read_bytes() == raw


def test_validate_identity_limit_and_partial_proposals(demo_bytes):
    source = json.loads(demo_bytes)
    row = next(r for r in source["records"] if r.get("findings"))
    note = row["findings"][0]
    note.update(proposals=2, proposals_known=1, applied=1)
    assert _read(source) == source
    note.update(proposals_known=0, applied=None)
    assert _read(source) == source
    row["analyses"] = [note]
    with pytest.raises(TelemetryError, match="Duplicate"):
        _read(source)
    row["analyses"] = [None] * (MAX_NOTES + 1)
    with pytest.raises(TelemetryError, match="list"):
        _read(source)


@pytest.mark.parametrize(
    "bad",
    [
        {"reason": "raw"},
        {"updated_at": "1990-01-01T00:00:00Z"},
        {"tokens": False},
        {"outcome": {}},
        {"text": "private"},
    ],
)
def test_untrusted_analysis_history_is_rejected(demo_bytes, bad):
    source = json.loads(demo_bytes)
    note = next(r["analyses"][0] for r in source["records"] if r.get("analyses"))
    note.update(bad)
    with pytest.raises(TelemetryError, match="observation"):
        _read(source)


@pytest.mark.parametrize("language", ["en", "ru"])
def test_summary_matches_aggregate_without_technical_jargon(demo_bytes, language):
    ui = ReportMarkup(language, anonymize=False)
    html, report = build_report(
        read_document(demo_bytes), anonymize=False, costs=True, lang=language
    )
    summary = html.split('<section id="overview"', 1)[1].split("</section>", 1)[0]
    assert ui.label("brief_directions") in summary
    assert "P90" not in summary and "P50" not in summary
    for phase in ("before", "after"):
        assert ui.value(report["adoption"]["effect"][phase]) in summary
    assert ui.label("brief_unlinked") in summary
    assert ui.label("team_category_outcomes") in html
    assert ui.label("res_proposals_known") in html
    assert ui.label("ops_analysis_interrupted") in html
    assert html.count("<section id=") == 4


@pytest.mark.parametrize("size", [0, 1])
def test_legacy_or_empty_snapshot_has_no_invented_outcomes(demo_bytes, size):
    source = json.loads(demo_bytes)
    source["records"] = source["records"][:size]
    for row in source["records"]:
        for key in ("findings", "analyses"):
            row.pop(key, None)
            row["completeness"].pop(key, None)
    html, report = build_report(_read(source), anonymize=True, costs=False, lang="en")
    ui = ReportMarkup("en", anonymize=True)
    assert ui.label("brief_insufficient_history" if size else "brief_empty") in html
    assert ui.label("brief_no_edits") in html
    assert "cost" not in report["quality"] and ui.label("brief_cost") not in html
    assert "gitlab.example.test" not in html and "example/" not in html
    assert "data-assess-sample" not in html
    assert report["quality"]["proposal_application"]["value"] is None


def test_summary_rounding_and_extra_projects_remain_visible():
    ui = ReportMarkup("en", anonymize=True)
    assert ui.money(0.001) == "&lt; $0.01"
    assert ui.money(None) == _time(ui, None) == "—"
    assert _time(ui, 12) == ui.label("brief_mins")
    assert _time(ui, 86400) == "1 " + ui.label("unit_days")
    rendered = _preview(ui, [str(i) for i in range(9)])
    assert rendered.startswith("012345<details>") and "678</details>" in rendered
    assert rendered.count(ui.label("brief_extra").format(n=3)) == 2


def test_outcome_labels_cover_the_published_review_contract():
    from ocr_toolkit.telemetry.metrics.delivery import OUTCOMES
    from ocr_toolkit.telemetry.publications.analysis import ANALYSIS_OUTCOMES

    keys = OUTCOMES | {"priced_successful_results", "missing_published_note"}
    keys |= {"ops_analysis_" + status for status in ANALYSIS_OUTCOMES}
    for lang in ("en", "ru"):
        assert not keys.difference(ReportMarkup(lang, anonymize=True).labels)


@pytest.mark.parametrize("identities", [[89, 89], [0], [False], [-1], [2**63], [None], [[]]])
def test_review_identities_are_unique_and_bounded(demo_bytes, identities):
    source = json.loads(demo_bytes)
    source["records"][0]["reviews"] = [{"source_note_id": value} for value in identities]
    with pytest.raises(TelemetryError, match="Duplicate" if len(identities) > 1 else "identity"):
        _read(source)


@pytest.mark.parametrize(
    ("lang", "count", "amount"),
    [("en", "1,000", "$1,234.50"), ("ru", "1\u202f000", "$1\u202f234,50")],
)
def test_localized_table_keys_keep_numeric_order_without_reinterpreting_text(lang, count, amount):
    ui = ReportMarkup(lang, anonymize=False)
    cells = [ui.scalar(n) for n in (2, 999, 1000, -1000, 1000000, 2.001)]
    cells.extend([ui.money(1234.5), ui.money(0.001), ui.scalar(None), ui.scalar(count)])
    table = ui.table(["value"], [[v] for v in cells])
    assert f'<td><span data-sort="1000">{count}</span></td>' in table
    assert f'<td><span data-sort="1234.5">{amount}</span></td>' in table
    for raw in ("-1000", "1000000", "0.001", "2.001"):
        assert f'data-sort="{raw}"' in table
    assert f"<td>{count}</td>" in table and "<td>—</td>" in table
    assert ui.cell(ui.scalar(1000) + " / 2000") == f"<td>{count} / 2000</td>"
