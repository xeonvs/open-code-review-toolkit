"""One-shot Analysis experiment. Only synthetic MR and bot state on loopback."""

import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Event, Lock, Thread
from urllib.parse import parse_qs, urlsplit

import pytest

from ocr_toolkit.posting import gitlab
from ocr_toolkit.posting.analysis import ATTEMPT, LABEL, REPORT, Unconfirmed
from tests.analysis_label_probe import investigate
from tests.support import gitlab_config, plain_draft_fields

HEAD = "a" * 40
NEW = "c" * 40
BASE = "/api/v4/projects/1/merge_requests/2"


class Peer:
    def __init__(self):
        self.mr = {
            "project_id": 1,
            "id": 80,
            "iid": 2,
            "labels": ["keep"],
            "sha": HEAD,
            "state": "opened",
        }
        self.events = []
        self.drafts = {}
        self.notes = {}
        self.writes = []
        self.calls = []
        self.identity = 7
        self.fault = ""
        self.draft_fields = {}
        self.sequence = 100
        self.group = Lock()
        self.label("add")
        self.label("remove")
        self.label("add")
        self.events.reverse()

    def label(self, action, actor=8):
        if action == "add":
            self.mr["labels"].append(LABEL)
        else:
            self.mr["labels"].remove(LABEL)
        index = len(self.events) + 1
        self.events.append(
            {
                "resource_type": "MergeRequest",
                "resource_id": 80,
                "id": index,
                "created_at": f"2026-01-01T00:00:{index:02}Z",
                "label": {"name": LABEL, "id": 11},
                "action": action,
                "user": {"id": actor},
            }
        )

    def run(
        self,
        *,
        mode="draft",
        job=1,
        head=HEAD,
        outcome="complete",
        primary=True,
        include=True,
        pause=None,
    ):
        def dispatch(event):
            self.calls.append((job, event))
            if pause:
                pause()
            if outcome == "cancel":
                raise InterruptedError
            return outcome

        with self.group:
            return investigate(
                self.config,
                head,
                job=job,
                mode=mode,
                dispatch=dispatch,
                primary=primary,
                include=include,
            )

    def serve(self, request):
        def send(value, code=200):
            request.send_response(code)
            request.end_headers()
            request.wfile.write(json.dumps(value).encode())

        if request.headers.get("PRIVATE-TOKEN") != "token":
            return send({}, 403)
        url = urlsplit(request.path)
        if url.path == "/api/v4/user":
            return send({"id": self.identity, "username": "ocr_bot"})
        if not url.path.startswith(BASE):
            return send({}, 404)
        endpoint = url.path.removeprefix(BASE)
        method = request.command
        if method == "GET":
            if not endpoint:
                return send(self.mr)
            page = int(parse_qs(url.query)["page"][0])
            rows = {
                "/versions": [
                    {"id": 6 if self.fault == "version" else 5, "head_commit_sha": self.mr["sha"]}
                ],
                "/resource_label_events": self.events,
                "/draft_notes": list(self.drafts.values()),
                "/notes": list(self.notes.values()),
            }[endpoint]
            if self.fault == "missing-page" and page == 2:
                return send({}, 403)
            return send(rows[2 * (page - 1) : 2 * page])
        data = json.loads(
            request.rfile.read(int(request.headers.get("Content-Length", "0"))) or b"{}"
        )
        self.writes.append((method, endpoint, data))
        self.sequence += 1
        uid = self.sequence
        if endpoint == "/draft_notes" and method == "POST":
            attempt = data["note"].startswith(ATTEMPT)
            if attempt and self.fault == "lost-before":
                return send({}, 503)
            draft = {"id": uid, "author_id": 7, "merge_request_id": 80, **self.draft_fields, **data}
            self.drafts[uid] = draft
            if attempt and self.fault == "lost-after":
                return send({}, 503)
            if attempt and self.fault == "duplicate":
                self.drafts[99] = {**draft, "id": 99}
            if attempt and self.fault == "foreign":
                draft["author_id"] = 8
            if attempt and self.fault == "drift":
                self.mr["sha"] = NEW
            return send(draft, 201)
        if method == "DELETE":
            return send(self.drafts.pop(int(endpoint.split("/")[-1])))
        if not endpoint:
            if self.fault == "cleanup":
                return send({}, 403)
            if self.fault == "inside-remove":
                self.label("remove")
                self.label("add")
            self.label("remove", actor=7)
            if self.fault == "lost-cleanup":
                return send({}, 503)
            return send(self.mr)
        if self.fault == "silent-drop":
            return send({})
        if endpoint.startswith("/draft_notes/") and "note" in data:
            draft = self.drafts[int(endpoint.split("/")[-1])]
            draft.update(data)
            return send(draft)
        if endpoint.endswith("/publish"):
            draft = self.drafts.pop(int(endpoint.split("/")[-2]))
            body = draft["note"]
        else:
            body = data["body"]
            if method == "PUT":
                uid = int(endpoint.split("/")[-1])
        self.notes[uid] = {"id": uid, "author": {"id": 7}, "body": body}
        if self.fault == "edited":
            self.notes[uid]["body"] += " changed"
        if self.fault == "readd":
            self.label("remove")
            self.label("add")
        if self.fault == "lost-delivery":
            return send({}, 503)
        return send(self.notes[uid])


