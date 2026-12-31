"""Public reuse boundaries, including the complete excluded inventory."""

import hashlib
import json

import pytest

from ocr_toolkit import local_reuse_session as reuse_session
from ocr_toolkit.local_reuse_files import FileReuseHistory
from ocr_toolkit.local_reuse_state import ReuseError, identity_key
from ocr_toolkit.review_controls import InvalidReviewLimit, ReviewLimits, resolve_review_limits
from tests.test_local_reuse_session import _review_preview


def inventory(rows, selected):
    return _review_preview({f"module{i}.py": i < selected for i in range(rows)})


@pytest.mark.parametrize("rows", [255, 256, 257, 400, 511, 512])
def test_mixed_preview_and_authenticated_readback(tmp_path, rows):
    raw = inventory(rows, 200)
    full = reuse_session._preview(raw, extended_paths=True)
    assert len(full) == rows
    assert sum(row.selected for row in full.values()) == 200
    private = tmp_path / "private"
    private.mkdir(mode=0o700)
    slot = private / "slot.json"
    key = identity_key(slot)
    state = FileReuseHistory.load(slot, key, "a" * 64)
    state.counts = {hashlib.sha256(path.encode()).hexdigest(): "f" * 64 for path in full}
    state.keys = {
        path: hashlib.sha256(path.encode()).hexdigest()
        for path, row in full.items()
        if row.selected
    }
    state.persist(dict.fromkeys(state.keys, ("a" * 40, "12345678-0000-0000-0000-123456789abc")))
    restored = FileReuseHistory.load(slot, key, state.scope)
    assert restored.prior_counts == state.counts
    assert len(restored.known) == 200


@pytest.mark.parametrize("selected", [255, 256, 257, 511, 512])
def test_selected_capacity_is_independent(selected):
    assert len(reuse_session._preview(inventory(512, selected))) == 512


@pytest.mark.parametrize(("rows", "selected"), [(513, 513), (513, 1)])
def test_over_capacity_is_refused(rows, selected):
    with pytest.raises(ReuseError):
        reuse_session._preview(inventory(rows, selected))


def test_large_preview_still_checks_excluded_rows():
    parsed = json.loads(inventory(400, 200))
    parsed["files"][-1]["path"] = parsed["files"][0]["path"]
    with pytest.raises(ReuseError):
        reuse_session._preview(json.dumps(parsed).encode())


def test_full_capacity_round_trip_and_refusal_before_invalidation(tmp_path, monkeypatch):
    from ocr_toolkit import local_reuse_files
    from ocr_toolkit.reporting.reuse_decision import ReuseRefused

    slot = tmp_path / "slot.json"
    key = identity_key(slot)
    state = FileReuseHistory.load(slot, key, "a" * 64)
    state.keys = {f"m{i}": hashlib.sha256(str(i).encode()).hexdigest() for i in range(512)}
    state.counts = dict.fromkeys(state.keys.values(), "c" * 64)
    state.preview = "b" * 64
    state.begin(set())
    state.persist(
        dict.fromkeys(state.keys, ("a" * 40, "12345678-0000-0000-0000-123456789abc")),
        checkpoint_digest="d" * 64,
    )
    saved = state.path.read_bytes()
    # Each retained identity has a path digest for invalidation across ranges.
    assert len(saved) < 150_000 + 512 * 134
    assert len(FileReuseHistory.load(slot, key, state.scope).known) == 512
    monkeypatch.setattr(local_reuse_files, "MAX_STATE_BYTES", len(saved) - 1)
    with pytest.raises(ReuseRefused, match="reuse_state_bytes") as projected:
        state.check_capacity()
    assert state.path.read_bytes() == saved
    with pytest.raises(ReuseRefused, match="reuse_state_bytes") as failure:
        state.begin(set())
    assert projected.value.decision == failure.value.decision
    assert failure.value.decision.actual == len(saved)
    state.counts["e" * 64] = "d" * 64
    with pytest.raises(ReuseError):
        state.persist({})
    assert state.path.read_bytes() == saved


