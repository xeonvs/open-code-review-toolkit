"""Stateful HTTPS GitLab fixture for a review and post sequence across pushes."""

import json
from collections.abc import Iterator
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from itertools import count
from urllib.parse import parse_qs, urlsplit

from tests.test_gitlab_provider import _GitLabHandler, _https_gitlab
from tests.test_posting_timing import BOT, MR

PROJECT = "/api/v4/projects/7"
TOKEN = "synthetic-gitlab-token"
CHECKS = ("functional-tests", "package")


def _reply(request, body=None, status=200):
    if body is None:
        raw = b""
    elif isinstance(body, bytes):
        raw = body
    else:
        raw = json.dumps(body).encode()
    request.send_response(status)
    request.send_header("Content-Type", "application/json")
    request.send_header("Content-Length", str(len(raw)))
    request.end_headers()
    request.wfile.write(raw)


def _page(items, query):
    size = int(query.get("per_page", [100])[0])
    index = int(query.get("page", [1])[0]) - 1
    return items[index * size : (index + 1) * size]


@dataclass
class GitLabHistoryPeer:
    """Keep synthetic CI records and MR notes stable across detached jobs."""

    base: str
    head: str
    api: str = ""
    job: int = 0
    artifacts: dict[int, bytes] = field(default_factory=dict)
    events: list[tuple[str, str]] = field(default_factory=list)
    notes: dict = field(default_factory=dict)
    discussions: dict = field(default_factory=dict)
    drafts: dict = field(default_factory=dict)
    writes: list[tuple[str, dict | None]] = field(default_factory=list)
    unavailable: dict[str, int] = field(default_factory=dict)
    failed_check: str | None = None
    paginate_history: bool = False
    label_events: list[dict] = field(default_factory=list)

    def analysis_label(self, action):
        labels = _GitLabHandler.mr_labels
        if action == "add":
            labels.append("ocr-analysis")
        else:
            labels.remove("ocr-analysis")
        index = len(self.label_events) + 1
        self.label_events.append(
            dict(
                id=index,
                resource_type="MergeRequest",
                resource_id=80,
                created_at=self._time(index),
                label=dict(name="ocr-analysis", id=11),
                action=action,
                user=dict(id=41 if action == "add" else BOT["id"]),
            )
        )

    _heads: dict[int, str] = field(default_factory=dict)
    _parents: dict[str, str] = field(default_factory=dict)
    _completed: set[int] = field(default_factory=set)
    _diffs: list[dict] = field(default_factory=list)
    _version_id: int = 100
    _notes: Iterator[int] = field(default_factory=lambda: count(100))
    _drafts: Iterator[int] = field(default_factory=lambda: count(1000))
    _start: datetime = field(
        default_factory=lambda: datetime.now(timezone.utc) - timedelta(minutes=5)
    )

    def _time(self, job):
        return (self._start + timedelta(seconds=job)).isoformat()

    @property
    def version_id(self):
        return self._version_id

    @property
    def pipeline_id(self):
        return self.job - 1

    def advance(self, head, parent, job, diffs):
        """Advance the live MR and project visible positions without replacing their roots."""

        assert job > max(self.job, 1)
        if not self.job or head != self.head:
            self._version_id = job + 100
        self.head, self.job = head, job
        self._heads[job] = head
        self._parents[head] = parent
        self._diffs = deepcopy(list(diffs))
        _GitLabHandler.source_sha = head
        for note in self.notes.values():
            position = note.get("position")
            if isinstance(position, dict) and position.get("head_sha") != head:
                note.setdefault("original_position", deepcopy(position))
                note["position"] = {**position, "head_sha": head}

    def finish(self, artifact: bytes | None):
        """Expose the successful review job and its artifact through the parent-job API."""

        assert self.job in self._heads and self.job not in self._completed
        self._completed.add(self.job)
        if artifact is not None:
            self.artifacts[self.job] = artifact

    def _pipeline(self, job):
        return {
            "id": job - 1,
            "sha": self._heads[job],
            "status": "success" if job in self._completed else "running",
            "source": "merge_request_event",
            "project_id": 7,
        }

    def _pipeline_jobs(self, job):
        pipeline = self._pipeline(job)
        return [
            {
                "id": 10_000 + job * 2 + i,
                "name": name,
                "status": "failed" if name == self.failed_check else "success",
                "allow_failure": False,
                "finished_at": self._time(job),
                "pipeline": pipeline,
            }
            for i, name in enumerate(CHECKS)
        ] + [
            {
                "id": job,
                "name": "review",
                "status": pipeline["status"],
                "commit": {"id": self._heads[job]},
                "pipeline": pipeline,
            }
        ]

    def _publish(self, body, position=None, *, author=BOT):
        note_id = next(self._notes)
        note = {
            "id": note_id,
            "body": body,
            "author": author.copy(),
            "created_at": self._time(self.job),
            "updated_at": self._time(self.job),
            "type": "DiffNote" if position is not None else None,
            "system": False,
        }
        if position is not None:
            note.update(position=position, resolvable=True, resolved=False)
        thread = {
            "id": f"{note_id:040x}",
            "individual_note": position is None,
            "notes": [note],
        }
        self.notes[note_id] = note
        self.discussions[thread["id"]] = thread
        return note if position is None else thread

    def _get(self, request, path, query, fallback):
        if path == f"{MR}/resource_label_events":
            return _reply(request, _page(self.label_events, query))
        if path in self.unavailable:
            return _reply(request, status=self.unavailable[path])
        if path == "/api/v4/user":
            return _reply(request, BOT)
        if path in {f"{MR}/versions", f"{MR}/versions/{self.version_id}"}:
            version = {
                "id": self.version_id,
                "base_commit_sha": self.base,
                "start_commit_sha": self.base,
                "head_commit_sha": self.head,
                "patch_id_sha": self.head,
            }
            return _reply(
                request,
                [version] if path.endswith("/versions") else {**version, "diffs": self._diffs},
            )
        if path in {f"{PROJECT}/pipelines", f"{MR}/pipelines"}:
            head = query.get("sha", [None])[0]
            rows = [
                self._pipeline(job)
                for job, sha in reversed(self._heads.items())
                if head is None or sha == head
            ]
            if self.paginate_history and path == f"{MR}/pipelines" and head is None:
                rows[:0] = [dict(id=20000 + i, sha="a" * 40, status="failed") for i in range(100)]
            return _reply(request, _page(rows, query))
        if path.startswith(f"{PROJECT}/pipelines/"):
            pipeline_id, _, suffix = path.removeprefix(f"{PROJECT}/pipelines/").partition("/")
            job = int(pipeline_id) + 1
            if job in self._heads and suffix in {"", "jobs"}:
                jobs = self._pipeline_jobs(job)
                if self.paginate_history and job == 10 and self.job != job:
                    jobs[:0] = [dict(id=30000 + i, name=f"other-{i}") for i in range(100)]
                items = _page(jobs, query) if suffix else self._pipeline(job)
                return _reply(request, items)
        if path == f"{PROJECT}/repository/commits":
            base, head = query["ref_name"][0].split("..")
            assert base == self.base and query["first_parent"] == ["true"]
            commits = []
            while head != base and head in self._parents:
                commits.append({"id": head, "parent_ids": [self._parents[head]]})
                head = self._parents[head]
            return _reply(request, _page(commits, query))
        if path.startswith(f"{PROJECT}/repository/commits/"):
            head = path.rsplit("/", 1)[-1]
            if head in self._parents:
                return _reply(request, {"id": head, "parent_ids": [self._parents[head]]})
        if path.startswith(f"{PROJECT}/jobs/") and path.endswith("/artifacts/.ocr-ci-history.json"):
            job = int(path.removeprefix(f"{PROJECT}/jobs/").split("/", 1)[0])
            return (
                _reply(request, self.artifacts[job])
                if job in self.artifacts
                else _reply(request, status=404)
            )
        if path == f"{MR}/notes":
            return _reply(request, _page(list(reversed(self.notes.values())), query))
        if path == f"{MR}/discussions":
            return _reply(request, _page(list(self.discussions.values()), query))
        if path == f"{MR}/draft_notes":
            return _reply(request, _page(list(self.drafts.values()), query))
        if path.startswith(f"{MR}/notes/"):
            note = self.notes.get(int(path.rsplit("/", 1)[-1]))
            return _reply(request, note, 200 if note else 404)
        return fallback(request)

    def _mutate(self, request, method, path):
        raw = request.rfile.read(int(request.headers.get("Content-Length", "0")))
        body = json.loads(raw) if raw else {}
        if method == "PUT" and path == MR and body == {"remove_labels": "ocr-analysis"}:
            self.analysis_label("remove")
            return _reply(request, {})
        if method == "POST":
            if path in {f"{MR}/notes", f"{MR}/discussions"}:
                self.writes.append((body["body"], deepcopy(body.get("position"))))
                return _reply(request, self._publish(body["body"], body.get("position")), 201)
            if path == f"{MR}/draft_notes":
                self.writes.append((body["note"], deepcopy(body.get("position"))))
                draft = {"id": next(self._drafts), "author": BOT.copy(), **body}
                if self.label_events:
                    draft.update(merge_request_id=80, author_id=BOT["id"])
                self.drafts[draft["id"]] = draft
                return _reply(request, draft, 201)
        if path.startswith(f"{MR}/draft_notes/"):
            draft_id, _, suffix = path.removeprefix(f"{MR}/draft_notes/").partition("/")
            if method == "PUT" and suffix == "publish":
                draft = self.drafts.pop(int(draft_id))
                self._publish(draft["note"], draft.get("position"))
                return _reply(request, {})
            if method == "DELETE" and not suffix:
                del self.drafts[int(draft_id)]
                return _reply(request, status=204)
        if path.startswith(f"{MR}/notes/") and method in {"PUT", "DELETE"}:
            note_id = int(path.rsplit("/", 1)[-1])
            if method == "PUT":
                self.notes[note_id]["body"] = body["body"]
                return _reply(request, self.notes[note_id])
            del self.notes[note_id]
            del self.discussions[f"{note_id:040x}"]
            return _reply(request, status=204)
        return _reply(request, status=404)