@pytest.fixture
def peer(monkeypatch):
    monkeypatch.setattr(
        gitlab, "api_get_paginated", partial(gitlab.api_get_paginated, per_page=2, max_pages=4)
    )
    state = Peer()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def handle_request(self):
            state.serve(self)

        do_GET = do_POST = do_PUT = do_DELETE = handle_request

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02})
        thread.start()
        state.config = replace(gitlab_config(), server_url=f"http://127.0.0.1:{server.server_port}")
        try:
            yield state
        finally:
            server.shutdown()
            thread.join()


@pytest.mark.parametrize("mode", ["direct", "draft"])
@pytest.mark.parametrize("outcome", ["complete", "failed", "partial", "budget"])
def test_one_spend_and_confirmed_removal(peer, mode, outcome):
    assert peer.run(mode=mode, outcome=outcome) == "consumed"
    assert peer.run(mode=mode, job=2) == "ordinary"
    assert peer.calls == [(1, 3)] and not peer.drafts
    assert peer.mr["labels"] == ["keep"]
    assert len(peer.notes) == 1
    assert peer.notes[103 if mode == "draft" else 102]["body"].endswith("\n" + outcome)
    assert peer.writes[-2:] == [
        ("PUT", "", {"remove_labels": LABEL}),
        ("DELETE", "/draft_notes/101", {}),
    ]
    assert peer.writes[1][1] == ("/draft_notes" if mode == "draft" else "/notes")
    if mode == "draft":
        assert peer.writes[2] == ("PUT", "/draft_notes/102/publish", {})


@pytest.mark.parametrize("mode", ["direct", "draft"])
def test_plain_draft_with_null_gitlab_coordinates_can_reserve_and_recover(peer, mode):
    peer.draft_fields = plain_draft_fields()
    with pytest.raises(Unconfirmed):
        peer.run(mode=mode, primary=False)
    assert peer.calls == [(1, 3)] and LABEL in peer.mr["labels"]
    assert peer.run(mode=mode, job=2) == "consumed"
    assert peer.calls == [(1, 3)] and not peer.drafts and len(peer.notes) == 1
    assert LABEL not in peer.mr["labels"]


@pytest.mark.parametrize(
    "fields",
    [
        {"discussion_id": "discussion"},
        {"resolve_discussion": True},
        {"line_code": "linked"},
        {"commit_id": HEAD},
        {"position": False},
        {"position": {"position_type": "file"}},
        {"position": {**plain_draft_fields()["position"], "new_line": 1}},
        {"position": {**plain_draft_fields()["position"], "base_sha": HEAD}},
        {"position": {**plain_draft_fields()["position"], "line_range": {}}},
        {"position": {**plain_draft_fields()["position"], "unknown": None}},
    ],
)
def test_ambiguous_or_positioned_reservation_cannot_authorize_spend(peer, fields):
    peer.draft_fields = {**plain_draft_fields(), **fields}
    with pytest.raises(Unconfirmed):
        peer.run()
    assert not peer.calls and not peer.notes and len(peer.writes) == 1
    assert LABEL in peer.mr["labels"] and len(peer.drafts) == 1


