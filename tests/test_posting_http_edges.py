"""Http boundary failures preserve bounded delivery and prior reviewer state."""

import http.client
import io
import json
import threading
import time
import urllib.error
from contextlib import contextmanager, suppress
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from ocr_toolkit.posting import gitlab
from ocr_toolkit.posting.transaction import PostingTransaction
from tests.support import gitlab_config
from tests.test_gitlab_discussions import gitlab_peer


def _framed_response(status, body, *, missing=0, chunked=False):
    status_line = f"HTTP/1.1 {status} Fixture\r\n".encode()
    if chunked:
        frames = (
            b"Transfer-Encoding: chunked\r\n\r\n" + f"{len(body) + missing:x}\r\n".encode() + body
        )
    else:
        frames = f"Content-Length: {len(body) + missing}\r\n\r\n".encode() + body

    class Socket:
        def makefile(self, _mode):
            return io.BytesIO(status_line + frames)

    response = http.client.HTTPResponse(Socket())
    response.begin()
    return response


@contextmanager
def peer(status, payload, headers=None, *, disconnect=False):
    requests = []

    class Handler(BaseHTTPRequestHandler):
        def handle_request(self):
            requests.append(self.command)
            if disconnect:
                self.close_connection = True
                return
            self.send_response(status)
            self.send_header("Content-Length", str(len(payload)))
            for key, value in (headers or {}).items():
                self.send_header(key, value)
            self.end_headers()
            self.wfile.write(payload)

        do_GET = handle_request
        do_POST = handle_request

        def log_message(self, *args):
            pass

    with http_peer(Handler) as url:
        yield url, requests


@contextmanager
def http_peer(handler):
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=lambda: server.serve_forever(poll_interval=0.01), daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/api"
    finally:
        server.shutdown()
        thread.join(timeout=5)
        server.server_close()
        assert not thread.is_alive()


@pytest.mark.parametrize("tls", [False, True])
@pytest.mark.parametrize("phase", ["status", "headers"])
def test_shared_deadline_limits_dripping_status_and_headers(tmp_path, tls, phase):
    finished = threading.Event()
    requests = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            requests.append(self.command)
            prefix = b"HTTP/1.1 200 " if phase == "status" else b"HTTP/1.1 200 OK\r\nX-Drip: "
            with suppress(OSError):
                self.wfile.write(prefix)
                for _ in range(20):
                    if finished.wait(0.06):
                        return
                    self.wfile.write(b"x")
                suffix = b"\r\n\r\n" if phase == "headers" else b"\r\nContent-Length: 0\r\n\r\n"
                self.wfile.write(suffix)

    with gitlab_peer(tmp_path, handler=Handler) if tls else http_peer(Handler) as url:
        started = time.monotonic()
        try:
            result = gitlab.api_request_url(
                url, "synthetic-auth", "PRIVATE-TOKEN", read_deadline=started + 0.4
            )
            elapsed = time.monotonic() - started
        finally:
            finished.set()
    assert requests == ["GET"]
    assert result is None
    assert elapsed < 0.9


@pytest.mark.parametrize("tls", [False, True])
@pytest.mark.parametrize("framing", ["length", "chunked", "eof"])
def test_shared_deadline_retries_without_reading_stalled_error_body(tmp_path, tls, framing):
    requests = []
    closed = threading.Event()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            requests.append(self.command)
            if len(requests) == 1:
                self.send_response(503)
                self.send_header("Retry-After", "0")
                self.send_header("Content-Length", "10")
                self.end_headers()
                self.connection.settimeout(3)
                with suppress(OSError):
                    if not self.connection.recv(1):
                        closed.set()
                return
            body = b'{"ok":true}'
            self.send_response(200)
            if framing == "length":
                self.send_header("Content-Length", str(len(body)))
            elif framing == "chunked":
                self.send_header("Transfer-Encoding", "chunked")
                body = f"{len(body):x}\r\n".encode() + body + b"\r\n0\r\n\r\n"
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    with gitlab_peer(tmp_path, handler=Handler) if tls else http_peer(Handler) as url:
        result = gitlab.api_request_url(
            url, "synthetic-auth", "PRIVATE-TOKEN", read_deadline=time.monotonic() + 0.8
        )
        assert closed.wait(0.5)
    assert requests == ["GET", "GET"]
    assert result == {"ok": True}


