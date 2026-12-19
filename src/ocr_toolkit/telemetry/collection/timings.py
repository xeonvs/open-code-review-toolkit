"""Extract bounded numeric observations from a verified GitLab job trace."""

import io
import re
from itertools import pairwise
from typing import Any, get_args

from ocr_toolkit.evidence.actions import MAX_ACTION_CALLS, STARTUP_EVENTS, STARTUP_TIMES
from ocr_toolkit.reporting.model import FailureStage

from .facts import identity, instant, seconds

MILESTONES = ("configuration", "evidence", "subprocess", "cleanup", "reporting")
INTERVALS = {(start, end): f"review_{start}_to_{end}" for start, end in pairwise(MILESTONES)}
WAIT_FIELDS = {stage: "wait_" + stage for stage in get_args(FailureStage)}
POST_PHASES = ("snapshot", "drafts", "publish", "readback", "summary", "approval", "other")
POST_DURATIONS = ("total", *POST_PHASES, "retry_sleep")
POST_COUNTERS = ("requests", "retries", *(stage + "_requests" for stage in POST_PHASES))
DURATION_FIELDS = (
    *INTERVALS.values(),
    *WAIT_FIELDS.values(),
    "store_read",
    "store_ready",
    *("post_" + key for key in POST_DURATIONS),
)
COUNTER_FIELDS = tuple("post_" + key for key in POST_COUNTERS)
_TIMING_LIMIT = 1_000_000  # Seconds, accommodating the evidence receipt's millisecond bound.
_MAX_OBSERVATIONS = 128
_RUNNER_PREFIX = re.compile(rb"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,9})?Z 01[OE] ")
_TRACE_COLOR = re.compile(rb"\x1b\[(?:[0-9]{0,3}(?:;[0-9]{1,3}){0,3}m|0K)")
_INTEGER = r"(?:0|[1-9][0-9]{0,9})"
_PROGRESS = re.compile(
    rf"OCR progress: (?P<wait>waiting )?phase=(?P<stage>[a-z-]+)"
    rf" elapsed=(?P<elapsed>{_INTEGER})s"
    rf"(?: phase_elapsed=(?P<phase_elapsed>{_INTEGER})s)?"
    rf"(?: task=review(?:\+analysis)?(?: selected_files={_INTEGER})?"
    rf"(?: evidence_calls={_INTEGER})?)?"
)
_DURATION = r"(?:0|[1-9][0-9]{0,6})\.[0-9]"
_POSTING = re.compile(
    "OCR posting timing:"
    + "".join(rf" {key}=(?P<{key}>{_DURATION})s" for key in ("total", *POST_PHASES))
    + rf" requests=(?P<requests>{_INTEGER}) retries=(?P<retries>{_INTEGER})"
    + rf" retry_sleep=(?P<retry_sleep>{_DURATION})s"
    + "".join(rf" {key}=(?P<{key}>{_INTEGER})" for key in POST_COUNTERS[2:])
)
_STARTUP_PREFIX = "OCR evidence MCP startup:"
_STARTUP_FIELD = re.compile(rf"([a-z_-]+)=({_INTEGER})")
_TERMINAL = ("success", "failed", "canceled", "skipped")


def eligible_trace(run: dict[str, Any]) -> bool:
    start, finish = instant(run.get("started_at")), instant(run.get("finished_at"))
    return bool(start and finish and start <= finish and run.get("status") in _TERMINAL)


def needs_trace(runs: list[dict[str, Any]]) -> bool:
    return any(eligible_trace(run) and "timing_job_id" not in run for run in runs)


def _review(lines: list[str]) -> dict[str, float]:
    milestones: dict[str, int] = {}
    waits: dict[str, float] = {}
    previous = 0
    for line in lines:
        match = _PROGRESS.fullmatch(line)
        if match is None or (stage := match["stage"]) not in WAIT_FIELDS:
            return {}
        elapsed = int(match["elapsed"])
        if not previous <= elapsed <= _TIMING_LIMIT:
            return {}
        previous = elapsed
        is_wait = bool(match["wait"])
        phase = match["phase_elapsed"]
        if is_wait:
            if phase is None or (wait := int(phase)) > elapsed:
                return {}
            key = WAIT_FIELDS[stage]
            waits[key] = max(waits.get(key, 0), float(wait))
        elif phase is not None or stage not in MILESTONES or stage in milestones:
            return {}
        else:
            milestones[stage] = elapsed
    order = [MILESTONES.index(stage) for stage in milestones]
    if order != sorted(order):
        return {}
    return {
        **{
            key: float(milestones[end] - milestones[start])
            for (start, end), key in INTERVALS.items()
            if start in milestones and end in milestones
        },
        **waits,
    }


