"""Use only proven empty GraphQL award connections to avoid REST reads."""

from __future__ import annotations

import re

from .transport import GitLabClient, RequestError, RequestTimeout, ResponseError

# A GraphQL Note can carry its concrete GitLab subtype in the global ID.
# REST addresses all three by note number, so duplicates across types conflict.
_NOTE = re.compile(r"gid://gitlab/(?:Note|DiscussionNote|DiffNote)/([1-9][0-9]{0,18})")
_CURSOR = re.compile(r"[A-Za-z0-9+/=_-]{1,1024}")


def empty_awards(client: GitLabClient, path: str, iid: int, candidates: set[int]) -> set[int]:
    """Fail back to REST for absent notes or an untrustworthy page sequence."""
    if len(candidates) < 2:
        return set()
    seen: set[int] = set()
    empty: set[int] = set()
    cursors: set[str] = set()
    after = None
    # Keep sparse lookups below the number of per-note requests and bound
    # dense lookups by the same 2,000-note ceiling as discussion collection.
    for _ in range(min(20, len(candidates) - 1)):
        try:
            result = client.awards_graphql(path, iid, after)
            if result.get("errors"):
                return set()
            project = result["data"]["project"]
            mr = project["mergeRequest"]
            if project["fullPath"] != path or mr["iid"] != str(iid):
                return set()
            notes = mr["notes"]
            rows, page = notes["nodes"], notes["pageInfo"]
            if not isinstance(rows, list) or len(rows) > 100:
                return set()
            for row in rows:
                match = _NOTE.fullmatch(row["id"])
                if not match or (number := int(match[1])) in seen:
                    return set()
                seen.add(number)
                awards = row["awardEmoji"]
                if awards["nodes"] == [] and awards["pageInfo"]["hasNextPage"] is False:
                    empty.add(number)
            if page["hasNextPage"] is False:
                return empty & candidates
            after = page["endCursor"]
            if (
                page["hasNextPage"] is not True
                or not rows
                or not _CURSOR.fullmatch(after)
                or after in cursors
            ):
                return set()
            cursors.add(after)
        except (RequestError, RequestTimeout, ResponseError, KeyError, TypeError, AttributeError):
            return set()
    return set()
