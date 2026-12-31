"""Real TLS acquisition bounds and malformed provider-state branches."""

import ssl
import time
import urllib.error

import pytest

from ocr_toolkit.providers import gitlab, gitlab_ci, gitlab_discussions
from ocr_toolkit.providers.gitlab import GitLabProviderError
from tests.test_gitlab_provider import _GitLabHandler, _https_gitlab


@pytest.mark.parametrize(
    "reader", [gitlab._read_json, gitlab_ci._read_page, gitlab_discussions._read_page]
)
@pytest.mark.parametrize("failure", ["truncated", "late"])
def test_valid_json_after_transport_failure_never_counts(tmp_path, monkeypatch, reader, failure):
    """A complete JSON value alone proves neither EOF nor timely receipt."""
    requests = []

    def get(peer):
        requests.append(peer.path)
        peer.send_response(200)
        peer.send_header("Content-Type", "application/json")
        peer.send_header("Content-Length", "4" if failure == "truncated" else "2")
        peer.end_headers()
        peer.wfile.write(b"[]")

    monkeypatch.setattr(_GitLabHandler, "do_GET", get)
    with _https_gitlab(tmp_path) as url:
        if failure == "late":
            # Simulate the runner being descheduled across the final buffered read.
            from types import SimpleNamespace

            ticks = iter([1.0, 1.0, 7.0])
            monkeypatch.setattr(gitlab, "time", SimpleNamespace(monotonic=lambda: next(ticks, 7.0)))
            if reader is not gitlab._read_json:
                # The page readers use their own clock before delegating the body read.
                monkeypatch.setattr(gitlab_ci, "time", gitlab.time)
                monkeypatch.setattr(gitlab_discussions, "time", gitlab.time)
        with pytest.raises(GitLabProviderError):
            reader(
                url, "synthetic-token", deadline=6 if failure == "late" else time.monotonic() + 5
            )
    assert requests == ["/api/v4"]


@pytest.mark.parametrize(
    "reader",
    (gitlab._read_json, gitlab_ci._read_page, gitlab_discussions._read_page),
    ids=("metadata", "ci", "discussions"),
)
def test_provider_closes_error_response_before_propagating(tmp_path, monkeypatch, reader):
    def unavailable(peer):
        peer.send_error(503)

    monkeypatch.setattr(_GitLabHandler, "do_GET", unavailable)
    with _https_gitlab(tmp_path) as url:
        with pytest.raises(GitLabProviderError) as failure:
            reader(url, "synthetic-token", deadline=time.monotonic() + 5)
        cause = failure.value.__cause__
        assert isinstance(cause, urllib.error.HTTPError) and cause.code == 503
        assert cause.closed


def test_response_cleanup_failure_preserves_provider_error(monkeypatch):
    class BrokenResponse(urllib.error.HTTPError):
        def close(self):
            raise OSError("private close diagnostic")

    def unavailable(*args, **kwargs):
        raise BrokenResponse("https://example.invalid", 403, "private response", {}, None)

    monkeypatch.setattr(gitlab.URL_OPENER, "open", unavailable)
    with pytest.raises(GitLabProviderError, match=r"HTTP 403$") as failure:
        gitlab._read_json(
            "https://example.invalid", "synthetic-token", deadline=time.monotonic() + 5
        )
    assert isinstance(failure.value.__cause__, BrokenResponse)


@pytest.mark.parametrize(
    "mode", ("valid", "duplicate", "utf8", "type", "large", "pagination", "redirect", "http")
)
def test_ci_page_crosses_real_tls_and_enforces_wire_bounds(tmp_path, monkeypatch, mode) -> None:
    requests = []

    def get(peer):
        requests.append((peer.path, peer.headers.get("PRIVATE-TOKEN")))
        body = b'{"value":1}'
        if mode == "duplicate":
            body = b'{"value":1,"value":2}'
        elif mode == "utf8":
            body = b'"\xff"'
        elif mode == "large":
            body = b"x" * (gitlab_ci.MAX_PAGE_BYTES + 1)
        peer.send_response(302 if mode == "redirect" else 503 if mode == "http" else 200)
        peer.send_header("Content-Type", "text/html" if mode == "type" else "application/json")
        peer.send_header("Content-Length", str(len(body)))
        peer.send_header(
            "X-Next-Page", "not-a-page" if mode == "pagination" else "2" if mode == "valid" else ""
        )
        if mode == "redirect":
            peer.send_header("Location", "/must-not-receive-credentials")
        peer.end_headers()
        try:
            peer.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError, ssl.SSLError):
            pass

    monkeypatch.setattr(_GitLabHandler, "do_GET", get)
    with _https_gitlab(tmp_path) as url:
        if mode == "valid":
            assert gitlab_ci._read_page(url, "synthetic-token", deadline=time.monotonic() + 5) == (
                {"value": 1},
                True,
            )
        else:
            with pytest.raises(GitLabProviderError) as failure:
                gitlab_ci._read_page(url, "synthetic-token", deadline=time.monotonic() + 5)
            if mode in {"redirect", "http"}:
                cause = failure.value.__cause__
                assert isinstance(cause, urllib.error.HTTPError) and cause.closed
    assert requests == [("/api/v4", "synthetic-token")]


