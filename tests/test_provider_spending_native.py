"""Observe retry ownership and private spending evidence at the native HTTP boundary."""

from __future__ import annotations

import http.server
import io
import json
import os
import threading
from pathlib import Path
from urllib.parse import urlsplit

import pytest

from ocr_toolkit import cli, provider_config, review_runner
from ocr_toolkit.preflight import SUPPORTED_OCR_VERSIONS
from ocr_toolkit.review_range import ReviewRange
from tests.test_ocr_compat import load_script


@pytest.mark.parametrize(
    ("case", "protocol", "requests", "exit_code", "spending", "has_reset"),
    [
        ("nested", "openai", 6, 1, True, True),
        ("directed", "openai", 1, 1, True, True),
        ("transient", "openai", 2, 0, False, False),
        ("flat", "openai", 1, 1, False, False),
        ("flat", "anthropic", 1, 1, True, True),
        ("malformed-reset", "openai", 6, 1, True, False),
        ("ambiguous", "openai", 6, 1, False, False),
    ],
)
def test_native_http_429_retry_ownership(
    tmp_path,
    monkeypatch,
    capsys,
    qualified_native_ocr,
    case,
    protocol,
    requests,
    exit_code,
    spending,
    has_reset,
):
    binary, version = qualified_native_ocr("OCR_GITLINK_QUALIFY_BINARY")
    if version not in {"1.14.6", "1.14.9", "1.14.10", "1.14.15", *SUPPORTED_OCR_VERSIONS}:
        pytest.skip("request counts characterize the qualified OCR SDKs with measured retry counts")
    compat = load_script()
    home = tmp_path / "home"
    environment = compat.execution._isolated_probe_environment(home)
    lines = "".join(f"sample_{index} = 1\n" for index in range(20))
    repo, base, head = compat.execution._synthetic_repo(
        tmp_path, environment, baseline=lines, changed=lines.replace("= 1", "= 2")
    )
    monkeypatch.chdir(repo)

    class Peer(compat.peer._StubHandler):
        attempts: list[str] = []

        @staticmethod
        def tool_script(_request):
            return {"name": "task_done", "arguments": "{}"}, "synthetic-completion"

        def do_POST(self):
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= compat.settings.MAX_HTTP_BYTES:
                self.send_error(400)
                return
            data = self.rfile.read(size)
            request = json.loads(data)
            if request.get("tools"):
                self.attempts.append(self.path)
                if case != "transient" or len(self.attempts) == 1:
                    error = {
                        "code": "api_key_limit_exceeded",
                        "message": "api_key spending limit exceeded",
                        "extra": {
                            "reset_at": (
                                "invalid-reset-value"
                                if case == "malformed-reset"
                                else "2026-12-05T01:00:00+01:00"
                            ),
                            "private": "synthetic-private-marker",
                        },
                    }
                    if case == "transient":
                        error = {"code": "rate_limit_exceeded", "message": "Synthetic throttle"}
                    elif case == "ambiguous":
                        error["message"] = "api_key limit exceeded"
                    body = json.dumps(error if case == "flat" else {"error": error}).encode()
                    self.send_response(429)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                    if case in {"transient", "ambiguous"}:
                        self.send_header("Retry-After", "1")
                    else:
                        self.send_header("Retry-After-Ms", "1")
                    if case in {"directed", "flat"}:
                        self.send_header("x-should-retry", "false")
                    self.end_headers()
                    self.wfile.write(body)
                    return
            self.rfile = io.BytesIO(data)
            super().do_POST()

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Peer)
    thread = threading.Thread(
        target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True
    )
    thread.start()
    environment.update(
        OCR_LLM_URL=f"http://127.0.0.1:{server.server_port}"
        + ("" if protocol == "anthropic" else "/v1"),
        OCR_LLM_TOKEN="synthetic-token",
        OCR_LLM_MODEL="synthetic-model",
        OCR_LLM_PROTOCOL=protocol,
        OCR_TELEMETRY_ENABLED="false",
    )
    result, stderr = tmp_path / "result.json", tmp_path / "native.stderr"
    args = ["--from", base, "--to", head, "--effort", "low", "--no-filter", "--concurrency", "1"]
    try:
        if case == "directed":
            for name in tuple(os.environ):
                if name.startswith(("OCR_", "GIT_", "CI_")):
                    monkeypatch.delenv(name)
            for name, value in environment.items():
                monkeypatch.setenv(name, value)
            loopback = environment["OCR_LLM_URL"]
            parse_https = provider_config._parse_https_url
            monkeypatch.setattr(
                provider_config,
                "_parse_https_url",
                lambda value, name: (
                    urlsplit(loopback) if value == loopback else parse_https(value, name)
                ),
            )
            if Path(binary).name == "ocr":
                monkeypatch.setenv(
                    "PATH", os.pathsep.join((str(Path(binary).parent), environment["PATH"]))
                )
            else:
                monkeypatch.setattr(review_runner, "_resolve_ocr_binary", lambda: binary)
            report, debug = tmp_path / "review.md", tmp_path / "debug"
            status = cli.main(
                [
                    "review",
                    "--local",
                    "--result",
                    str(result),
                    "--stderr",
                    str(stderr),
                    "--report",
                    str(report),
                    "--debug-dir",
                    str(debug),
                    "--",
                    *args,
                ]
            )
            assert "Review failed" in report.read_text()
            result = debug / "raw-result.json"
        else:
            status = review_runner.run_review(
                result,
                stderr,
                [*args, "--format", "json", "--audience", "agent"],
                ocr_binary=binary,
                child_environment=environment,
                provider_trace=(home, ReviewRange(base, head)),
            )
    finally:
        server.shutdown()
        thread.join(timeout=5)
        server.server_close()

    assert status == exit_code, stderr.read_text()
    path = "/v1/messages" if protocol == "anthropic" else "/v1/chat/completions"
    assert Peer.attempts == [path] * requests
    native = json.loads(result.read_text())
    retry = native["retry_report"]
    assert retry["total_retries"] == requests - 1
    assert retry["retried_requests"] == (1 if requests > 1 else 0)
    assert retry["recovered_requests"] == (1 if case == "transient" else 0)
    [logical_request] = retry["requests"]
    assert len(logical_request["attempts"]) == requests
    if case in {"directed", "flat"}:
        assert logical_request["attempts"][0]["sdk_retry_directive"] is False
    if case in {"transient", "ambiguous"}:
        assert logical_request["attempts"][0]["retry_after_ms"] == 1000
    diagnostic = capsys.readouterr().err
    assert ("detail=spending-exhausted" in diagnostic) is spending
    assert ("reset_at=" in diagnostic) is has_reset
    assert "synthetic-private-marker" not in diagnostic and "invalid-reset-value" not in diagnostic
    if has_reset:
        assert "reset_at=2026-12-05T00:00:00Z" in diagnostic
        assert "Wait for the reported spending-limit reset" in diagnostic
    if spending:
        assert "retry_after_seconds" not in diagnostic
        if not has_reset:
            assert "Check the provider balance or raise the spending limit" in diagnostic
    if not spending and exit_code:
        assert "detail=http-rate-limited" in diagnostic
        assert "retry_after_seconds=1" in diagnostic
