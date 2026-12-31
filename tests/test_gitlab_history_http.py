"""Exercise bounded GitLab reads through the real TLS and urllib transport."""

import http.client
import io
import ssl
import time
from types import SimpleNamespace

import pytest

from ocr_toolkit.posting import gitlab as posting_gitlab
from ocr_toolkit.providers import gitlab as provider_gitlab
from tests.test_gitlab_provider import _GitLabHandler, _https_gitlab


@pytest.mark.parametrize("bounded", [False, True])
def test_posting_redirect_with_shared_deadline(tmp_path, monkeypatch, capsys, bounded):
    requests = []

    def get(peer):
        requests.append((peer.path, peer.headers.get("PRIVATE-TOKEN")))
        if peer.path == "/api/v4":
            peer.send_response(302)
            peer.send_header("Location", "/notes")
            body = b"redirect response detail"
        else:
            peer.send_response(200)
            body = b"[]"
        peer.send_header("Content-Length", str(len(body)))
        peer.end_headers()
        peer.wfile.write(body)

    monkeypatch.setattr(_GitLabHandler, "do_GET", get)
    with _https_gitlab(tmp_path) as url:
        result = posting_gitlab.api_request_url(
            url,
            "synthetic-token",
            "PRIVATE-TOKEN",
            read_deadline=time.monotonic() + 5 if bounded else None,
        )

    if bounded:
        assert result is None
        assert requests == [("/api/v4", "synthetic-token")]
        stderr = capsys.readouterr().err
        assert "GitLab API error 302" in stderr
        assert "redirect response detail" not in stderr
    else:
        assert result == []
        assert requests == [("/api/v4", "synthetic-token"), ("/notes", "synthetic-token")]


@pytest.mark.parametrize("slow_part", [None, "chunk-size", "trailers"])
def test_gitlab_shared_deadline_bounds_chunk_framing(tmp_path, monkeypatch, slow_part):
    requests = []

    def get(peer):
        requests.append(peer.path)
        peer.send_response(200)
        peer.send_header("Transfer-Encoding", "chunked")
        peer.end_headers()
        try:
            if slow_part == "chunk-size":
                peer.wfile.write(b"1;")
                for _ in range(12):
                    time.sleep(0.1)
                    peer.wfile.write(b"x")
                peer.wfile.write(b"\r\n")
            else:
                peer.wfile.write(b"1\r\n")
            peer.wfile.write(b"[\r\n1\r\n]\r\n0\r\n")
            if slow_part == "trailers":
                for _ in range(12):
                    time.sleep(0.1)
                    peer.wfile.write(b"X-Trailer: ok\r\n")
            peer.wfile.write(b"X-Complete: yes\r\n\r\n")
        except (BrokenPipeError, ConnectionResetError, ssl.SSLError):
            pass

    monkeypatch.setattr(_GitLabHandler, "do_GET", get)
    with _https_gitlab(tmp_path) as url:
        started = time.monotonic()
        if slow_part is None:
            assert provider_gitlab._read_json(url, "synthetic-token", deadline=started + 5) == []
        else:
            with pytest.raises(provider_gitlab.GitLabProviderError) as failure:
                provider_gitlab._read_json(url, "synthetic-token", deadline=started + 0.5)
            assert isinstance(failure.value.__cause__, TimeoutError)
            # Each delay is below the initial timeout. A per-operation timeout
            # alone would let the peer finish, over 1.2 seconds after dispatch.
            assert time.monotonic() - started < 0.95
    assert requests == ["/api/v4"]


@pytest.mark.parametrize(
    ("trailer_section", "complete"),
    [
        (b"\r\n", True),
        (b"X-Complete: yes\r\n\r\n", True),
        (b"", False),
        (b"X-Complete: yes\r\n", False),
        (b"X-Complete: yes\r", False),
    ],
)
def test_gitlab_requires_complete_chunk_trailers(tmp_path, monkeypatch, trailer_section, complete):
    def get(peer):
        peer.send_response(200)
        peer.send_header("Transfer-Encoding", "chunked")
        peer.end_headers()
        peer.wfile.write(b'7\r\n{"x":1}\r\n0\r\n' + trailer_section)

    monkeypatch.setattr(_GitLabHandler, "do_GET", get)
    with _https_gitlab(tmp_path) as url:
        deadline = time.monotonic() + 5
        if complete:
            assert provider_gitlab._read_json(url, "synthetic-token", deadline=deadline) == {"x": 1}
        else:
            with pytest.raises(provider_gitlab.GitLabProviderError) as failure:
                provider_gitlab._read_json(url, "synthetic-token", deadline=deadline)
            assert isinstance(failure.value.__cause__, http.client.IncompleteRead)


def test_chunk_deadline_expires_before_refill(monkeypatch):
    class Wire:
        def makefile(self, _mode):
            return io.BufferedReader(
                io.BytesIO(
                    b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n2\r\n[]\r\n0\r\n\r\n"
                )
            )

    # The first check enters the read with time left. The scheduler consumes
    # that time before the socket buffer can be refilled.
    ticks = iter([0.0, 2.0])
    monkeypatch.setattr(provider_gitlab, "time", SimpleNamespace(monotonic=lambda: next(ticks)))
    with http.client.HTTPResponse(Wire()) as response:
        response.begin()
        with pytest.raises(TimeoutError):
            provider_gitlab._read_bounded_response(
                response, deadline=1, limit=1024, label="metadata"
            )
        assert response.chunk_left is None