@pytest.mark.parametrize("fault", ["lost-before", "lost-after", "duplicate", "foreign", "drift"])
def test_reservation_must_be_unique_and_current(peer, fault):
    peer.fault = fault
    with pytest.raises(Unconfirmed):
        peer.run()
    assert len(peer.writes) == 1 and not peer.calls and LABEL in peer.mr["labels"]
    if fault == "lost-after":
        peer.fault = ""
        assert peer.run(job=2) == "consumed"
        assert not peer.calls and next(iter(peer.notes.values()))["body"].endswith("interrupted")


@pytest.mark.parametrize(
    "fault",
    [
        "missing-page",
        "other-mr",
        "ambiguous",
        "removed",
        "case",
        "wrong-label",
        "account",
        "closed",
        "duplicate-id",
        "invalid-time",
        "unbounded",
    ],
)
def test_unproven_request_has_no_side_effects(peer, fault):
    latest = peer.events[0]
    if fault == "missing-page":
        peer.fault = fault
    elif fault == "other-mr":
        latest["resource_id"] = 2
    elif fault == "ambiguous":
        latest["created_at"] = peer.events[1]["created_at"]
    elif fault == "removed":
        latest["action"] = "remove"
    elif fault == "case":
        latest["label"]["name"] = LABEL.upper()
    elif fault == "wrong-label":
        latest["label"]["id"] = 12
    elif fault == "account":
        peer.identity = 9
    elif fault == "closed":
        peer.mr["state"] = "closed"
    elif fault == "duplicate-id":
        latest["id"] = 1
    elif fault == "invalid-time":
        latest["created_at"] = None
    else:
        peer.events *= 3
    with pytest.raises(Unconfirmed):
        peer.run()
    assert not peer.writes and not peer.calls


@pytest.mark.parametrize("mode", ["draft", "direct"])
@pytest.mark.parametrize(
    "fault", ["silent-drop", "cleanup", "lost-delivery", "lost-cleanup", "edited"]
)
def test_delivery_retry_does_not_repeat_dispatch(peer, mode, fault):
    peer.fault = fault
    if fault.startswith("lost-"):
        assert peer.run(mode=mode) == "consumed"
    else:
        with pytest.raises(Unconfirmed):
            peer.run(mode=mode)
        assert LABEL in peer.mr["labels"] and peer.drafts[101]["note"].startswith(ATTEMPT)
        peer.fault = ""
        if fault == "edited":
            with pytest.raises(Unconfirmed):
                peer.run(mode=mode, job=3)
            assert peer.calls == [(1, 3)] and LABEL in peer.mr["labels"]
            return
        assert peer.run(mode=mode, job=2) == "consumed"
    assert peer.calls == [(1, 3)] and len(peer.notes) == 1 and not peer.drafts
    assert LABEL not in peer.mr["labels"]


def test_interrupted_job_and_new_head_do_not_recharge(peer):
    with pytest.raises(InterruptedError):
        peer.run(outcome="cancel")
    peer.mr["sha"] = NEW
    with pytest.raises(Unconfirmed):
        peer.run(head=NEW, job=2)
    assert not peer.notes and LABEL in peer.mr["labels"]
    peer.mr["sha"] = HEAD
    assert peer.run(job=3) == "consumed"
    assert next(iter(peer.notes.values()))["body"].endswith("interrupted")
    assert peer.calls == [(1, 3)]


def test_new_addition_updates_same_sha_and_keeps_old_sha(peer):
    assert peer.run() == "consumed"
    first = next(iter(peer.notes))
    peer.label("add")
    assert peer.run(job=2, outcome="partial") == "consumed"
    assert list(peer.notes) == [first] and peer.notes[first]["body"].endswith("partial")
    peer.label("add")
    peer.mr["sha"] = NEW
    assert peer.run(job=3, head=NEW) == "consumed"
    assert len(peer.notes) == 2 and HEAD in peer.notes[first]["body"]
    assert peer.calls == [(1, 3), (2, 5), (3, 7)]