NEXT_LINK = '</must-not-receive-credentials?page=2>; rel="next"'
OTHER_LINKS = (
    '</past?page=1>; rel="first prev"; title="literal rel=next, string", </end?page=9>; rel=last'
)


@pytest.mark.parametrize(
    ("headers", "more"),
    (
        pytest.param((("Link", NEXT_LINK),), True, id="link-only"),
        pytest.param((("Link", f", ,{OTHER_LINKS}, , {NEXT_LINK}, "),), True, id="empty-members"),
        pytest.param((("X-Page", "1"), ("X-Total-Pages", "2")), True, id="pages-only"),
        pytest.param((("X-Total-Pages", "2"),), True, id="total-only"),
        pytest.param((("X-Page", "1"), ("X-Total-Pages", "1")), False, id="only-page"),
        pytest.param((("X-Page", "2"), ("X-Total-Pages", "2")), None, id="wrong-page"),
        pytest.param((("X-Page", "0"),), None, id="zero-page"),
        pytest.param((("X-Next-Page", "1"),), None, id="non-advancing"),
        pytest.param((("X-Next-Page", "3"), ("X-Total-Pages", "2")), None, id="beyond-total"),
        pytest.param((("X-Total-Pages", "2"), ("X-Next-Page", "")), None, id="conflicting-total"),
        pytest.param((("X-Total-Pages", "1"), ("Link", NEXT_LINK)), None, id="unexpected-next"),
        pytest.param((("X-Total-Pages", "2"), ("X-Total-Pages", "1")), None, id="duplicate-total"),
        pytest.param((("Link", OTHER_LINKS), ("Link", NEXT_LINK)), True, id="next-in-second-field"),
        pytest.param((("Link", OTHER_LINKS), ("X-Next-Page", "")), False, id="non-next-only"),
        pytest.param(
            (("Link", f"{OTHER_LINKS}, {NEXT_LINK}"), ("X-Next-Page", "2")),
            True,
            id="matching-signals",
        ),
        pytest.param((("X-Next-Page", ""), ("X-Next-Page", "2")), None, id="duplicate-next-page"),
        pytest.param((("Link", NEXT_LINK), ("Link", NEXT_LINK)), None, id="duplicate-next-link"),
        pytest.param((("Link", f"{NEXT_LINK}; rel=prev"),), None, id="duplicate-relation"),
        pytest.param((("Link", NEXT_LINK), ("X-Next-Page", "")), None, id="conflicting-existence"),
        pytest.param(
            (("Link", '</private-pagination-value; rel="next"'),), None, id="malformed-link"
        ),
        pytest.param((("Link", "</another-page>"),), None, id="missing-relation"),
    ),
)
def test_ci_page_interprets_pagination_headers_without_following_links(
    tmp_path, monkeypatch, headers, more
) -> None:
    """Use every Link field and reject conflicting or unparseable pagination evidence."""

    requests = []

    def get(peer):
        requests.append((peer.path, peer.headers.get("PRIVATE-TOKEN")))
        peer.send_response(200)
        peer.send_header("Content-Type", "application/json")
        for name, value in headers:
            peer.send_header(name, value)
        peer.end_headers()
        peer.wfile.write(b"[]")

    monkeypatch.setattr(_GitLabHandler, "do_GET", get)
    with _https_gitlab(tmp_path) as url:
        if more is None:
            with pytest.raises(
                GitLabProviderError, match=r"^GitLab CI outcome pagination is invalid$"
            ):
                gitlab_ci._read_page(url, "synthetic-token", deadline=time.monotonic() + 5)
        else:
            assert gitlab_ci._read_page(url, "synthetic-token", deadline=time.monotonic() + 5) == (
                [],
                more,
            )
    assert requests == [("/api/v4", "synthetic-token")]


