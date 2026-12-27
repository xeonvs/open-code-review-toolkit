"""Persist and validate count-only built-in evidence action attribution."""

from __future__ import annotations

import json
import os
import stat
from collections.abc import Iterator
from contextlib import contextmanager
from fcntl import LOCK_EX, flock
from pathlib import Path
from typing import Any

from ocr_toolkit.evidence.store.atomic import atomic_write

PROBE_DIRECTORY_ENV = "_OCR_TOOLKIT_PROBE_DIRECTORY"
STARTUP_SCHEMA = "ocr.evidence-action-receipt/v5"
STORE_EVENTS = (
    "store_loaded",
    "evidence-io",
    "evidence-invalid",
    "context-io",
    "context-invalid",
)
STARTUP_EVENTS = ("process_started", *STORE_EVENTS)
STARTUP_TIMES = ("tools_list_ms", "store_ready_ms", "store_read_ms")
PROTOCOL_SCHEMA = "ocr.evidence-action-receipt/v4"
PROTOCOL_EVENTS = ("sessions_started", "initialize", "tools/list", "closed_without_calls")
ACTION_RECEIPT_SCHEMA = "ocr.evidence-action-receipt/v3"
EVIDENCE_ACTIONS = ("summary", "list", "get", "search", "coverage")
UNATTRIBUTED_ACTION = "unattributed"
ACTION_RECEIPT_BUCKETS = (*EVIDENCE_ACTIONS, UNATTRIBUTED_ACTION)
ACTION_RECEIPT_STATES = ("attempted", "completed")
MAX_ACTION_CALLS = 1_000_000_000
MAX_ACTION_RECEIPT_BYTES = 4_096
MAX_REPLY_BYTES = 2**53 - 1


def _locked_receipt_path(path: Path) -> Path:
    """Return one sibling lock path that never enters the public receipt."""

    return path.with_name(f".{path.name}.lock")


@contextmanager
def _serialized_receipt_update(path: Path, *, authoritative: bool = True) -> Iterator[None]:
    """Serialize sibling receipt updates through one private regular lock file."""

    lock_path = _locked_receipt_path(path)
    flags = os.O_CREAT | os.O_RDWR
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    descriptor = os.open(lock_path, flags, 0o600)
    try:
        metadata = os.fstat(descriptor)
        if not stat.S_ISREG(metadata.st_mode) or metadata.st_nlink != 1:
            raise OSError("evidence action receipt lock is unsafe")
        os.fchmod(descriptor, 0o600)
        flock(descriptor, LOCK_EX)
        try:
            yield
        except OSError:
            # A prior snapshot can no longer establish absence of calls.
            if authoritative:
                os.ftruncate(descriptor, 1)
            raise
    finally:
        os.close(descriptor)


def _validated_receipt(value: Any) -> dict[str, dict[str, int]] | None:
    """Reject the entire receipt if any counter violates its schema or bounds."""

    if not isinstance(value, dict):
        return None
    schema = value.get("schema_version")
    protocol = value.get("protocol")
    if schema in (PROTOCOL_SCHEMA, STARTUP_SCHEMA):
        keys = {"schema_version", "actions", "protocol"}
        if schema == STARTUP_SCHEMA:
            keys.add("startup")
            startup = value.get("startup")
            if not isinstance(startup, dict) or set(startup) != {*STARTUP_EVENTS, *STARTUP_TIMES}:
                return None
            if "usage" in value:
                keys.add("usage")
                usage = value["usage"]
                if (
                    not isinstance(usage, dict)
                    or set(usage) != {"tool_reply_bytes", "sessions_measured"}
                    or type(usage["tool_reply_bytes"]) is not int
                    or not 0 <= usage["tool_reply_bytes"] <= MAX_REPLY_BYTES
                    or type(usage["sessions_measured"]) is not int
                    or not 1 <= usage["sessions_measured"] <= MAX_ACTION_CALLS
                ):
                    return None
            if any(type(n) is not int or not 0 <= n <= MAX_ACTION_CALLS for n in startup.values()):
                return None
        if set(value) != keys:
            return None
        if not isinstance(protocol, dict) or set(protocol) != set(PROTOCOL_EVENTS):
            return None
        if any(type(n) is not int or not 0 <= n <= MAX_ACTION_CALLS for n in protocol.values()):
            return None
    elif schema != ACTION_RECEIPT_SCHEMA or set(value) != {"schema_version", "actions"}:
        return None
    counts = validate_action_counts(value.get("actions"))
    if counts is not None and protocol is not None:
        counts["protocol"] = protocol
        if schema == STARTUP_SCHEMA:
            counts["startup"] = value["startup"]
            if "usage" in value:
                counts["usage"] = value["usage"]
    return counts