def test_draft_waits_for_primary_and_post_opt_in(peer):
    assert peer.run(include=False) == "ordinary"
    assert not peer.calls and not peer.writes
    with pytest.raises(Unconfirmed):
        peer.run(primary=False)
    assert not peer.notes and LABEL in peer.mr["labels"]
    assert peer.drafts[102]["note"].startswith(REPORT)
    assert peer.run(job=2) == "consumed"
    assert peer.calls == [(1, 3)] and peer.notes[103]["body"].endswith("complete")


@pytest.mark.parametrize("fault", ["readd", "inside-remove"])
def test_races_before_and_inside_remove_are_distinguished(peer, fault):
    peer.fault = fault
    with pytest.raises(Unconfirmed) as error:
        peer.run()
    assert peer.calls == [(1, 3)] and 101 in peer.drafts
    assert (LABEL in peer.mr["labels"]) == (fault == "readd")
    # GitLab has no label compare-and-swap. A re-add inside PUT can be
    # detected after the loss, never claimed as a successful consumption.
    assert any(endpoint == "" for _, endpoint, _ in peer.writes) == (fault == "inside-remove")
    if fault == "inside-remove":
        assert "conflict" in str(error.value) and "Please reapply ocr-analysis" in str(error.value)
        assert peer.run(job=2) == "ordinary"
        assert peer.calls == [(1, 3)] and 101 in peer.drafts
        assert all("add_labels" not in data for _, _, data in peer.writes)


def test_resource_group_serializes_two_jobs(peer):
    dispatched, waiting = Event(), Event()

    def pause():
        dispatched.set()
        assert waiting.wait(5)

    def second():
        assert dispatched.wait(5)
        waiting.set()
        return peer.run(job=2)

    with ThreadPoolExecutor(2) as pool:
        first = pool.submit(peer.run, pause=pause)
        retry = pool.submit(second)
        assert first.result(timeout=10) == "consumed"
        assert retry.result(timeout=10) == "ordinary"
    assert peer.calls == [(1, 3)]


@pytest.mark.parametrize("drift", ["version", "head", "reservation", "closed", "removed"])
def test_drift_between_spend_and_delivery_preserves_the_attempt(peer, drift):
    def change():
        if drift == "version":
            peer.fault = "version"
        elif drift == "head":
            peer.mr["sha"] = NEW
        elif drift == "reservation":
            peer.drafts[101]["note"] += " changed"
        elif drift == "closed":
            peer.mr["state"] = "closed"
        else:
            peer.label("remove")

    with pytest.raises(Unconfirmed):
        peer.run(pause=change)
    assert peer.calls == [(1, 3)] and len(peer.writes) == 1
    assert not peer.notes and 101 in peer.drafts


def test_exact_case_only_and_unrelated_events(peer):
    peer.label("remove")
    peer.mr["labels"].append("OCR-Analysis")
    assert peer.run() == "ordinary"
    assert not peer.calls and not peer.writes


def test_earlier_visible_report_cannot_be_adopted_from_another_author(peer):
    assert peer.run() == "consumed"
    peer.label("add")
    peer.notes[103]["author"] = {"id": 8}
    before = list(peer.writes)
    with pytest.raises(Unconfirmed):
        peer.run(job=2)
    assert peer.writes == before and peer.calls == [(1, 3)]


@pytest.mark.parametrize("head", [HEAD, NEW])
def test_visible_proof_outlives_the_attempt(peer, head):
    peer.fault = "cleanup"
    with pytest.raises(Unconfirmed):
        peer.run()
    peer.drafts.clear()
    peer.mr["sha"] = head
    peer.fault = ""
    if head == HEAD:
        assert peer.run(job=2) == "consumed"
    else:
        with pytest.raises(Unconfirmed):
            peer.run(job=2, head=head)
        assert LABEL in peer.mr["labels"]
    assert len(peer.notes) == 1 and peer.calls == [(1, 3)]