@pytest.mark.parametrize("language", ["English", "Russian", "Spanish"])
def test_decision_codes_are_closed_localized_and_path_free(monkeypatch, language):
    from typing import get_args

    from ocr_toolkit.reporting.reuse_decision import Reason, ReuseDecision, ReuseRefused

    monkeypatch.setenv("OCR_REVIEW_LANGUAGE", language)
    for code in get_args(Reason):
        bounded = code in ("rows", "selected", "path", "bytes", "state_bytes")
        args = (513, 512) if bounded else ()
        text = str(ReuseRefused(code, *args))
        assert f"[reuse_{code}]" in text
        assert ("Ревью моделью" in text) == (language == "Russian")
        assert ("513" in text and "512" in text) == bounded
    for invalid in [("private/path",), ("rows", True, 512), ("rows", 513, -1), ("empty", 0, None)]:
        with pytest.raises(ValueError):
            ReuseDecision(*invalid)


def test_preview_boundaries_and_disagreement():
    from ocr_toolkit.review_limits import MAX_PREVIEW_BYTES

    raw = inventory(1, 1)
    for length in (MAX_PREVIEW_BYTES - 1, MAX_PREVIEW_BYTES):
        assert len(reuse_session._preview(raw.ljust(length))) == 1
    with pytest.raises(reuse_session.PreviewLimit, match="bytes"):
        reuse_session._preview(raw.ljust(MAX_PREVIEW_BYTES + 1))
    for size in (511, 512):
        assert reuse_session._preview(_review_preview({"é" * size: True}), extended_paths=True)
    with pytest.raises(reuse_session.PreviewLimit, match="path"):
        reuse_session._preview(_review_preview({"é" * 513: True}), extended_paths=True)
    with pytest.raises(ReuseError, match="totals"):
        reuse_session._preview(
            json.dumps(dict(json.loads(inventory(512, 200)), excluded_count=0)).encode()
        )


def test_changes_before_assignment_and_write_failure(tmp_path, monkeypatch, capsys):
    from ocr_toolkit.reporting.reuse_decision import ReuseRefused
    from tests.test_local_reuse_session import _prepare_session, _reuse_fixture

    root, base, head, home = _reuse_fixture(tmp_path, monkeypatch)
    session = _prepare_session(root, base, head, home)
    session.reuse = FileReuseHistory.load(session.cache_path, session.signing_key, "a" * 64)
    for raw, reason in [
        (b"[]", "preview"),
        (inventory(1, 0), "empty"),
        (inventory(513, 512), "rows"),
        (inventory(1, 1), "comparison"),
    ]:
        with pytest.raises(ReuseRefused, match="reuse_" + reason):
            session.select(raw)
    rule = session.rule_paths[0]
    rule.parent.mkdir(exist_ok=True)
    rule.write_text('{"include":["*.py"]}')
    with pytest.raises(ReuseRefused, match="reuse_inputs"):
        session.begin_review()
    assert not session.reuse.path.exists()
    rule.unlink()
    session.full = reuse_session._preview(_review_preview({"example.py": True}))
    session.reuse.counts = {"b" * 64: "c" * 64}
    session.reuse.keys = {"example.py": "a" * 64}
    session.history_files = frozenset(session.reuse.keys)
    session.native_run = "12345678-0000-0000-0000-123456789abc"
    session.begin_review()
    session.save()
    assert "Private local file history" in capsys.readouterr().err
    saved = session.reuse.path.read_bytes()

    def disk_full(*args, **kwargs):
        raise OSError("private name")

    monkeypatch.setattr("ocr_toolkit.local_reuse_state.os.replace", disk_full)
    with pytest.raises(ReuseRefused, match="reuse_storage"):
        session.begin_review()
    session.save()
    message = capsys.readouterr().err
    assert "could not retain" in message and "private name" not in message
    assert session.reuse.path.read_bytes() == saved