def validate_action_counts(actions: object) -> dict[str, dict[str, int]] | None:
    """Validate count-only facts independently of OCR's attribution totals."""

    if not isinstance(actions, dict):
        return None
    if set(actions) != set(ACTION_RECEIPT_STATES):
        return None
    if any(not isinstance(actions[state], dict) for state in ACTION_RECEIPT_STATES):
        return None
    attempted = actions["attempted"]
    completed = actions["completed"]
    if set(attempted) != set(ACTION_RECEIPT_BUCKETS) or set(completed) != set(EVIDENCE_ACTIONS):
        return None
    counts = (*attempted.values(), *completed.values())
    if any(
        not isinstance(count, int) or isinstance(count, bool) or not 0 <= count <= MAX_ACTION_CALLS
        for count in counts
    ):
        return None
    if any(completed[action] > attempted[action] for action in EVIDENCE_ACTIONS):
        return None
    return {
        "attempted": {action: attempted[action] for action in ACTION_RECEIPT_BUCKETS},
        "completed": {action: completed[action] for action in EVIDENCE_ACTIONS},
    }


def read_receipt_snapshot(path: Path) -> dict[str, dict[str, int]] | None:
    """Read one bounded receipt or return unavailable for any unsafe shape."""

    flags = os.O_RDONLY
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    if hasattr(os, "O_NONBLOCK"):
        flags |= os.O_NONBLOCK
    descriptor = -1
    try:
        descriptor = os.open(path, flags)
        metadata = os.fstat(descriptor)
        if (
            not stat.S_ISREG(metadata.st_mode)
            or metadata.st_nlink != 1
            or stat.S_IMODE(metadata.st_mode) & 0o077
        ):
            return None
        raw = os.read(descriptor, MAX_ACTION_RECEIPT_BYTES + 1)
    except OSError:
        return None
    finally:
        if descriptor >= 0:
            os.close(descriptor)
    if len(raw) > MAX_ACTION_RECEIPT_BYTES:
        return None
    try:
        value = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError):
        return None
    return _validated_receipt(value)


def read_execution_receipt(
    path: Path,
) -> tuple[dict[str, dict[str, int]] | None, dict[str, int] | None]:
    """Separate action authority from diagnostic handshake observations."""
    snapshot = read_receipt_snapshot(path)
    if snapshot is None:
        return None, None
    protocol = snapshot.pop("protocol", None)
    snapshot.pop("startup", None)
    snapshot.pop("usage", None)
    if protocol is not None:
        try:
            lock = _locked_receipt_path(path).lstat()
        except OSError:
            protocol = None
        else:
            if (
                not stat.S_ISREG(lock.st_mode)
                or stat.S_IMODE(lock.st_mode) != 0o600
                or lock.st_nlink != 1
                or lock.st_size
            ):
                protocol = None
    return snapshot, protocol


def read_action_receipt(path: Path) -> dict[str, dict[str, int]] | None:
    """Return action counts without session diagnostics, or None for an unsafe receipt."""

    snapshot = read_receipt_snapshot(path)
    if snapshot is not None:
        snapshot.pop("protocol", None)
        snapshot.pop("startup", None)
        snapshot.pop("usage", None)
    return snapshot


def _write_receipt(path: Path, counts: dict[str, dict[str, int]]) -> None:
    """Write the compatible wire shape for the parts present in the receipt."""
    payload = {
        "schema_version": PROTOCOL_SCHEMA if "protocol" in counts else ACTION_RECEIPT_SCHEMA,
        **({"protocol": counts["protocol"]} if "protocol" in counts else {}),
        "actions": {state: counts[state] for state in ACTION_RECEIPT_STATES},
    }
    if "startup" in counts:
        payload.update(schema_version=STARTUP_SCHEMA, startup=counts["startup"])
    if "usage" in counts:
        payload["usage"] = counts["usage"]
    atomic_write(path, lambda: json.dumps(payload, sort_keys=True, separators=(",", ":")) + "\n")