def test_unrelated_bulk_publication_must_not_erase_attempt_evidence(peer):
    with pytest.raises(InterruptedError):
        peer.run(outcome="cancel")
    peer.notes[201] = {"id": 201, "author": {"id": 7}, "body": peer.drafts.pop(101)["note"]}
    with pytest.raises(Unconfirmed):
        peer.run(job=2)
    assert peer.calls == [(1, 3)] and LABEL in peer.mr["labels"]


def test_unrelated_notes_and_drafts_remain_untouched(peer):
    human = {"id": 41, "author": {"id": 8}, "body": "See comment\n" + REPORT}
    other = {"id": 42, "author_id": 7, "note": "Unrelated draft"}
    peer.notes[41], peer.drafts[42] = human.copy(), other.copy()
    assert peer.run() == "consumed"
    assert peer.notes[41] == human and peer.drafts == {42: other}
    assert peer.calls == [(1, 3)]


@pytest.mark.parametrize("fault", ["boolean", "labels", "label", "action", "text", "header"])
def test_malformed_provider_data_blocks_before_reservation(peer, fault):
    if fault == "boolean":
        peer.events[0]["id"] = True
    elif fault == "labels":
        peer.mr["labels"] = [LABEL, None]
    elif fault == "label":
        peer.events[0]["label"] = None
    elif fault == "action":
        peer.events[0]["action"] = "rename"
    else:
        text = None if fault == "text" else f"{REPORT}1/2/80 sha={HEAD} bad -->"
        peer.notes[1] = {"id": 1, "author": {"id": 7}, "body": text}
    with pytest.raises(Unconfirmed):
        peer.run()
    assert not peer.calls and not peer.writes


def test_same_revision_replaces_pending_explicit_draft_before_publishing(peer):
    from ocr_toolkit.posting.analysis import Revision

    peer.draft_fields = plain_draft_fields()
    channel = Revision(peer.config, HEAD, 5, "b" * 40, 1, lambda: None).open(label=False)
    assert channel is not None
    old = channel.stage("previous", reservation=None, draft=True)
    current = channel.stage("updated", reservation=None, draft=True)
    assert list(peer.drafts) == [101] and not peer.notes
    assert peer.writes[-1][:2] == ("PUT", "/draft_notes/101")
    with pytest.raises(Unconfirmed):
        old.publish()
    assert not peer.notes
    note = current.publish()
    assert note.text.endswith("\nupdated") and not peer.drafts
    assert len(peer.notes) == 1 and LABEL in peer.mr["labels"]


def test_placeholder_position_is_only_valid_for_drafts(peer):
    peer.fault = "cleanup"
    with pytest.raises(Unconfirmed):
        peer.run(mode="direct")
    note = next(iter(peer.notes.values()))
    note["position"] = plain_draft_fields()["position"]
    before = list(peer.writes)
    peer.fault = ""
    with pytest.raises(Unconfirmed):
        peer.run(mode="direct", job=2)
    assert peer.writes == before and peer.calls == [(1, 3)]
    assert LABEL in peer.mr["labels"] and len(peer.drafts) == 1


@pytest.mark.parametrize("draft", [True, False])
def test_unconditional_updates_by_revision_without_touching_label(peer, draft):
    from ocr_toolkit.posting.analysis import Revision

    for job, head in enumerate((HEAD, HEAD, NEW), 1):
        peer.mr["sha"] = head
        channel = Revision(peer.config, head, 5, "b" * 40, job, lambda: None).open(label=False)
        assert channel is not None
        delivery = channel.stage(f"run {job}", reservation=None, draft=draft)
        before = dict(peer.notes)
        if job == 2:
            assert len(before) == 1 and next(iter(before.values()))["body"].endswith("run 1")
        note = delivery.publish()
        delivery.consume(note)
        if job == 2:
            assert note.id in before
    assert len(peer.notes) == 2 and not peer.drafts
    assert [row["body"].splitlines()[-1] for row in peer.notes.values()] == ["run 2", "run 3"]
    assert LABEL in peer.mr["labels"] and not any(endpoint == "" for _, endpoint, _ in peer.writes)


