"""Verify the installed built-in server in the actual native review directory."""

from __future__ import annotations

import json
import os
import selectors
import subprocess
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from ocr_toolkit.evidence.actions import read_execution_receipt
from ocr_toolkit.evidence.artifacts import EvidenceArtifacts, remove_private_artifact
from ocr_toolkit.evidence.mcp import MAX_RESPONSE_BYTES, PROTOCOL_VERSION, SERVER_NAME
from ocr_toolkit.mcp_config import BUILTIN_EVIDENCE_SERVER, MCPComposition

# OCR shares 30 seconds between Connect and ListTools.
HANDSHAKE_SECONDS = 25.0


class StartupError(Exception):
    """Expose only a fixed failure class and elapsed time."""


def _response(child: subprocess.Popen[bytes], deadline: float, request_id: int) -> dict[str, Any]:
    """Require one bounded, flushed frame while stdin is still open."""
    assert child.stdout is not None
    data = bytearray()
    with selectors.DefaultSelector() as selector:
        selector.register(child.stdout, selectors.EVENT_READ)
        while not data.endswith(b"\n"):
            remaining = deadline - time.monotonic()
            if remaining <= 0 or not selector.select(remaining):
                raise TimeoutError
            chunk = os.read(child.stdout.fileno(), 8192)
            if not chunk:
                raise EOFError
            data.extend(chunk)
            if len(data) > MAX_RESPONSE_BYTES + 1:
                raise ValueError
    response = json.loads(data)
    if (
        not isinstance(response, dict)
        or response.get("jsonrpc") != "2.0"
        or type(response.get("id")) is not int
        or response["id"] != request_id
        or "error" in response
        or not isinstance(response.get("result"), dict)
    ):
        raise ValueError
    result: dict[str, Any] = response["result"]
    return result


def _handshake(child: subprocess.Popen[bytes], deadline: float, tools: list[str]) -> None:
    assert child.stdin is not None
    child.stdin.write(
        json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": PROTOCOL_VERSION,
                    "capabilities": {},
                    "clientInfo": {"name": "ocr-toolkit-preflight", "version": "1"},
                },
            }
        ).encode()
        + b"\n"
    )
    child.stdin.flush()
    init = _response(child, deadline, 1)
    if (
        init.get("protocolVersion") != PROTOCOL_VERSION
        or not isinstance(init.get("serverInfo"), dict)
        or init["serverInfo"].get("name") != SERVER_NAME
        or not isinstance(init.get("capabilities"), dict)
        or not isinstance(init["capabilities"].get("tools"), dict)
    ):
        raise ValueError
    child.stdin.write(
        b'{"jsonrpc":"2.0","method":"notifications/initialized"}\n'
        b'{"jsonrpc":"2.0","id":2,"method":"tools/list","params":{}}\n'
    )
    child.stdin.flush()
    listing = _response(child, deadline, 2)
    definitions = listing.get("tools")
    if not isinstance(definitions, list) or "nextCursor" in listing:
        raise ValueError
    names = []
    for definition in definitions:
        if not isinstance(definition, dict) or not isinstance(definition.get("name"), str):
            raise ValueError
        names.append(definition["name"])
    if sorted(names) != sorted(tools):
        raise ValueError


@contextmanager
def _probe_receipt(artifacts: EvidenceArtifacts) -> Iterator[None]:
    """The review lock owns these paths. Never replace a prior session."""
    if os.path.lexists(artifacts.action_receipt) or os.path.lexists(artifacts.action_receipt_lock):
        raise ValueError
    try:
        yield
        counts, protocol = read_execution_receipt(artifacts.action_receipt)
        if (
            not counts
            or any(counts["attempted"].values())
            or protocol
            != {"sessions_started": 1, "initialize": 1, "tools/list": 1, "closed_without_calls": 1}
        ):
            raise ValueError
    finally:
        remove_private_artifact(artifacts.action_receipt)
        remove_private_artifact(artifacts.action_receipt_lock)


def verify_startup(
    composition: MCPComposition,
    artifacts: EvidenceArtifacts,
    cwd: Path,
    environment: dict[str, str],
) -> int:
    """Probe only the trusted stdio entry, under the exclusive review lock."""
    started = time.monotonic()
    deadline = started + HANDSHAKE_SECONDS
    cause = "protocol-error"
    try:
        server = composition.payload[BUILTIN_EVIDENCE_SERVER]
        args = server["args"]
        if server["command"] != sys.executable or args[:3] != ["-I", "-m", "ocr_toolkit.evidence"]:
            raise ValueError
        with (
            _probe_receipt(artifacts),
            subprocess.Popen(
                [server["command"], *args],
                cwd=cwd,
                env=environment,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
            ) as child,
        ):
            try:
                _handshake(child, deadline, server["tools"])
                answered = time.monotonic()
                if answered >= deadline:
                    raise TimeoutError
                assert child.stdin is not None
                child.stdin.close()
                if child.wait(timeout=2) != 0:
                    raise ChildProcessError
            finally:
                if child.poll() is None:
                    child.kill()
                    child.wait()
        return int((answered - started) * 1000)
    except TimeoutError:
        cause = "init-deadline"
    except EOFError:
        cause = "stdout-closed"
    except (OSError, subprocess.TimeoutExpired):
        cause = "process-exited"
    except (ValueError, KeyError, TypeError, RecursionError):
        pass
    elapsed = int((time.monotonic() - started) * 1000)
    raise StartupError(f"server-start-failed cause={cause} elapsed_ms={elapsed}")