@contextmanager
def history_peer(tmp_path, monkeypatch, base, head):
    """Serve the real GitLab clients over loopback using the existing TLS fixture."""

    peer = GitLabHistoryPeer(base, head)
    peer._publish(
        "Keep the operator defaults during this rollout.",
        author={"id": 41, "username": "reviewer"},
    )
    fallback = _GitLabHandler.do_GET

    def serve(request):
        endpoint = urlsplit(request.path)
        method, path = request.command, endpoint.path
        peer.events.append((method, path))
        assert request.headers["PRIVATE-TOKEN"] == TOKEN
        if method == "GET":
            return peer._get(request, path, parse_qs(endpoint.query), fallback)
        return peer._mutate(request, method, path)

    with monkeypatch.context() as patch:
        patch.setenv("NO_PROXY", "127.0.0.1,localhost")
        patch.setenv("no_proxy", "127.0.0.1,localhost")
        patch.setattr(_GitLabHandler, "source_sha", head)
        for method in ("GET", "POST", "PUT", "DELETE"):
            patch.setattr(_GitLabHandler, f"do_{method}", serve, raising=False)
        with _https_gitlab(
            tmp_path / "tls",
            source_sha=head,
            target_sha=base,
            diff_base_sha=base,
            diff_start_sha=base,
        ) as api:
            peer.api = api
            yield peer