@pytest.fixture
def job_review(peer, monkeypatch):
    from ocr_toolkit.posting import analysis_job
    from tests.test_posting_approval import publishable_receipt_current

    monkeypatch.setenv("CI_JOB_ID", "17")
    monkeypatch.setenv("CI_JOB_TOKEN", "synthetic-current-job")
    monkeypatch.setattr(analysis_job.gitlab, "load_gitlab_config", lambda: peer.config)
    monkeypatch.setattr(analysis_job, "validate_review_freshness", lambda *_: None)
    review = publishable_receipt_current()["review"]
    return {**review, "diff_version_id": 5, "ci_job_id": "17"}


def test_label_job_requires_live_addition_and_claims_only_once(peer, job_review, monkeypatch):
    from ocr_toolkit.posting.analysis_job import RECOVERY_KEY, LabelJob
    from ocr_toolkit.review_analysis import publication_digest

    job = LabelJob.select(job_review)
    assert job and not job.recovery and not peer.writes
    job.reserve()
    with pytest.raises(Unconfirmed):
        job.reserve()
    for attempt, status in ((job, "failed"), (LabelJob.select(job_review), "interrupted")):
        data = json.loads(attempt.handoff())
        assert data[RECOVERY_KEY]["analysis"] == {
            "status": status,
            "request": {"event": 3, "reservation": 101},
        }
        assert data["signature"] == publication_digest(data[RECOVERY_KEY], RECOVERY_KEY)
    monkeypatch.setenv("CI_JOB_TOKEN", "other-job")
    assert data["signature"] != publication_digest(data[RECOVERY_KEY], RECOVERY_KEY)
    assert len(peer.writes) == 1
    peer.label("remove")
    assert LabelJob.select(job_review) is None


@pytest.mark.parametrize("reason", ["missing", "token", "config", "job", "revision"])
def test_label_job_requires_current_ci_authority(peer, job_review, monkeypatch, reason):
    from ocr_toolkit.posting import analysis_job
    from ocr_toolkit.posting.freshness import ReviewFreshnessStale

    def stale(*_):
        raise ReviewFreshnessStale("invocation_changed")

    if reason == "missing":
        job_review = None
    elif reason == "token":
        monkeypatch.delenv("CI_JOB_TOKEN")
    elif reason == "config":
        monkeypatch.setattr(analysis_job.gitlab, "load_gitlab_config", lambda: None)
    elif reason == "job":
        monkeypatch.setenv("CI_JOB_ID", "18")
    else:
        monkeypatch.setattr(analysis_job, "validate_review_freshness", stale)
    with pytest.raises(Unconfirmed):
        analysis_job.LabelJob.select(job_review)
    assert not peer.writes


def test_label_mode_is_a_conditional_ci_setting_only():
    from ocr_toolkit.review_analysis import extract_options

    ci = {
        "CI_MERGE_REQUEST_IID": "1",
        "CI_JOB_TOKEN": "synthetic",
        "OCR_ANALYSIS": "label",
        "OCR_ANALYSIS_MAX_TOKENS_BUDGET": "2500",
    }
    args, option = extract_options(["--from", HEAD], ci)
    assert args == ["--from", HEAD] and option.label and not option.native_args()
    assert option.budget == 2500
    ci.pop("OCR_ANALYSIS_MAX_TOKENS_BUDGET")
    _, default = extract_options([], ci)
    assert default.label and default.budget == 100_000 and not default.native_args()
    for changes, args, local in (
        ({}, [], True),
        ({"CI_JOB_TOKEN": ""}, [], False),
        ({"OCR_ANALYSIS_MAX_TOKENS_BUDGET": "0"}, [], False),
        ({}, ["--analysis"], False),
    ):
        with pytest.raises(ValueError, match="OCR_ANALYSIS=label"):
            extract_options(args, {**ci, **changes}, local=local)


