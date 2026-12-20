"""Public reuse boundaries, including the complete excluded inventory."""

import hashlib
import json

import pytest

from ocr_toolkit import local_incremental as incremental
from ocr_toolkit.local_incremental_state import IncrementalError, identity_key
from ocr_toolkit.local_reuse import LocalReuse
from tests.test_local_incremental import _review_preview


def inventory(rows, selected):
    return _review_preview({f"module{i}.py": i < selected for i in range(rows)})


@pytest.mark.parametrize("rows", [255, 256, 257, 400, 511, 512])
def test_mixed_preview_and_authenticated_readback(tmp_path, rows):
    raw = inventory(rows, 200)
    full = incremental._preview(raw, extended_paths=True)
    assert len(full) == rows
    assert sum(row.selected for row in full.values()) == 200
    private = tmp_path / "private"
    private.mkdir(mode=0o700)
    slot = private / "slot.json"
    key = identity_key(slot)
    state = LocalReuse.load(slot, key, "a" * 64)
    state.counts = {hashlib.sha256(path.encode()).hexdigest(): "f" * 64 for path in full}
    state.keys = {
        path: hashlib.sha256(path.encode()).hexdigest()
        for path, row in full.items()
        if row.selected
    }
    state.persist(dict.fromkeys(state.keys, ("a" * 40, "12345678-0000-0000-0000-123456789abc")))
    restored = LocalReuse.load(slot, key, state.scope)
    assert restored.prior_counts == state.counts
    assert len(restored.known) == 200


@pytest.mark.parametrize("selected", [255, 256, 257, 511, 512])
def test_selected_capacity_is_independent(selected):
    assert len(incremental._preview(inventory(512, selected))) == 512


@pytest.mark.parametrize(("rows", "selected"), [(513, 513), (513, 1)])
def test_over_capacity_is_refused(rows, selected):
    with pytest.raises(IncrementalError):
        incremental._preview(inventory(rows, selected))


def test_large_preview_still_checks_excluded_rows():
    parsed = json.loads(inventory(400, 200))
    parsed["files"][-1]["path"] = parsed["files"][0]["path"]
    with pytest.raises(IncrementalError):
        incremental._preview(json.dumps(parsed).encode())


def test_full_capacity_round_trip_and_refusal_before_invalidation(tmp_path, monkeypatch):
    from ocr_toolkit import local_reuse
    from ocr_toolkit.reporting.reuse_decision import ReuseRefused

    slot = tmp_path / "slot.json"
    key = identity_key(slot)
    state = LocalReuse.load(slot, key, "a" * 64)
    state.keys = {f"m{i}": hashlib.sha256(str(i).encode()).hexdigest() for i in range(512)}
    state.counts = dict.fromkeys(state.keys.values(), "c" * 64)
    state.preview = "b" * 64
    state.begin(set())
    state.persist(
        dict.fromkeys(state.keys, ("a" * 40, "12345678-0000-0000-0000-123456789abc")),
        checkpoint_digest="d" * 64,
    )
    saved = state.path.read_bytes()
    assert len(saved) < 150_000
    assert len(LocalReuse.load(slot, key, state.scope).known) == 512
    monkeypatch.setattr(local_reuse, "MAX_STATE_BYTES", len(saved) - 1)
    with pytest.raises(ReuseRefused, match="reuse_state_bytes") as failure:
        state.begin(set())
    assert failure.value.decision.actual == len(saved)
    state.counts["e" * 64] = "d" * 64
    with pytest.raises(IncrementalError):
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
        assert len(incremental._preview(raw.ljust(length))) == 1
    with pytest.raises(incremental.PreviewLimit, match="bytes"):
        incremental._preview(raw.ljust(MAX_PREVIEW_BYTES + 1))
    for size in (511, 512):
        assert incremental._preview(_review_preview({"é" * size: True}), extended_paths=True)
    with pytest.raises(incremental.PreviewLimit, match="path"):
        incremental._preview(_review_preview({"é" * 513: True}), extended_paths=True)
    with pytest.raises(IncrementalError, match="totals"):
        incremental._preview(
            json.dumps(dict(json.loads(inventory(512, 200)), excluded_count=0)).encode()
        )


def test_changes_before_assignment_and_write_failure(tmp_path, monkeypatch, capsys):
    from ocr_toolkit.reporting.reuse_decision import ReuseRefused
    from tests.test_local_incremental import _incremental_fixture, _prepare_session

    root, base, head, home = _incremental_fixture(tmp_path, monkeypatch)
    session = _prepare_session(root, base, head, home)
    session.reuse = LocalReuse.load(session.cache_path, session.signing_key, "a" * 64)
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
    session.reuse.keys = {"example.py": "a" * 64}
    session.history_files = frozenset(session.reuse.keys)
    session.native_run = "12345678-0000-0000-0000-123456789abc"
    session.begin_review()
    session.save()
    assert "Private local file history" in capsys.readouterr().err
    saved = session.reuse.path.read_bytes()

    def disk_full(*args, **kwargs):
        raise OSError("private name")

    monkeypatch.setattr("ocr_toolkit.local_incremental_state.os.replace", disk_full)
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