@pytest.mark.parametrize(
    "status,headers,attempts,sleeps",
    [
        (404, {}, 1, []),
        (429, {}, 3, [1, 2]),
        (503, {"Retry-After": "malformed"}, 3, [1, 2]),
        (503, {"Retry-After": "120"}, 3, [60, 60]),
    ],
)
def test_terminal_http_errors_have_bounded_retries_and_redacted_diagnostics(
    monkeypatch, capsys, status, headers, attempts, sleeps
):
    observed_sleeps = []
    monkeypatch.setattr(gitlab.time, "sleep", observed_sleeps.append)
    with peer(status, b'fixture error, api_key="synthetic-sensitive-material"', headers) as (
        url,
        requests,
    ):
        assert gitlab.api_request_url(url, "synthetic-auth", "PRIVATE-TOKEN") is None
    assert requests == ["GET"] * attempts
    assert observed_sleeps == sleeps
    diagnostic = capsys.readouterr().err
    assert f"GitLab API error {status}" in diagnostic and "fixture error" in diagnostic
    assert "synthetic-sensitive-material" not in diagnostic


@pytest.mark.parametrize("method,attempts,sleeps", [("GET", 3, [1, 2]), ("POST", 1, [])])
def test_connection_lost_before_response_retries_reads_only(monkeypatch, method, attempts, sleeps):
    observed_sleeps = []
    monkeypatch.setattr(gitlab.time, "sleep", observed_sleeps.append)
    with peer(200, b"", disconnect=True) as (url, requests):
        assert gitlab.api_request_url(url, "synthetic-auth", "PRIVATE-TOKEN", method=method) is None
    assert requests == [method] * attempts and observed_sleeps == sleeps


@pytest.mark.parametrize("payload,limit", [(b"{malformed", 100), (b'{"too-long":true}', 8)])
def test_invalid_or_oversized_success_response_does_not_return_partial_json(
    monkeypatch, payload, limit
):
    monkeypatch.setattr(gitlab, "MAX_API_RESPONSE_BODY_BYTES", limit)
    with peer(200, payload) as (url, requests):
        assert gitlab.api_request_url(url, "synthetic-auth", "PRIVATE-TOKEN") is None
    assert requests == ["GET"]


@pytest.mark.parametrize("method,attempts", [("GET", 3), ("DELETE", 1)])
@pytest.mark.parametrize("chunked", [False, True])
def test_incomplete_success_response_is_not_a_confirmed_result(
    monkeypatch, capsys, method, attempts, chunked
):
    requests, sleeps = [], []

    def open_request(request):
        requests.append(request.get_method())
        return _framed_response(
            200, b'{"message":"opaque fixture text"}', missing=5, chunked=chunked
        )

    monkeypatch.setattr(gitlab, "_open_gitlab_request", open_request)
    monkeypatch.setattr(gitlab.time, "sleep", sleeps.append)
    assert (
        gitlab.api_request_url(
            "https://example.invalid/api", "token", "PRIVATE-TOKEN", method=method
        )
        is None
    )
    assert requests == [method] * attempts
    assert len(sleeps) == attempts - 1
    assert "opaque fixture text" not in capsys.readouterr().err


@pytest.mark.parametrize("status,expected", [(400, "definite_failure"), (503, "ambiguous_create")])
@pytest.mark.parametrize("chunked", [False, True])
def test_incomplete_error_body_cannot_authorize_position_fallback(
    monkeypatch, capsys, status, expected, chunked
):
    requests = []
    response = _framed_response(
        status, b'{"message":"position line is invalid"}', missing=5, chunked=chunked
    )

    def open_request(request):
        requests.append(request.get_method())
        raise urllib.error.HTTPError(
            request.full_url, status, "fixture", response.headers, response
        )

    monkeypatch.setattr(gitlab, "_open_gitlab_request", open_request)
    result = gitlab.api_write_url_detailed(
        "https://example.invalid/api",
        "token",
        "PRIVATE-TOKEN",
        {"body": "Review finding."},
        create_kind="discussion",
        write_id="a" * 32,
    )
    assert result.status == expected and not result.invalid_position
    assert requests == ["POST"] and response.closed
    diagnostic = capsys.readouterr().err
    assert (
        "response body unavailable" in diagnostic and "position line is invalid" not in diagnostic
    )


