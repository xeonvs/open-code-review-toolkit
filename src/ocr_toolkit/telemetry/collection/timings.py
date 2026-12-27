"""Extract bounded numeric observations from a verified GitLab job trace."""

import io
import re
from itertools import pairwise
from typing import Any, TypedDict, get_args

from ocr_toolkit.common.review_spend import (
    REVIEW_SPEND_OUTCOMES,
    REVIEW_SPEND_PREFIX,
    REVIEW_SPEND_REASONS,
    valid_review_spend_tokens,
)
from ocr_toolkit.evidence.actions import MAX_ACTION_CALLS, STARTUP_EVENTS, STARTUP_TIMES
from ocr_toolkit.reporting.model import FailureStage
from ocr_toolkit.review_runtime import BYTE_FIELDS, trace_versions, valid_runtime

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
_SPEND_PREFIX = REVIEW_SPEND_PREFIX.encode("ascii")
_SPEND = re.compile(
    rf"{re.escape(REVIEW_SPEND_PREFIX)} outcome=({'|'.join(REVIEW_SPEND_OUTCOMES)})"
    rf" reason=({'|'.join(REVIEW_SPEND_REASONS)}) tokens=(unavailable|0|[1-9][0-9]{{0,18}})"
)
_TERMINAL = ("success", "failed", "canceled", "skipped")


class ReviewSpend(TypedDict):
    outcome: str
    reason: str
    tokens: int | None


class TraceObservations(TypedDict, total=False):
    """Store independently verified job observations without retaining trace text."""

    review_runtime: dict[str, Any]
    timings: dict[str, float | int]
    review_spend: ReviewSpend


def eligible_trace(run: dict[str, Any]) -> bool:
    start, finish = instant(run.get("started_at")), instant(run.get("finished_at"))
    return bool(start and finish and start <= finish and run.get("status") in _TERMINAL)


def needs_trace(runs: list[dict[str, Any]]) -> bool:
    """Include eligible historical jobs whose earlier scan did not check versions."""

    return any(eligible_trace(run) and run.get("version_trace_checked") is not True for run in runs)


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


def _review_spend(line: str) -> ReviewSpend | None:
    if (match := _SPEND.fullmatch(line)) is None:
        return None
    outcome, reason, count = match.groups()
    tokens = None if count == "unavailable" else int(count)
    if tokens is not None and not valid_review_spend_tokens(tokens):
        return None
    return {"outcome": outcome, "reason": reason, "tokens": tokens}


def parse_trace(raw: bytes) -> TraceObservations:
    """Extract bounded observations from complete traces and omit ambiguous versions."""

    if not raw.endswith(b"\n"):
        return {}
    progress: list[str] = []
    startup: set[str] = set()
    posting: set[str] = set()
    spend: set[str] = set()
    toolkit_versions: set[str] = set()
    ocr_versions: set[str] = set()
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
        elif line == _SPEND_PREFIX or line.startswith(_SPEND_PREFIX + b" "):
            spend.add(observed.decode("ascii", errors="replace"))
        elif line.startswith((b"Successfully installed ", b"Open Code Review binary validated:")):
            installed, validated = trace_versions(observed.decode("ascii", errors="replace"))
            if len(toolkit_versions) < 2:
                # Two distinct candidates are enough to reject version attribution.
                toolkit_versions.update(sorted(installed)[:2])
            if validated and len(ocr_versions) < 2:
                ocr_versions.add(validated)
        if len(progress) + len(startup) + len(posting) + len(spend) > _MAX_OBSERVATIONS:
            return {}
    timings = {
        **_review(progress),
        **(_startup(next(iter(startup))) if len(startup) == 1 else {}),
        **(_posting(next(iter(posting))) if len(posting) == 1 else {}),
    }
    observations: TraceObservations = {}
    if timings:
        observations["timings"] = timings
    if len(spend) == 1 and (event := _review_spend(next(iter(spend)))) is not None:
        observations["review_spend"] = event
    if len(toolkit_versions) == len(ocr_versions) == 1:
        observations["review_runtime"] = {
            "toolkit": next(iter(toolkit_versions)),
            "ocr": next(iter(ocr_versions)),
            **dict.fromkeys(BYTE_FIELDS),
        }
    return observations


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


def _valid_timings(values: object) -> bool:
    return bool(
        isinstance(values, dict)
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


def _valid_review_spend(event: object) -> bool:
    return (
        isinstance(event, dict)
        and event.keys() == {"outcome", "reason", "tokens"}
        and event["outcome"] in REVIEW_SPEND_OUTCOMES
        and event["reason"] in REVIEW_SPEND_REASONS
        and (event["tokens"] is None or valid_review_spend_tokens(event["tokens"]))
    )


def valid_trace(run: dict[str, Any]) -> bool:
    """Require a terminal job identity for saved observations while accepting unscanned jobs."""

    if (
        not {"timings", "timing_job_id", "review_spend", "review_runtime", "version_trace_checked"}
        & run.keys()
    ):
        return True
    return bool(
        eligible_trace(run)
        and identity(run.get("timing_job_id"))
        and ("timings" not in run or _valid_timings(run["timings"]))
        and ("review_spend" not in run or _valid_review_spend(run["review_spend"]))
        and ("review_runtime" not in run or valid_runtime(run["review_runtime"]))
        and ("version_trace_checked" not in run or run["version_trace_checked"] is True)
    )