def record_tool_reply_usage(path: Path, size_bytes: int) -> None:
    """Record all reply bytes at successful session exit without changing action proof."""
    if type(size_bytes) is not int or not 0 <= size_bytes <= MAX_REPLY_BYTES:
        raise ValueError("invalid evidence tool reply size")
    with _serialized_receipt_update(path, authoritative=False):
        counts = read_receipt_snapshot(path)
        if counts is None or "startup" not in counts:
            raise ValueError("tool reply has no evidence startup receipt")
        usage = counts.setdefault("usage", {})
        total = usage.get("tool_reply_bytes", 0) + size_bytes
        sessions = usage.get("sessions_measured", 0) + 1
        if total > MAX_REPLY_BYTES or sessions > counts["protocol"]["sessions_started"]:
            raise ValueError("evidence reply size exceeds the receipt bound")
        usage["tool_reply_bytes"] = total
        usage["sessions_measured"] = sessions
        _write_receipt(path, counts)


def measured_tool_reply_bytes(
    snapshot: dict[str, dict[str, int]], protocol: dict[str, int] | None
) -> int | None:
    """Require one completed measurement for every started protocol session."""
    usage = snapshot.get("usage")
    if protocol and usage and usage["sessions_measured"] == protocol["sessions_started"]:
        return usage["tool_reply_bytes"]
    return None


def record_action(
    path: Path,
    action: object,
    *,
    completed: bool = False,
    elapsed_ms: int | None = None,
    read_ms: int | None = None,
) -> None:
    """Atomically increment one attempted or completed action without retaining arguments."""

    if not isinstance(action, str) or action not in (
        *ACTION_RECEIPT_BUCKETS,
        *PROTOCOL_EVENTS,
        *STORE_EVENTS,
    ):
        raise ValueError("evidence action is outside the closed receipt enum")
    if any(
        n is not None and (type(n) is not int or not 0 <= n <= MAX_ACTION_CALLS)
        for n in (elapsed_ms, read_ms)
    ):
        raise ValueError("invalid startup duration")
    if completed and action not in EVIDENCE_ACTIONS:
        raise ValueError("evidence action is outside the closed receipt enum")
    with _serialized_receipt_update(path):
        counts = read_receipt_snapshot(path)
        try:
            path.lstat()
        except FileNotFoundError:
            exists = False
        else:
            exists = True
        if exists and counts is None:
            raise ValueError("evidence action receipt is malformed")
        if counts is None:
            counts = {
                "attempted": dict.fromkeys(ACTION_RECEIPT_BUCKETS, 0),
                "completed": dict.fromkeys(EVIDENCE_ACTIONS, 0),
            }
        state = "completed" if completed else "attempted"
        if action in PROTOCOL_EVENTS:
            state = "protocol"
            counts.setdefault(state, dict.fromkeys(PROTOCOL_EVENTS, 0))
        if action in STORE_EVENTS or action in ("sessions_started", "tools/list"):
            startup = counts.setdefault(
                "startup", dict.fromkeys((*STARTUP_EVENTS, *STARTUP_TIMES), 0)
            )
            counts.setdefault("protocol", dict.fromkeys(PROTOCOL_EVENTS, 0))
            if action == "sessions_started":
                startup["process_started"] = counts["protocol"]["sessions_started"] + 1
            elif action == "tools/list":
                startup["tools_list_ms"] = max(startup["tools_list_ms"], elapsed_ms or 0)
            else:
                state = "startup"
                startup["store_read_ms"] = max(startup["store_read_ms"], read_ms or 0)
                if action == "store_loaded":
                    startup["store_ready_ms"] = max(startup["store_ready_ms"], elapsed_ms or 0)
        if counts[state][action] >= MAX_ACTION_CALLS:
            raise ValueError("evidence action receipt exceeds the count bound")
        if completed and counts["completed"][action] >= counts["attempted"][action]:
            raise ValueError("completed evidence action has no authenticated attempt")
        counts[state][action] += 1
        _write_receipt(path, counts)
