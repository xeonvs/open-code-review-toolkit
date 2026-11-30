"""Daily visible GitLab account events, independent of the selected MR population."""

from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from typing import Any

from .collection.facts import identity, instant
from .collection.transport import (
    GitLabClient,
    RequestBudgetExceeded,
    RequestError,
    RequestTimeout,
    ResponseError,
    ResponseLimit,
)
from .snapshot import TelemetryError

ACTIONS = {
    "commented on": "comments",
    "approved": "approvals",
    "opened": "opened",
    "closed": "closed",
}
FIELDS = (*ACTIONS.values(), "other")


def collect_activity(
    client: GitLabClient, bot_id: int, first: date, last: date, *, through: datetime | None = None
) -> dict[str, Any] | None:
    if through is not None:
        last = min(last, through.date())
    counts: dict[str, Counter[str]] = defaultdict(Counter)
    window = first
    width = 30
    while window <= last:
        end = window + timedelta(days=min(width, (last - window).days))
        try:
            events = client.pages(
                f"users/{bot_id}/events",
                query={
                    "after": (window - timedelta(days=1)).isoformat()
                    if window > date.min
                    else window.isoformat(),
                    "before": (end + timedelta(days=1)).isoformat(),
                },
            )
        except ResponseLimit:
            if end == window:
                return None
            width = (end - window).days // 2
            continue
        except (RequestBudgetExceeded, RequestTimeout, ResponseError):
            return None
        except RequestError as exc:
            if exc.status in {None, 403, 404, 408, 429} or (
                exc.status is not None and exc.status >= 500
            ):
                return None
            raise
        seen = {}
        for event in events:
            moment, event_id = instant(event.get("created_at")), identity(event.get("id"))
            if moment is None or event_id is None:
                return None
            if not window <= moment.date() <= end or (through is not None and moment > through):
                continue
            day = moment.date().isoformat()
            action = ACTIONS.get(str(event.get("action_name")).casefold(), "other")
            if event_id in seen:
                if seen[event_id] != (day, action):
                    return None
                continue
            seen[event_id] = day, action
            counts[day][action] += 1
        window = end + timedelta(days=1)
    return {day: dict(counts[day]) for day in sorted(counts)}


def checked_activity(raw: Any, first: date, last: date) -> dict[str, dict[str, int]] | None:
    if raw is None:
        return None
    if not isinstance(raw, dict) or len(raw) > 10_000:
        raise TelemetryError("Invalid daily account activity.")
    for day, counts in raw.items():
        parsed = date.fromisoformat(day)
        if (
            day != parsed.isoformat()
            or not first <= parsed <= last
            or not isinstance(counts, dict)
            or not counts.keys() <= set(FIELDS)
            or any(type(n) is not int or not 0 <= n <= 10_000 for n in counts.values())
        ):
            raise TelemetryError("Invalid daily account activity.")
    return raw