@pytest.mark.parametrize(
    "state", ["absent", "matched", "edited", "moved", "reply", "slow", "limited", "invalid_json"]
)
def test_direct_inline_create_reconciles_once_with_its_original_payload(
    monkeypatch, set_post_mode, state
):
    set_post_mode("direct")
    requests = []
    intended = {}
    config = gitlab_config()
    monkeypatch.setattr(gitlab.time, "sleep", lambda _: pytest.fail("unbounded retry"))

    def open_request(request):
        method = request.get_method()
        requests.append(method)
        if method == "POST":
            assert request.full_url == f"{config.api_base}/discussions"
            intended.update(json.loads(request.data))
            if state == "invalid_json":
                return _framed_response(201, b"[" * 2000 + b"]" * 2000)
            return _framed_response(
                201, b'{"id":"discussion-unconfirmed","notes":[{"id":999}]}', missing=7
            )
        assert request.full_url.startswith(f"{config.api_base}/discussions?")
        if state == "limited":
            raise urllib.error.HTTPError(
                request.full_url, 429, "busy", {"Retry-After": "60"}, io.BytesIO(b"{}")
            )
        if state == "slow":
            monkeypatch.setattr(gitlab.time, "monotonic", lambda: request.deadline + 1)
        root = {"id": 17, "author": {"id": 7}, "type": "DiffNote", "system": False, **intended}
        if state == "moved":
            root["position"] = {**root["position"], "new_line": 5}
        if state == "edited":
            root["body"] += " Edited."
        discussion = {
            "id": "discussion-confirmed",
            "individual_note": False,
            "notes": [{"body": "Earlier"}, root] if state == "reply" else [root],
        }
        return _framed_response(200, json.dumps([] if state == "absent" else [discussion]).encode())

    monkeypatch.setattr(gitlab, "_open_gitlab_request", open_request)
    transaction = PostingTransaction()
    result = gitlab.post_review_discussion(
        config,
        "module.py",
        4,
        "Check the new value.",
        {"base_sha": "a" * 40, "start_sha": "b" * 40, "head_sha": "c" * 40},
        transaction,
        fingerprint="d" * 32,
    )
    assert requests == ["POST", "GET"]
    assert result.expected_body == intended["body"]
    assert result.expected_position == intended["position"]
    if state in {"matched", "invalid_json"}:
        assert result.posted and (result.discussion_id, result.discussion_note_id) == (
            "discussion-confirmed",
            17,
        )
        assert transaction.discussion_note_refs == (("discussion-confirmed", 17),)
    else:
        assert result.ambiguous_create and not transaction.discussion_note_refs


@pytest.mark.parametrize("bad_page", [None, {}, "bad", [1]])
def test_pagination_cannot_turn_unknown_or_remaining_sentinel_into_complete_snapshot(
    monkeypatch, bad_page
):
    pages = iter(([{"id": 1}], [{"id": 2}], bad_page))
    calls = []

    def request(config, endpoint, method):
        calls.append(endpoint)
        return next(pages)

    monkeypatch.setattr(gitlab, "api_request", request)
    assert (
        gitlab.api_get_paginated(gitlab_config(), "/notes?sort=desc", per_page=1, max_pages=2)
        is None
    )
    assert calls == [f"/notes?sort=desc&per_page=1&page={p}" for p in (1, 2, 3)]


@pytest.mark.parametrize("page", [None, {}, "bad"])
def test_unavailable_early_page_discards_partial_snapshot(monkeypatch, page):
    pages = iter(([1], page))
    monkeypatch.setattr(gitlab, "api_request", lambda *args, **kwargs: next(pages))
    assert gitlab.api_get_paginated(gitlab_config(), "/notes", per_page=1, max_pages=3) is None