def test_review_limit_index_matches_runtime():
    import re

    from ocr_toolkit import review_limits
    from ocr_toolkit.analysis_limits import DEFAULT_ANALYSIS_TOKENS, MAX_PLAN_BYTES, MAX_PLAN_LINES
    from ocr_toolkit.posting.settings import DEFAULT_MAX_POST_COMMENTS, MAX_POST_COMMENTS_HARD_LIMIT
    from tests.support import PROJECT_ROOT

    guide = (PROJECT_ROOT / "docs/review-limits.md").read_text(encoding="utf-8")
    rows = re.findall(r"^\| `([A-Z_]+)` \| ([\d,]+) \| ([^|]+) \|", guide, re.M)
    limits = {name: value for name, value in vars(review_limits).items() if name.isupper()}
    assert len(rows) == len(limits)
    assert {name: value for name, value, _ in rows} == {
        name: f"{value:,}" for name, value in limits.items()
    }
    for name, _, unit in rows:
        if name.endswith("_BYTES"):
            assert "bytes" in unit
    assert f"{MAX_PLAN_BYTES:,} bytes and {MAX_PLAN_LINES:,} lines" in guide
    assert f"{DEFAULT_ANALYSIS_TOKENS:,} tokens" in guide
    assert (
        f"{DEFAULT_MAX_POST_COMMENTS} eligible findings, capped at {MAX_POST_COMMENTS_HARD_LIMIT}"
        in guide
    )
    for name in (
        "README.md",
        "docs/local.md",
        "docs/development.md",
        "docs/gitlab.md",
        "AGENTS.md",
    ):
        assert "review-limits.md" in (PROJECT_ROOT / name).read_text(encoding="utf-8")


def test_read_only_identity_preserves_cold_and_warm_slots(tmp_path):
    slot = tmp_path / "state" / "incremental" / "checkout.json"
    assert len(identity_key(slot, read_only=True)) == 32
    assert not (tmp_path / "state").exists()
    slot.parent.mkdir(parents=True, mode=0o700)
    assert len(identity_key(slot, read_only=True)) == 32
    assert not list(slot.parent.iterdir())
    orphan = slot.with_suffix(".reuse.json")
    orphan.write_bytes(b"old")
    with pytest.raises(ReuseError, match="no identity key"):
        identity_key(slot, read_only=True)
    assert list(slot.parent.iterdir()) == [orphan]
    key = identity_key(slot)
    assert identity_key(slot, read_only=True) == key
    assert orphan.read_bytes() == b"old"
    alias = tmp_path / "alias"
    alias.symlink_to(slot.parent, target_is_directory=True)
    with pytest.raises(ReuseError, match="physical"):
        identity_key(alias / slot.name, read_only=True)


def test_workload_preserves_partition_before_invalidation(tmp_path, monkeypatch):
    from ocr_toolkit.reporting.reuse_decision import ReuseRefused
    from tests.test_local_reuse_session import _prepare_session, _reuse_fixture

    root, base, head, home = _reuse_fixture(tmp_path, monkeypatch)
    session = _prepare_session(root, base, head, home)
    tracker = session.reuse = FileReuseHistory.load(
        session.cache_path, session.signing_key, "a" * 64
    )
    session.full = reuse_session._preview(inventory(5, 4))
    tracker.keys = {
        name: hashlib.sha256(name.encode()).hexdigest()
        for name, row in session.full.items()
        if row.selected
    }
    tracker.counts = {hashlib.sha256(name.encode()).hexdigest(): "e" * 64 for name in session.full}
    tracker.matching = dict.fromkeys(tracker.keys, (head, "12345678-0000-0000-0000-123456789abc"))
    tracker.persist(tracker.matching)
    before = tracker.path.read_bytes()
    session.skipped = {"module1.py"}
    session.reason_code = "reuse_unverified"
    work = session.verify_assignment()
    tracker.check_capacity()
    assert work.decision == "narrowed"
    assert work.counts() == dict(
        total=5, excluded=1, selected=4, fresh=3, carried=0, skipped=1, resumed=0
    )
    assert tracker.path.read_bytes() == before and not tracker.retained
    session.resumed = {"module1.py"}
    with pytest.raises(ReuseRefused, match="reuse_comparison"):
        session.begin_review()
    assert tracker.path.read_bytes() == before
    session.skipped.clear()
    session.reason_code = "reuse_continuation"
    assert session.verify_assignment().decision == "resume"
    session.resumed.clear()
    session.skipped = set(tracker.keys)
    assert session.verify_assignment().decision == "no_fresh_work"
    session.skipped = {"not-selected.py"}
    with pytest.raises(ReuseRefused, match="reuse_comparison"):
        session.verify_assignment()
    assert tracker.path.read_bytes() == before


