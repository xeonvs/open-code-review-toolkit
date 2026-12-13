"""Research only. Exercise a serialized MR job with the real GitLab HTTP adapter.

The synthetic peer provides a prequalified revision and a counted dispatch
instead of provider billing. No CI entry point enables this experiment.
"""

import re
from datetime import datetime

from ocr_toolkit.posting import gitlab

LABEL = "ocr-analysis"
ATTEMPT = "<!-- open-code-review-analysis-attempt "
REPORT = "<!-- open-code-review-analysis "
STATES = ("complete", "partial", "budget", "failed", "interrupted")


class Unconfirmed(Exception):
    """Stop when a request or its delivery cannot be identified uniquely."""


def require(condition):
    if not condition:
        raise Unconfirmed


def number(value):
    require(type(value) is int and value > 0)
    return value


def pages(config, endpoint):
    rows = gitlab.api_get_paginated(config, endpoint, per_page=2, max_pages=4)
    require(isinstance(rows, list) and all(isinstance(row, dict) for row in rows))
    require(len({number(row.get("id")) for row in rows}) == len(rows))
    return rows


def read_request(config, head):
    mr = gitlab.api_request(config, "", method="GET")
    require(isinstance(mr, dict) and mr.get("state") == "opened")
    require(str(number(mr.get("project_id"))) == config.project_id)
    require(str(number(mr.get("iid"))) == config.merge_request_iid)
    resource = number(mr.get("id"))
    require(mr.get("sha") == head)
    versions = pages(config, "/versions")
    require(versions and versions[0]["id"] == 5 and versions[0].get("head_commit_sha") == head)
    labels = mr.get("labels")
    require(isinstance(labels, list) and all(isinstance(label, str) for label in labels))
    require(labels.count(LABEL) <= 1)
    events = []
    for row in pages(config, "/resource_label_events"):
        require(
            row.get("resource_type") == "MergeRequest"
            and number(row.get("resource_id")) == resource
        )
        label = row.get("label")
        require(isinstance(label, dict) and isinstance(label.get("name"), str))
        if label["name"] != LABEL:
            continue
        actor = row.get("user")
        require(isinstance(actor, dict) and row.get("action") in ("add", "remove"))
        try:
            created = datetime.fromisoformat(row.get("created_at"))
        except (ValueError, TypeError) as exc:
            raise Unconfirmed from exc
        require(created.tzinfo is not None)
        events.append(
            (created, row["id"], number(label.get("id")), row["action"], number(actor.get("id")))
        )
    events.sort()
    require(len({event[0] for event in events}) == len(events))
    require(len({event[2] for event in events}) <= 1)
    require((LABEL in labels) == bool(events and events[-1][3] == "add"))
    return resource, events


def owned(config, resource, *, drafts, prefix, forbidden=()):
    matches = []
    key = "note" if drafts else "body"
    for row in pages(config, "/draft_notes" if drafts else "/notes"):
        body = row.get(key)
        require(isinstance(body, str))
        require(not any(body.startswith(item) for item in forbidden))
        if not body.startswith(prefix):
            continue
        if drafts:
            require(number(row.get("merge_request_id")) == resource)
            author = row.get("author_id")
        else:
            require(isinstance(row.get("author"), dict))
            author = row["author"].get("id")
        require(number(author) == config.current_user_id)
        require(row.get("last_edited_by") is None and not row.get("discussion_id"))
        matches.append((row["id"], body))
    require(len(matches) <= 1)
    return matches[0] if matches else None


def investigate(config, head, *, job, mode, dispatch, primary=True, include=True):
    """Model the whole job under an external resource group, including cleanup."""
    user = gitlab.api_request_url(
        config.server_url + "/api/v4/user", config.api_token, config.auth_header
    )
    require(isinstance(user, dict) and number(user.get("id")) == config.current_user_id)
    resource, history = read_request(config, head)
    if not include or not history or history[-1][3] != "add":
        return "ordinary"
    event = history[-1][1]
    scope = f"{config.project_id}/{config.merge_request_iid}/{resource}"
    attempt = f"{ATTEMPT}{scope} event={event} "
    key = f"{REPORT}{scope} sha={head} "
    report = f"{key}event={event} -->\n"
    identity = f"{attempt}sha={head} version=5 policy={'b' * 40} job="
    reservation = f"{identity}{number(job)} -->"
    valid = {report + state for state in STATES}

    def fresh():
        require(read_request(config, head) == (resource, history))

    def marker():
        row = owned(config, resource, drafts=True, prefix=attempt)
        if row:
            require(re.fullmatch(re.escape(identity) + r"[1-9][0-9]{0,18} -->", row[1]))
        return row

    def visible():
        # A visible attempt indicates an unrelated bulk publish. A report
        # on an older SHA also proves spend after a lost reservation.
        row = owned(config, resource, drafts=False, prefix=key, forbidden=(attempt,))
        if row:
            require(
                any(
                    row[1] == f"{key}event={item[1]} -->\n{state}"
                    for item in history
                    if item[3] == "add"
                    for state in STATES
                )
            )
        return row

    prior = visible()
    held = marker()
    confirmed = prior
    delivered = prior and prior[1] in valid
    if not delivered:
        for note in pages(config, "/notes"):
            body = note.get("body")
            require(isinstance(body, str))
            if body.startswith(f"{REPORT}{scope} "):
                require(f" event={event} -->" not in body.split("\n", 1)[0])
        if held:
            # Even a new job on a different revision cannot spend again.
            outcome = "interrupted"
        else:
            fresh()
            created = gitlab.api_write_url_detailed(
                config.api_base + "/draft_notes",
                config.api_token,
                config.auth_header,
                {"note": reservation},
                create_kind="draft",
            )
            held = marker()
            require(created.status == "posted" and held == (created.draft_note_id, reservation))
            fresh()
            outcome = dispatch(event)
        require(outcome in STATES)
        body = report + outcome
        fresh()
        require(marker() == held and visible() == prior)
        if mode == "draft" and not prior:
            draft = owned(config, resource, drafts=True, prefix=key)
            if draft is None:
                gitlab.api_request(config, "/draft_notes", {"note": body})
                draft = owned(config, resource, drafts=True, prefix=key)
            require(draft and draft[1] in valid and primary)
            body = draft[1]
            fresh()
            require(marker() == held and visible() is None)
            gitlab.publish_draft_note(config, draft[0])
        else:
            require(primary)
            if prior:
                gitlab.api_request(config, f"/notes/{prior[0]}", {"body": body}, method="PUT")
            else:
                gitlab.api_request(config, "/notes", {"body": body})
        confirmed = visible()
        require(confirmed and confirmed[1] == body and (not prior or confirmed[0] == prior[0]))
    fresh()
    require(visible() == confirmed and marker() == held)
    gitlab.api_request(config, "", {"remove_labels": LABEL}, method="PUT")
    current, after = read_request(config, head)
    require(
        current == resource
        and after[:-1] == history
        and after[-1][3:] == ("remove", config.current_user_id)
    )
    if held:
        require(marker() == held)
        require(gitlab.delete_draft_note(config, held[0]) and marker() is None)
    return "consumed"
