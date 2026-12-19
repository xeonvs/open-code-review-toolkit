"""One-shot GitLab Analysis requests and revision-keyed note delivery.

The caller serializes jobs for one MR. Only a read-back reservation authorizes
dispatch. A later job can reconcile delivery but cannot repeat that dispatch.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from ocr_toolkit.common.posting_timing import posting_stage
from ocr_toolkit.posting import gitlab
from ocr_toolkit.posting.settings import MAX_NOTE_CHARS

LABEL = "ocr-analysis"
ATTEMPT = "<!-- open-code-review-analysis-attempt "
REPORT = "<!-- open-code-review-analysis "
# The Draft Notes API can serialize a plain draft as an empty text
# position. Only this complete placeholder has no diff target.
_PLAIN_DRAFT_POSITION = {
    "position_type": "text",
    "base_sha": None,
    "start_sha": None,
    "head_sha": None,
    "old_path": None,
    "new_path": None,
    "old_line": None,
    "new_line": None,
    "line_range": None,
}


class Unconfirmed(ValueError):
    """The provider did not establish the requested transition."""

    def __init__(self, message: str = "GitLab Analysis state could not be verified") -> None:
        super().__init__(message)


def _require(condition: object) -> None:
    if not condition:
        raise Unconfirmed()


def _number(value: Any) -> int:
    if type(value) is not int or not 0 < value < 2**63:
        raise Unconfirmed()
    return value


def _pages(config: gitlab.GitLabConfig, endpoint: str) -> list[dict[str, Any]]:
    rows = gitlab.api_get_paginated(config, endpoint)
    if rows is None or not all(isinstance(row, dict) for row in rows):
        raise Unconfirmed()
    _require(len({_number(row.get("id")) for row in rows}) == len(rows))
    return rows


@dataclass(frozen=True, order=True)
class Event:
    created: datetime
    id: int
    label: int
    action: str
    actor: int


def _events(config: gitlab.GitLabConfig, resource: int, labels: object) -> tuple[Event, ...]:
    if not isinstance(labels, list) or not all(isinstance(item, str) for item in labels):
        raise Unconfirmed()
    _require(labels.count(LABEL) <= 1)
    events = []
    for row in _pages(config, "/resource_label_events"):
        _require(
            row.get("resource_type") == "MergeRequest"
            and _number(row.get("resource_id")) == resource
        )
        label = row.get("label")
        if not isinstance(label, dict) or not isinstance(label.get("name"), str):
            raise Unconfirmed()
        if label["name"] != LABEL:
            continue
        actor = row.get("user")
        if not isinstance(actor, dict) or row.get("action") not in ("add", "remove"):
            raise Unconfirmed()
        try:
            created = datetime.fromisoformat(row["created_at"])
        except (ValueError, KeyError, TypeError) as exc:
            raise Unconfirmed() from exc
        _require(created.tzinfo is not None)
        events.append(
            Event(
                created,
                row["id"],
                _number(label.get("id")),
                row["action"],
                _number(actor.get("id")),
            )
        )
    events.sort()
    _require(len({event.created for event in events}) == len(events))
    _require(len({event.label for event in events}) <= 1)
    _require((LABEL in labels) == bool(events and events[-1].action == "add"))
    return tuple(events)


@dataclass(frozen=True)
class Note:
    id: int
    text: str
    event: int


@dataclass(frozen=True)
class Records:
    attempt: Note | None = None
    draft: Note | None = None
    visible: Note | None = None


@dataclass(frozen=True)
class Revision:
    config: gitlab.GitLabConfig
    head: str
    version: int
    policy: str
    job: int
    verify: Callable[[], None]

    def read(self, *, label: bool) -> tuple[int, tuple[Event, ...]]:
        self.verify()
        mr = gitlab.api_request(self.config, "", method="GET")
        if not isinstance(mr, dict) or mr.get("state") != "opened":
            raise Unconfirmed()
        _require(str(_number(mr.get("project_id"))) == self.config.project_id)
        _require(str(_number(mr.get("iid"))) == self.config.merge_request_iid)
        resource = _number(mr.get("id"))
        _require(mr.get("sha") == self.head)
        versions = _pages(self.config, "/versions")
        _require(
            versions
            and versions[0]["id"] == self.version
            and versions[0].get("head_commit_sha") == self.head
        )
        return resource, _events(self.config, resource, mr.get("labels")) if label else ()

    def open(self, *, label: bool) -> Channel | None:
        _number(self.config.current_user_id)
        _number(self.job)
        _number(self.version)
        for sha in (self.head, self.policy):
            _require(re.fullmatch(r"[a-f0-9]{40}", sha))
        resource, events = self.read(label=label)
        if label and (not events or events[-1].action != "add"):
            return None
        return Channel(self, resource, events)


@dataclass(frozen=True)
class Channel:
    revision: Revision
    resource: int
    history: tuple[Event, ...]

    @property
    def event(self) -> int:
        return self.history[-1].id if self.history else 0

    @property
    def config(self) -> gitlab.GitLabConfig:
        return self.revision.config

    @property
    def scope(self) -> str:
        return f"{self.config.project_id}/{self.config.merge_request_iid}/{self.resource}"

    @property
    def _identity(self) -> str:
        r = self.revision
        return f"{ATTEMPT}{self.scope} event={self.event} sha={r.head} version={r.version} policy={r.policy} job="

    def _body(self, event: int, text: str, *, binding: str | None = None) -> str:
        # The authenticated bot is the authority. The digest detects body edits
        # on readback, including a lost response followed by a later job.
        binding = binding or self._binding
        key = f"{REPORT}{self.scope} sha={self.revision.head} event={event} {binding} "
        digest = hashlib.sha256((key + text).encode()).hexdigest()
        body = f"{key}digest={digest} -->\n{text}"
        _require(text and len(body.encode()) <= MAX_NOTE_CHARS)
        return body

    @property
    def _binding(self) -> str:
        return f"version={self.revision.version} policy={self.revision.policy}"

    def _owned(self, *, drafts: bool) -> list[Note]:
        result = []
        for row in _pages(self.config, "/draft_notes" if drafts else "/notes"):
            text = row.get("note" if drafts else "body")
            if not isinstance(text, str):
                raise Unconfirmed()
            header, _, content = text.partition("\n")
            if self.event and header.startswith(f"{ATTEMPT}{self.scope} event={self.event} "):
                _require(
                    drafts
                    and re.fullmatch(re.escape(self._identity) + r"[1-9][0-9]{0,18} -->", text)
                )
                event = self.event
            elif header.startswith(f"{REPORT}{self.scope} "):
                if not header.startswith(f"{REPORT}{self.scope} sha={self.revision.head} "):
                    _require(not self.event or f" event={self.event} " not in header)
                    continue
                match = re.search(
                    r" event=([0-9]{1,19}) (version=[1-9][0-9]{0,18} policy=[a-f0-9]{40}) ", header
                )
                if match is None:
                    raise Unconfirmed()
                event = int(match[1])
                _require(text == self._body(event, content, binding=match[2]))
                if drafts and event != self.event:
                    # An earlier request is never published by a new addition.
                    continue
                if drafts or (self.event and event == self.event):
                    _require(match[2] == self._binding)
            else:
                continue
            if drafts:
                _require(_number(row.get("merge_request_id")) == self.resource)
                author = row.get("author_id")
            else:
                user = row.get("author")
                author = user.get("id") if isinstance(user, dict) else None
            _require(_number(author) == self.config.current_user_id)
            editor = row.get("last_edited_by")
            _require(
                editor is None or (isinstance(editor, dict) and _number(editor.get("id")) == author)
            )
            position = row.get("position")
            _require(
                row.get("discussion_id") is None
                and row.get("line_code") is None
                and row.get("commit_id") is None
                and row.get("resolve_discussion", False) is False
                and not row.get("system")
                and (position is None or (drafts and position == _PLAIN_DRAFT_POSITION))
            )
            result.append(Note(row["id"], text, event))
        return result

    def records(self) -> Records:
        drafts = self._owned(drafts=True)
        attempts = [note for note in drafts if note.text.startswith(ATTEMPT)]
        reports = [note for note in drafts if note.text.startswith(REPORT)]
        visible = self._owned(drafts=False)
        _require(len(attempts) <= 1 and len(reports) + len(visible) <= 1)
        return Records(
            next(iter(attempts), None), next(iter(reports), None), next(iter(visible), None)
        )

    def _fresh(self) -> None:
        _require(self.revision.read(label=bool(self.event)) == (self.resource, self.history))

    def recovering(self) -> bool:
        records = self.records()
        if records.draft:
            _require(records.draft.event == self.event and records.attempt)
        return bool(records.attempt or (records.visible and records.visible.event == self.event))

    def reserve(self) -> int:
        """Reserve once, immediately before dispatch. Never replay a create."""
        _require(self.event and not self.recovering())
        text = f"{self._identity}{self.revision.job} -->"
        self._fresh()
        created = gitlab.api_write_url_detailed(
            self.config.api_base + "/draft_notes",
            self.config.api_token,
            self.config.auth_header,
            {"note": text},
            create_kind="draft",
            user_agent=self.config.forge_api_user_agent,
        )
        held = self.records().attempt
        if (
            not created.posted
            or not held
            or held != Note(created.draft_note_id or 0, text, self.event)
        ):
            raise Unconfirmed("GitLab Analysis reservation unconfirmed. No investigation started.")
        self._fresh()
        return held.id

    def stage(
        self, text: str, *, reservation: int | None, draft: bool, recovery: bool = False
    ) -> Delivery:
        """Prepare a separate draft without enrolling it in review rollback."""
        records = self.records()
        prior = records.visible
        if self.event:
            _require((records.attempt.id if records.attempt else None) == reservation)
            if prior and prior.event == self.event:
                return Delivery(self, records, prior.text)
            _require(records.attempt)
        body = self._body(self.event, text)
        if records.draft:
            _require(draft and records.draft.event == self.event)
            if recovery:
                return Delivery(self, records, records.draft.text)
            if records.draft.text != body:
                self._fresh()
                gitlab.api_request(
                    self.config, f"/draft_notes/{records.draft.id}", {"note": body}, method="PUT"
                )
                after = self.records()
                _require(
                    after == Records(records.attempt, Note(records.draft.id, body, self.event))
                )
                records = after
        elif draft and not prior:
            self._fresh()
            gitlab.api_request(self.config, "/draft_notes", {"note": body})
            after = self.records()
            _require(after.attempt == records.attempt and after.draft and after.draft.text == body)
            records = after
        return Delivery(self, records, body)


@dataclass(frozen=True)
class Delivery:
    channel: Channel
    before: Records
    body: str

    def publish(self) -> Note:
        """Called only after primary delivery or for a verified recovery."""
        channel = self.channel
        config = channel.config
        _require(channel.records() == self.before)
        channel._fresh()
        prior = self.before.visible
        if self.before.draft:
            gitlab.publish_draft_note(config, self.before.draft.id)
        elif prior:
            if prior.text != self.body:
                gitlab.api_request(config, f"/notes/{prior.id}", {"body": self.body}, method="PUT")
        else:
            gitlab.api_request(config, "/notes", {"body": self.body})
        with posting_stage("readback"):
            after = channel.records()
        note = after.visible
        if not note or note.text != self.body or (prior and note.id != prior.id):
            raise Unconfirmed()
        _require(after.attempt == self.before.attempt)
        return note

    def consume(self, note: Note) -> None:
        channel = self.channel
        if not channel.event:
            return
        _require(note.text == self.body and note.event == channel.event)
        _require(channel.records() == Records(self.before.attempt, None, note))
        channel._fresh()
        gitlab.api_request(channel.config, "", {"remove_labels": LABEL}, method="PUT")
        resource, events = channel.revision.read(label=True)
        if (
            resource != channel.resource
            or events[:-1] != channel.history
            or not events
            or events[-1].action != "remove"
            or events[-1].actor != channel.config.current_user_id
        ):
            prior = {event.id for event in channel.history}
            if (
                any(event.action == "add" and event.id not in prior for event in events)
                and events[-1].action == "remove"
            ):
                raise Unconfirmed(
                    "GitLab label conflict during cleanup. Attempt retained. Please reapply ocr-analysis to request another investigation."
                )
            raise Unconfirmed(
                "GitLab label removal unconfirmed. Attempt retained. Check the MR before retrying."
            )
        if held := self.before.attempt:
            _require(channel.records() == Records(held, None, note))
            channel.revision.verify()
            _require(gitlab.delete_draft_note(channel.config, held.id))
            _require(channel.records().attempt is None)
