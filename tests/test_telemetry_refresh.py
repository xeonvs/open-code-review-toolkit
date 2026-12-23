"""Measure request selection independently of GitLab response times."""

from unittest.mock import Mock

import pytest

from ocr_toolkit.telemetry.collection.awards import empty_awards
from ocr_toolkit.telemetry.collection.discussions import _reaction_counts
from ocr_toolkit.telemetry.collection.transport import (
    GitLabClient,
    RequestBudgetExceeded,
    RequestError,
)


def page(numbers, reacted=(), after=None):
    rows = [
        {
            "id": f"gid://gitlab/Note/{i}",
            "awardEmoji": {
                "nodes": [{"name": "thumbsup"}] if i in reacted else [],
                "pageInfo": {"hasNextPage": False},
            },
        }
        for i in numbers
    ]
    return {
        "data": {
            "project": {
                "fullPath": "group/project",
                "mergeRequest": {
                    "iid": "12",
                    "notes": {
                        "nodes": rows,
                        "pageInfo": {
                            "hasNextPage": after is not None,
                            "endCursor": after,
                        },
                    },
                },
            }
        }
    }


@pytest.mark.parametrize("size", [30, 599, 600, 601])
def test_award_limit_counts_candidates_even_without_rest(size):
    client = Mock(spec=GitLabClient)
    client.awards_graphql.side_effect = [
        page(
            range(start, min(start + 100, size + 1)),
            after=str(start) if start + 100 <= size else None,
        )
        for start in range(1, size + 1, 100)
    ]
    notes = [(i, "bot") for i in range(1, size + 1)]
    findings = [{"note_id": i} for i, _ in notes]
    counts, state = _reaction_counts(
        client, "endpoint", notes, 7, 8, findings, project_path="group/project", iid=12
    )
    assert counts["reacted_bot_notes"] == 0
    assert state == ("partial" if size > 600 else "complete")
    assert client.awards_graphql.call_count == (size + 99) // 100
    client.pages.assert_not_called()
    assert findings[0]["positive"] == 0
    assert ("positive" in findings[-1]) == (size <= 600)


@pytest.mark.parametrize("mode", ["positive", "missing", "error", "loop", "duplicate"])
def test_awards_match_rest_including_partial_lookup(mode):
    notes = [(i, "bot") for i in range(1, 103)]

    def awards(url):
        number = int(url.split("/")[-2])
        if number not in (101, 102):
            return []
        return [
            {
                "id": number,
                "name": "thumbsup" if number == 101 else "thumbsdown",
                "user": {"id": 8 if number == 101 else 9, "bot": number == 102},
            }
        ]

    def run(optimized):
        client = Mock(spec=GitLabClient)
        client.pages.side_effect = awards
        client.awards_graphql.side_effect = [
            page(range(1, 101), after="cursor"),
            RequestError(403)
            if mode == "error"
            else page(
                {"missing": [102], "duplicate": [100, 101, 102]}.get(mode, [101, 102]),
                (101, 102),
                after="cursor" if mode == "loop" else None,
            ),
        ]
        findings = [{"note_id": i} for i, _ in notes]
        result = _reaction_counts(
            client,
            "endpoint",
            notes,
            7,
            8,
            findings,
            project_path="group/project" if optimized else None,
            iid=12,
        )
        assert client.pages.call_count == (
            2 if optimized and mode in {"positive", "missing"} else 102
        )
        assert findings[-2]["positive"] == 1 and findings[-1]["negative"] == 0
        return result, findings

    assert run(True) == run(False)


def test_lookup_does_not_bypass_transport_budget():
    client = Mock(spec=GitLabClient)
    client.awards_graphql.side_effect = RequestBudgetExceeded()
    with pytest.raises(RequestBudgetExceeded):
        empty_awards(client, "group/project", 12, {1, 2})


@pytest.mark.parametrize("kind", ["DiscussionNote", "DiffNote"])
def test_note_subtypes_share_rest_ids_without_hiding_reactions(kind):
    client = Mock(spec=GitLabClient)
    first = page([1, 2], after="cursor")
    second = page([3, 4], reacted=(3,))
    rows = second["data"]["project"]["mergeRequest"]["notes"]["nodes"]
    for row in rows:
        row["id"] = row["id"].replace("/Note/", f"/{kind}/")
    client.awards_graphql.side_effect = [first, second]
    assert empty_awards(client, "group/project", 12, {1, 2, 3, 4}) == {1, 2, 4}


@pytest.mark.parametrize(
    "identity",
    ["gid://gitlab/DiffNote/1", "gid://gitlab/OtherNote/2", "gid://gitlab/DiscussionNote/02"],
)
def test_ambiguous_or_unknown_note_type_falls_back_to_rest(identity):
    client = Mock(spec=GitLabClient)
    response = page([1, 2])
    response["data"]["project"]["mergeRequest"]["notes"]["nodes"][1]["id"] = identity
    client.awards_graphql.return_value = response
    assert empty_awards(client, "group/project", 12, {1, 2}) == set()


@pytest.mark.parametrize("case", ["errors", "project", "iid", "oversize", "budget"])
def test_partial_or_misdirected_page_never_suppresses_rest(case):
    client = Mock(spec=GitLabClient)
    response = page([1, 2], after="next" if case == "budget" else None)
    project = response["data"]["project"]
    if case == "errors":
        response["errors"] = [{"message": "partial"}]
    elif case == "project":
        project["fullPath"] = "other/project"
    elif case == "iid":
        project["mergeRequest"]["iid"] = "13"
    elif case == "oversize":
        response = page(range(1, 102))
    client.awards_graphql.return_value = response
    assert empty_awards(client, "group/project", 12, {1, 2}) == set()
    client.awards_graphql.assert_called_once()