def test_preserve_verified_draft_until_recovery_publication_is_visible(
    peer, job_review, monkeypatch
):
    from ocr_toolkit.posting.analysis_job import LabelJob, Publication, recover
    from ocr_toolkit.review_analysis import publication_digest

    job = LabelJob.select(job_review)
    job.reserve()
    value = {"status": "completed", "markdown": "Private first job result"}
    job.bind(value)
    publication = Publication(value, publication_digest(value, job_review), job_review)
    publication.stage(peer.config, draft=True, emoji=False)
    assert len(peer.drafts) == 2 and not peer.notes
    monkeypatch.setenv("CI_JOB_ID", "18")
    monkeypatch.setenv("CI_JOB_TOKEN", "synthetic-retry")
    with pytest.raises(Unconfirmed):
        publication.stage(peer.config, draft=True, emoji=False)
    retry = LabelJob.select({**job_review, "ci_job_id": "18"})
    assert retry.recovery
    envelope = json.loads(retry.handoff())
    peer.fault = "silent-drop"
    with pytest.raises(Unconfirmed):
        recover(peer.config, envelope, draft=True, emoji=False)
    assert LABEL in peer.mr["labels"] and not peer.notes and len(peer.drafts) == 2
    peer.fault = ""
    recover(peer.config, envelope, draft=True, emoji=False)
    assert not peer.drafts and LABEL not in peer.mr["labels"]
    (visible,) = peer.notes.values()
    assert "Interrupted" not in visible["body"] and "Private first job" in visible["body"]


@pytest.mark.parametrize(
    "case",
    [
        "signature",
        "envelope",
        "status",
        "request",
        "event",
        "reservation",
        "missing",
        "replaced",
        "unheld",
    ],
)
def test_failed_job_recovery_rechecks_live_authority(peer, job_review, case):
    from ocr_toolkit.posting.analysis_job import RECOVERY_KEY, LabelJob, recover
    from ocr_toolkit.review_analysis import publication_digest

    job = LabelJob.select(job_review)
    job.reserve()
    result = json.loads(job.handoff())
    value = result[RECOVERY_KEY]["analysis"]
    if case == "envelope":
        result["extra"] = True
    elif case == "status":
        value["status"] = "completed"
    elif case == "request":
        value["request"] = None
    elif case == "event":
        value["request"]["event"] = True
    elif case == "reservation":
        value["request"]["reservation"] = 0
    elif case == "missing":
        peer.label("remove")
    elif case == "replaced":
        peer.label("remove")
        peer.label("add")
    elif case == "unheld":
        peer.drafts.clear()
    result["signature"] = (
        None if case == "signature" else publication_digest(result[RECOVERY_KEY], RECOVERY_KEY)
    )
    with pytest.raises(Unconfirmed):
        recover(peer.config, result, draft=False, emoji=False)
    assert len(peer.writes) == 1 and not peer.notes


def test_direct_job_reports_failure_without_claiming_review(peer, job_review):
    from ocr_toolkit.posting.analysis_job import LabelJob, recover

    job = LabelJob.select(job_review)
    job.reserve()
    recover(peer.config, json.loads(job.handoff()), draft=False, emoji=False)
    (visible,) = peer.notes.values()
    assert "Failed" in visible["body"] and "MR label" in visible["body"]
    assert LABEL not in peer.mr["labels"] and not peer.drafts


def test_reapplied_request_keeps_orphaned_draft_out_of_new_delivery(peer):
    with pytest.raises(Unconfirmed):
        peer.run(primary=False, outcome="old")
    previous = dict(peer.drafts)
    peer.label("remove")
    peer.label("add")
    assert peer.run(job=2, outcome="new") == "consumed"
    assert peer.calls == [(1, 3), (2, 5)]
    assert peer.drafts == previous
    assert next(iter(peer.notes.values()))["body"].endswith("new")


def test_visible_report_requires_the_original_policy_after_losing_reservation(peer, job_review):
    from ocr_toolkit.posting.analysis_job import LabelJob

    peer.fault = "cleanup"
    with pytest.raises(Unconfirmed):
        peer.run()
    peer.drafts.clear()
    before = peer.writes.copy()
    with pytest.raises(Unconfirmed):
        LabelJob.select({**job_review, "policy_sha": "d" * 40})
    assert peer.writes == before and LABEL in peer.mr["labels"]


