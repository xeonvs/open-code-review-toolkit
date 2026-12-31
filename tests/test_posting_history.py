"""Check the exact discussion comparison and posting write witnesses."""

from copy import deepcopy
from time import monotonic

import pytest

from ocr_toolkit.gitlab_history import _mac
from ocr_toolkit.posting import history
from ocr_toolkit.posting.markers import build_summary_run_marker, build_write_marker
from tests.support import gitlab_config

_EARLIER = "a" * 40
_HEAD = "b" * 40
_BASE = "c" * 40
_START = "d" * 40
_TIME = "2026-01-01T10:00:00Z"


def _position(head):
    return {
        "position_type": "text",
        "old_path": "module.py",
        "new_path": "module.py",
        "new_line": 4,
        "base_sha": _BASE,
        "start_sha": _START,
        "head_sha": head,
    }


def _thread(note_id, body, *, position=None, actor=7):
    note = {
        "id": note_id,
        "body": body,
        "author": {"id": actor},
        "created_at": _TIME,
        "updated_at": _TIME,
        "system": False,
        "type": "DiffNote" if position else None,
    }
    if position:
        note.update(position=position, resolvable=True, resolved=False)
    return {"id": f"{note_id:040x}", "individual_note": position is None, "notes": [note]}


@pytest.fixture
def signed_config(monkeypatch):
    config = gitlab_config()
    monkeypatch.setenv("GITLAB_API_TOKEN", config.api_token)
    monkeypatch.setenv("CI_API_V4_URL", config.server_url + "/api/v4")
    monkeypatch.setenv("CI_PROJECT_ID", config.project_id)
    monkeypatch.setenv("CI_MERGE_REQUEST_IID", config.merge_request_iid)
    return config


def test_snapshot_normalizes_only_proven_projection(signed_config):
    origin = _thread(17, "Check the original value.", position=_position(_EARLIER))
    human = _thread(18, "Keep the current behavior.", actor=41)
    original = history.snapshot((origin, human), head=_EARLIER, base=_BASE)
    projected = deepcopy(origin)
    projected["notes"][0].update(position=_position(_HEAD), original_position=_position(_EARLIER))
    assert history.snapshot((projected, human), head=_HEAD, base=_BASE) == original
    assert history.snapshot((human, projected), head=_HEAD, base=_BASE) != original
    projected["notes"][0]["body"] += " Edited."
    assert history.snapshot((projected, human), head=_HEAD, base=_BASE) != original


@pytest.mark.parametrize("requested", [False, True])
def test_metadata_readback_rejects_changed_inputs(signed_config, monkeypatch, requested):
    job = dict(project=signed_config.project_id, mr=signed_config.merge_request_iid, head=_HEAD)
    fields = dict(title="Review", description="Keep order", source_branch="topic", labels=["test"])
    context = history.normalize_merge_request_context(
        provider="gitlab",
        project_id=job["project"],
        merge_request_iid=job["mr"],
        source_sha=_HEAD,
        **fields,
    )
    live = {"metadata": _mac("post-metadata", [context.evidence_value(), 41])}
    if requested:
        live["analysis_label"] = "requested"
        fields["labels"] = ["test", "ocr-analysis"]
    mr = dict(
        **fields,
        state="opened",
        sha=_HEAD,
        author={"id": 41},
        target_project_id=int(job["project"]),
        source_project_id=int(job["project"]),
        iid=int(job["mr"]),
    )
    proof = dict(body={"job": job}, live=live)

    def page(url, *args, **kwargs):
        assert url == signed_config.api_base
        return mr, False

    monkeypatch.setattr(history, "_read_page", page)
    history.verify_inputs(signed_config, proof, deadline=monotonic() + 15)
    for key, changed in dict(
        title="Changed",
        description="Other",
        source_branch="different",
        labels=["test"] if requested else [],
        author={"id": 42},
        state="closed",
    ).items():
        with monkeypatch.context() as change:
            change.setitem(mr, key, changed)
            with pytest.raises(ValueError):
                history.verify_inputs(signed_config, proof, deadline=monotonic() + 15)


@pytest.mark.parametrize("field", ["new_line", "new_path", "base_sha", "start_sha", "head_sha"])
def test_snapshot_rejects_coordinate_drift_and_stale_positions(signed_config, field):
    thread = _thread(17, "Check the original value.", position=_position(_HEAD))
    thread["notes"][0]["original_position"] = _position(_EARLIER)
    thread["notes"][0]["position"][field] = {"new_line": 5, "new_path": "other.py"}.get(
        field, _EARLIER
    )
    with pytest.raises(ValueError):
        history.snapshot((thread,), head=_HEAD, base=_BASE)