def test_workload_codes_are_closed_and_independent_of_locale():
    from typing import get_args

    from ocr_toolkit.common.catalogs import catalog, report_labels
    from ocr_toolkit.reporting.reuse_decision import Workload, WorkReason

    for code in get_args(WorkReason):
        work = Workload(8, 4, 1, 1, 0, code)
        for lang in ("en", "ru"):
            labels = catalog("reporting", lang)
            assert labels[code] in work.render(labels)
            assert "50%" in work.render(labels)
    assert "%" not in Workload(2, 0, 0, 0, 0, None).render(report_labels())
    assert "0.2%" in Workload(512, 512, 511, 0, 0, None).render(report_labels())
    assert "99.8%" in Workload(512, 512, 1, 0, 0, None).render(report_labels())
    with pytest.raises(ValueError, match="reason"):
        Workload(4, 4, 0, 0, 0, "private text")
    with pytest.raises(ValueError, match="partition"):
        Workload(4, 2, 2, 1, 0, None)


@pytest.mark.parametrize("language", ["en", "ru"])
def test_preview_matches_closed_decisions_in_both_languages(monkeypatch, language):
    from ocr_toolkit.common.catalogs import catalog
    from ocr_toolkit.reporting import preview
    from ocr_toolkit.reporting.reuse_decision import ReuseDecision, Workload

    labels = catalog("reporting", language)
    monkeypatch.setattr(preview, "report_labels", lambda: labels)
    work = Workload(3, 2, 0, 0, 0, "reuse_preview_rejected")
    estimate = preview.Preview(work, "low", ReviewLimits(), "on", True, 0, True)
    human = estimate.render(machine=False)
    assert labels["reuse_preview_rejected"] in human
    assert labels["preview_unknown"] in human and labels["preview_unlimited"] in human
    machine = json.loads(estimate.render(machine=True))
    assert machine["decision"] == "full" and machine["reason"] == "reuse_preview_rejected"
    assert machine["review"]["soft_token_budget"] is None
    assert machine["analysis"]["soft_token_budget"] == 0
    assert machine["files"]["fresh"] == 2
    assert preview.failure(machine=False, reason="busy") == labels["preview_busy"]
    refusal = ReuseDecision("rows", 513, 512)
    assert preview.failure(machine=False, refusal=refusal) == refusal.render(labels)
    assert json.loads(preview.failure(machine=True, refusal=refusal))["files"] is None


@pytest.mark.parametrize("tools,expected", [(0, None), (1, 50), (49, 50), (50, 50), (125, 125)])
def test_review_limit_origins_share_native_arguments(tools, expected):
    """Old shell expansion, direct flags and environment converge before reuse."""
    environment = {"OCR_MAX_TOOLS": str(tools), "OCR_MAX_TOKENS_BUDGET": "12345"}
    flags = ["--max-tools", str(tools), "--max-tokens-budget", "12345"]
    for args, env, source in (
        ([], environment, "environment"),
        (flags, environment, "cli"),
        (["--max-tokens-budget=12345", f"--max-tools={tools}"], {}, "cli"),
    ):
        native, limits = resolve_review_limits(["--no-filter", *args], env)
        assert native == [*flags, "--no-filter"]
        assert limits.tools.source == limits.budget.source == source
        assert limits.expected_max_tools == expected
        assert not limits.tools.overrides_environment and not limits.budget.overrides_environment
    assert resolve_review_limits([], {}) == ([], ReviewLimits())


@pytest.mark.parametrize(
    "value", ["", "-1", "01", " 5", "1.5", "\uff11\uff12", "9223372036854775808"]
)
@pytest.mark.parametrize(
    "flag,variable",
    [
        ("--max-tools", "OCR_MAX_TOOLS"),
        ("--max-tokens-budget", "OCR_MAX_TOKENS_BUDGET"),
    ],
)
def test_review_limits_refuse_ambiguous_values(flag, variable, value):
    """Refuse invalid inputs instead of accidentally selecting unlimited work."""
    with pytest.raises(InvalidReviewLimit, match=variable):
        resolve_review_limits([], {variable: value})
    with pytest.raises(InvalidReviewLimit, match=flag):
        resolve_review_limits([flag, value], {variable: "1"})
    with pytest.raises(InvalidReviewLimit, match=flag):
        resolve_review_limits([flag, "0", f"{flag}=1"], {})