@pytest.mark.parametrize("failure", ["none", "summary", "stage", "publish", "link", "cleanup"])
@pytest.mark.parametrize("strict", [True, False])
@pytest.mark.parametrize("mode", ["direct", "draft"])
def test_primary_survives_analysis_delivery_failures(
    peer, job_review, monkeypatch, failure, strict, mode, set_post_mode
):
    from ocr_toolkit.posting import workflow
    from ocr_toolkit.posting.analysis_job import LabelJob, Publication, parse_identity
    from ocr_toolkit.posting.approval import ApprovalEligibility, ApprovalResult, ApprovalStatus
    from ocr_toolkit.posting.snapshot import BotCommentRefs
    from ocr_toolkit.posting.transaction import PostingTransaction
    from ocr_toolkit.review_analysis import publication_digest
    from tests.test_posting_v11_flow import _outcome

    job = LabelJob.select(job_review)
    job.reserve()
    value = {"status": "completed", "markdown": "Admitted result"}
    job.bind(value)
    signature = publication_digest(value, job_review)
    if failure == "stage":
        signature = None
    peer.fault = {"publish": "silent-drop", "cleanup": "cleanup"}.get(failure, "")
    updates = []

    def link(_config, _run, body, **_options):
        updates.append(body)
        return failure != "link"

    set_post_mode(mode)
    monkeypatch.setenv("OCR_STRICT_POSTING", str(strict).lower())
    monkeypatch.setattr(workflow, "publication_freshness_or_exit", lambda *_: None)
    monkeypatch.setattr(
        workflow, "find_current_summary_note", lambda *_: None if failure == "summary" else 5
    )
    monkeypatch.setattr(workflow, "replace_current_summary", link)
    monkeypatch.setattr(
        workflow,
        "rollback_current_run_comments",
        lambda *_: pytest.fail("primary review rolled back"),
    )
    monkeypatch.setattr(workflow, "finalize_previous_review_state", lambda *a, **kw: True)
    result = workflow.finalize_review_approval(
        peer.config,
        BotCommentRefs(),
        _outcome("clean"),
        PostingTransaction(),
        ApprovalEligibility(False, ApprovalResult(ApprovalStatus.SKIPPED, "disabled")),
        HEAD,
        41,
        "a" * 32,
        lambda _: "Same summary",
        review_identity=parse_identity(job_review),
        analysis=Publication(value, signature, job_review),
    )
    if failure == "summary":
        assert result == 1 and not updates and not peer.notes
        assert len(peer.drafts) == 1 and LABEL in peer.mr["labels"]
        return
    assert result == int(strict and failure != "none")
    if failure != "stage":
        assert peer.writes[1][:2] == ("POST", "/draft_notes" if mode == "draft" else "/notes")
    assert (LABEL in peer.mr["labels"]) == (failure != "none")
    assert bool(updates) == (failure not in {"stage", "publish"})
    if updates:
        (note,) = peer.notes.values()
        assert updates == [
            workflow.summary_with_run_marker("Same summary", "a" * 32, analysis_note_id=note["id"])
        ]


@pytest.mark.parametrize("tamper", ["reason", "signature", "unknown", "interrupted"])
def test_recovery_rejects_untrusted_provider_reason(peer, job_review, tamper):
    """Only a signed closed reason for the current failed attempt can enter job logs."""

    from ocr_toolkit.posting.analysis_job import RECOVERY_KEY, LabelJob, verified_recovery
    from ocr_toolkit.provider_failure import ProviderFailureReason
    from ocr_toolkit.review_analysis import publication_digest

    job = LabelJob.select(job_review)
    job.reserve()
    reason = ProviderFailureReason.ENDPOINT_OR_MODEL_NOT_FOUND
    result = json.loads(job.handoff(reason))
    assert verified_recovery(result)[2] == reason
    envelope = result[RECOVERY_KEY]
    if tamper == "reason":
        envelope["provider_failure"] = "timeout"
    elif tamper == "signature":
        result["signature"] = None
    else:
        if tamper == "unknown":
            envelope["provider_failure"] = "synthetic raw response"
        else:
            envelope["analysis"]["status"] = "interrupted"
        result["signature"] = publication_digest(envelope, RECOVERY_KEY)
    with pytest.raises(Unconfirmed):
        verified_recovery(result)
    assert not peer.notes