def test_snapshot_rejects_duplicate_note_ids_across_threads(signed_config):
    first = _thread(17, "First note.")
    second = {**_thread(17, "Second note."), "id": "different-thread"}
    with pytest.raises(ValueError):
        history.snapshot((first, second), head=_HEAD, base=_BASE)


@pytest.fixture
def pages(monkeypatch, signed_config):
    state = {"threads": [_thread(17, "Keep the existing finding.", position=_position(_HEAD))]}
    discussion_reads = 0

    def get(url, token, *, deadline, user_agent, sequence):
        nonlocal discussion_reads
        assert token == signed_config.api_token and url.startswith(signed_config.api_base)
        if "/discussions?" in url:
            if "page=2" in url:
                return [], False
            discussion_reads += 1
            rows = deepcopy(state["threads"])
            if discussion_reads == 2 and state.get("mutated"):
                rows[0]["notes"][0]["body"] += " Changed during readback."
            return rows, state.get("more", False)
        assert "/notes?" in url
        notes = state.get("notes", [row for thread in state["threads"] for row in thread["notes"]])
        return deepcopy(list(reversed(notes))), False

    monkeypatch.setattr(history, "_read_page", get)
    return state


@pytest.mark.parametrize("unavailable", ["more", "different_body", "missing_note", "mutated"])
def test_readback_refuses_incomplete_or_disagreeing_listings(signed_config, pages, unavailable):
    if unavailable == "more":
        pages["more"] = True
    elif unavailable == "different_body":
        pages["notes"] = [{**pages["threads"][0]["notes"][0], "body": "Edited in notes only."}]
    elif unavailable == "missing_note":
        pages["notes"] = []
    else:
        pages["mutated"] = True
    with pytest.raises(ValueError):
        history.readback(signed_config, head=_HEAD, base=_BASE)


@pytest.mark.parametrize("count", [100, 101])
def test_readback_follows_notes_and_discussions_across_pages(signed_config, monkeypatch, count):
    threads = [_thread(i, "Existing note.") for i in range(1, count + 1)]
    notes = [thread["notes"][0] for thread in reversed(threads)]
    calls = []

    def get(url, token, *, deadline, user_agent, **kwargs):
        listing = threads if "/discussions?" in url else notes
        page = int(url.split("&page=")[1])
        calls.append(page)
        return listing[(page - 1) * 100 : page * 100], False

    monkeypatch.setattr(history, "_read_page", get)
    result = history.readback(signed_config, head=_HEAD, base=_BASE)
    assert result.digest == history.snapshot(tuple(threads), head=_HEAD, base=_BASE)
    assert calls == [1, 2] * 4
    notes[-1] = {**notes[-1], "body": "Changed."}
    with pytest.raises(ValueError, match="disagree"):
        history.readback(signed_config, head=_HEAD, base=_BASE)


def _authorized_writes():
    summary = (
        f"<!-- open-code-review-bot head={_HEAD} version=7 -->\n"
        f"{build_summary_run_marker('e' * 32)}\n"
        "## Open Code Review\n"
    )
    finding = (
        f"<!-- open-code-review-bot fp={'a' * 32} head={_HEAD} version=7 -->\n"
        f"{build_write_marker('f' * 32)}\n"
        "Check the latest value.\n"
    )
    return summary, finding


@pytest.mark.parametrize("identified", [False, True])
def test_after_post_binds_only_witnessed_additions(signed_config, pages, identified):
    before = history.readback(signed_config, head=_HEAD, base=_BASE)
    summary, finding = _authorized_writes()
    inline = _thread(19, finding, position=_position(_HEAD))
    pages["threads"].extend([inline, _thread(20, summary)])
    witness = {"body": finding, "position": _position(_HEAD)}
    if identified:
        inline["notes"][0]["position"]["old_line"] = None
        witness.update(id=19, discussion_id=inline["id"])
    digest = history.after_post(
        signed_config,
        before,
        head=_HEAD,
        base=_BASE,
        version=7,
        summary=summary,
        comments=[witness],
    )
    assert digest == history.snapshot(tuple(pages["threads"]), head=_HEAD, base=_BASE)
    assert digest != before.digest