def _startup(line: str) -> dict[str, float]:
    pairs = line.removeprefix(_STARTUP_PREFIX).strip().split(" ")
    matches = [_STARTUP_FIELD.fullmatch(pair) for pair in pairs]
    fields = {match[1]: int(match[2]) for match in matches if match}
    if (
        len(fields) != len(pairs)
        or fields.keys() - {*STARTUP_EVENTS, *STARTUP_TIMES}
        or max(fields.values(), default=0) > MAX_ACTION_CALLS
    ):
        return {}
    loaded = fields.get("store_loaded", 0) > 0
    read, ready = fields.get("store_read_ms"), fields.get("store_ready_ms")
    timings = {}
    if read is not None and (
        loaded or (read > 0 and any(fields.get(key) for key in STARTUP_EVENTS[1:]))
    ):
        timings["store_read"] = read / 1000
    if ready is not None and loaded:
        timings["store_ready"] = ready / 1000
    return timings


def _consistent_posting(ticks: dict[str, int], counts: dict[str, int]) -> bool:
    return (
        max(ticks.values()) <= 10 * _TIMING_LIMIT
        and max(counts.values()) <= MAX_ACTION_CALLS
        and abs(ticks["total"] - sum(ticks[key] for key in POST_PHASES)) <= 4
        and ticks["retry_sleep"] <= ticks["total"] + 1
        and counts["requests"] == sum(counts[key] for key in POST_COUNTERS[2:])
        and counts["retries"] <= counts["requests"]
    )


def _posting(line: str) -> dict[str, float | int]:
    match = _POSTING.fullmatch(line)
    if match is None:
        return {}
    ticks = {key: int(match[key].replace(".", "")) for key in POST_DURATIONS}
    counts = {key: int(match[key]) for key in POST_COUNTERS}
    if not _consistent_posting(ticks, counts):
        return {}
    return {
        **{"post_" + key: value / 10 for key, value in ticks.items()},
        **{"post_" + key: value for key, value in counts.items()},
    }


def parse_trace(raw: bytes) -> dict[str, float | int]:
    if not raw.endswith(b"\n"):
        return {}
    progress: list[str] = []
    startup: set[str] = set()
    posting: set[str] = set()
    for wire in io.BytesIO(raw):
        line = _TRACE_COLOR.sub(b"", wire[:1024]).rstrip(b"\r\n")
        line = _RUNNER_PREFIX.sub(b"", line)
        observed = line if len(wire) <= 1024 else b""
        if line.startswith(b"OCR progress:"):
            progress.append(observed.decode("ascii", errors="replace"))
        elif line.startswith(b"OCR evidence MCP startup:"):
            startup.add(observed.decode("ascii", errors="replace"))
        elif line.startswith(b"OCR posting timing:"):
            posting.add(observed.decode("ascii", errors="replace"))
        if len(progress) + len(startup) + len(posting) > _MAX_OBSERVATIONS:
            return {}
    return {
        **_review(progress),
        **(_startup(next(iter(startup))) if len(startup) == 1 else {}),
        **(_posting(next(iter(posting))) if len(posting) == 1 else {}),
    }


def _saved_posting(values: dict[str, Any]) -> bool:
    if not any(key.startswith("post_") for key in values):
        return True
    if any("post_" + key not in values for key in (*POST_DURATIONS, *POST_COUNTERS)):
        return False
    ticks = {}
    for key in POST_DURATIONS:
        value = values["post_" + key] * 10
        if value != int(value):
            return False
        ticks[key] = int(value)
    return _consistent_posting(ticks, {key: values["post_" + key] for key in POST_COUNTERS})


def valid_timings(run: dict[str, Any]) -> bool:
    if "timings" not in run and "timing_job_id" not in run:
        return True
    if "timings" not in run:
        return eligible_trace(run) and bool(identity(run["timing_job_id"]))
    values = run.get("timings")
    return bool(
        eligible_trace(run)
        and identity(run.get("timing_job_id"))
        and isinstance(values, dict)
        and values
        and all(
            (
                key in DURATION_FIELDS
                and (value_seconds := seconds(value)) is not None
                and value_seconds <= _TIMING_LIMIT
            )
            or (key in COUNTER_FIELDS and type(value) is int and 0 <= value <= MAX_ACTION_CALLS)
            for key, value in values.items()
        )
        and _saved_posting(values)
    )