@pytest.mark.parametrize(
    ("payload", "status", "truncated", "expected"),
    (
        pytest.param(b'{"value": 1}', 200, False, None, id="valid-download"),
        pytest.param(b'{"value": 1}', 206, False, GitLabProviderError, id="partial-transfer"),
        pytest.param(
            b'{"private-artifact-field":',
            200,
            False,
            gitlab_ci.InvalidHistoryArtifact,
            id="malformed-json",
        ),
        pytest.param(
            b'{"private-artifact-field":1,"private-artifact-field":2}',
            200,
            False,
            gitlab_ci.InvalidHistoryArtifact,
            id="duplicate-key",
        ),
        pytest.param(
            b'"private-artifact-field\xff"',
            200,
            False,
            gitlab_ci.InvalidHistoryArtifact,
            id="bad-utf8",
        ),
        pytest.param(
            b'{"private-artifact-field":', 403, False, GitLabProviderError, id="denied-download"
        ),
        pytest.param(
            b'{"private-artifact-field":', 200, True, GitLabProviderError, id="truncated-download"
        ),
    ),
)
def test_ci_page_distinguishes_invalid_artifact_content_from_download_failure(
    tmp_path, monkeypatch, payload, status, truncated, expected
) -> None:
    """Classify corrupt downloads without surfacing private artifact content."""

    def get(peer):
        peer.send_response(status)
        peer.send_header("Content-Type", "application/octet-stream")
        peer.send_header("Content-Length", str(len(payload) + int(truncated)))
        peer.end_headers()
        peer.wfile.write(payload)

    monkeypatch.setattr(_GitLabHandler, "do_GET", get)
    with _https_gitlab(tmp_path) as url:
        if expected is None:
            assert gitlab_ci._read_page(
                url, "synthetic-token", deadline=time.monotonic() + 5, artifact=True
            ) == ({"value": 1}, False)
        else:
            with pytest.raises(GitLabProviderError) as failure:
                gitlab_ci._read_page(
                    url, "synthetic-token", deadline=time.monotonic() + 5, artifact=True
                )
            assert type(failure.value) is expected
            assert "private-artifact-field" not in str(failure.value)


@pytest.mark.parametrize("token", ("", "line\nbreak", "line\rbreak", "x" * 16_385))
def test_malformed_ci_credentials_stop_before_network(monkeypatch, token) -> None:
    def forbidden(*_args, **_kwargs):
        pytest.fail("invalid credentials must not create an HTTP opener")

    monkeypatch.setattr(gitlab_ci.urllib.request, "build_opener", forbidden)
    with pytest.raises(GitLabProviderError, match="missing or malformed"):
        gitlab_ci._read_page("https://example.invalid", token, deadline=time.monotonic() + 5)


def test_ci_deadline_stops_before_network_and_network_errors_remain_closed(monkeypatch) -> None:
    with pytest.raises(GitLabProviderError, match="timed out"):
        gitlab_ci._read_page("https://example.invalid", "synthetic-token", deadline=0)

    class Unavailable:
        def open(self, *_args, **_kwargs):
            raise urllib.error.URLError("private provider diagnostic")

    monkeypatch.setattr(gitlab_ci.urllib.request, "build_opener", lambda *_args: Unavailable())
    with pytest.raises(GitLabProviderError, match=r"^GitLab CI outcome request failed$"):
        gitlab_ci._read_page(
            "https://example.invalid", "synthetic-token", deadline=time.monotonic() + 5
        )


@pytest.mark.parametrize("value", (None, True, 0, -1, "1", [], {}))
def test_ci_ids_never_coerce_malformed_provider_values(value) -> None:
    with pytest.raises(GitLabProviderError):
        gitlab_ci._positive_id(value)


@pytest.mark.parametrize("name", (None, "", "x" * 129, "bad\x00name", "bad\x7fname"))
def test_ci_names_reject_empty_oversized_and_control_values(name) -> None:
    with pytest.raises(GitLabProviderError):
        gitlab_ci._bounded_name(name)