@pytest.mark.parametrize(
    "change", ["exact", "wrong_id", "edited", "other_author", "missing", "extra"]
)
def test_analysis_history_requires_the_confirmed_report(signed_config, pages, change):
    before = history.readback(signed_config, head=_HEAD, base=_BASE)
    summary, _ = _authorized_writes()
    pages["threads"].append(_thread(20, summary))
    body = "<!-- open-code-review-analysis synthetic -->\nImpact report"
    if change != "missing":
        pages["threads"].append(
            _thread(
                22 if change == "wrong_id" else 21,
                body + " edit" if change == "edited" else body,
                actor=42 if change == "other_author" else 7,
            )
        )
    if change == "extra":
        pages["threads"].append(_thread(23, body))

    def verify():
        return history.after_post(
            signed_config,
            before,
            head=_HEAD,
            base=_BASE,
            version=7,
            summary=summary,
            comments=[],
            analysis=(21, body),
        )

    if change == "exact":
        assert verify() == history.snapshot(tuple(pages["threads"]), head=_HEAD, base=_BASE)
    else:
        with pytest.raises(ValueError):
            verify()


def test_after_post_accepts_summary_only_when_existing_findings_stay_visible(signed_config, pages):
    before = history.readback(signed_config, head=_HEAD, base=_BASE)
    summary, _ = _authorized_writes()
    pages["threads"].append(_thread(20, summary))
    assert history.after_post(
        signed_config, before, head=_HEAD, base=_BASE, version=7, summary=summary, comments=[]
    ) == history.snapshot(tuple(pages["threads"]), head=_HEAD, base=_BASE)


@pytest.mark.parametrize(
    "change",
    [
        "confirmed",
        "unwitnessed",
        "duplicate",
        "unknown",
        "human",
        "stale",
        "inline",
        "kept",
        "reused_id",
        "unrelated_removal",
        "wrong_marker",
    ],
)
def test_summary_cleanup_requires_exact_authority_and_readback(signed_config, pages, change):
    summary, _ = _authorized_writes()
    old = summary.replace("e" * 32, "d" * 32)
    if change == "stale":
        old = old.replace("version=7", "version=6")
    if change == "wrong_marker":
        old = old.splitlines()[0] + "\nA plain comment."
    previous = _thread(18, old, actor=42 if change == "human" else 7)
    pages["threads"].append(previous)
    before = history.readback(signed_config, head=_HEAD, base=_BASE)
    if change != "kept":
        pages["threads"].remove(previous)
    if change == "unrelated_removal":
        pages["threads"].clear()
    replacement = _thread(20, summary)
    if change == "reused_id":
        replacement["notes"][0]["id"] = 18
    pages["threads"].append(replacement)
    removed = {"unwitnessed": (), "duplicate": (18, 18), "unknown": (99,), "inline": (17,)}.get(
        change, (18,)
    )

    def verify():
        return history.after_post(
            signed_config,
            before,
            head=_HEAD,
            base=_BASE,
            version=7,
            summary=summary,
            comments=[],
            removed_summaries=removed,
        )

    if change == "confirmed":
        assert verify() == history.snapshot(tuple(pages["threads"]), head=_HEAD, base=_BASE)
    else:
        with pytest.raises(ValueError):
            verify()


@pytest.mark.parametrize(
    "change", ["remove", "edit", "reply", "wrong_author", "wrong_position", "extra", "missing"]
)
def test_after_post_rejects_other_mutations(signed_config, pages, change):
    before = history.readback(signed_config, head=_HEAD, base=_BASE)
    summary, finding = _authorized_writes()
    before_thread = pages["threads"][0]
    inline = _thread(19, finding, position=_position(_HEAD))
    standalone = _thread(20, summary)
    pages["threads"].extend([inline, standalone])
    if change == "remove":
        pages["threads"].remove(before_thread)
    elif change == "edit":
        before_thread["notes"][0]["body"] += " Unrelated edit."
    elif change == "reply":
        before_thread["notes"].extend(_thread(23, "A human replied.", actor=42)["notes"])
    elif change == "wrong_author":
        standalone["notes"][0]["author"]["id"] = 42
    elif change == "wrong_position":
        inline["notes"][0]["position"]["new_line"] = 3
    elif change == "extra":
        pages["threads"].append(_thread(21, "A different summary."))
    else:
        pages["threads"].remove(standalone)
    with pytest.raises(ValueError):
        history.after_post(
            signed_config,
            before,
            head=_HEAD,
            base=_BASE,
            version=7,
            summary=summary,
            comments=[{"body": finding, "position": _position(_HEAD)}],
        )
