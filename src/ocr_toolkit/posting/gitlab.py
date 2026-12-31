"""GitLab API access for OCR MR posting."""

from __future__ import annotations

import http.client
import io
import json
import os
import re
import secrets
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass, replace
from typing import Any

from ocr_toolkit.common.posting_timing import (
    count_gitlab_attempt,
    measure_retry_sleep,
    posting_stage,
)
from ocr_toolkit.common.provider_http import (
    DEFAULT_FORGE_API_USER_AGENT,
    FORGE_API_USER_AGENT_VARIABLE,
    resolve_forge_api_user_agent,
)
from ocr_toolkit.common.redaction import redact_sensitive
from ocr_toolkit.posting.payloads import (
    build_marked_note_body,
    note_body_budget,
    truncate_note_body,
    truncate_plain_text,
)
from ocr_toolkit.posting.settings import (
    DEFAULT_HTTP_TIMEOUT_SECONDS,
    MAX_API_ERROR_BODY_BYTES,
    MAX_API_RESPONSE_BODY_BYTES,
    MAX_INLINE_NOTE_CHARS,
    MAX_NOTE_CHARS,
    getenv,
    post_mode,
)
from ocr_toolkit.posting.transaction import PostingTransaction
from ocr_toolkit.providers.gitlab import (
    GitLabProviderError,
    _DeadlineBody,
    _NoRedirectHandler,
    _read_bounded_response,
)
from ocr_toolkit.providers.gitlab_identity import (
    GitLabIdentityError,
    fetch_current_user_identity,
    valid_discussion_id,
)
from ocr_toolkit.review_identity import effective_reviewed_sha


@dataclass(frozen=True)
class GitLabConfig:
    """GitLab API configuration derived from CI environment variables."""

    server_url: str
    project_id: str
    merge_request_iid: str
    api_token: str
    auth_header: str
    current_user_id: int | None
    current_username: str | None
    forge_api_user_agent: str = DEFAULT_FORGE_API_USER_AGENT

    @property
    def api_base(self) -> str:
        """Return the GitLab Merge Request API base URL."""

        encoded_project = urllib.parse.quote_plus(self.project_id)
        return (
            f"{self.server_url}/api/v4/projects/{encoded_project}"
            f"/merge_requests/{self.merge_request_iid}"
        )


@dataclass(frozen=True)
class GitLabWriteResult:
    """Closed outcome and recovered identity for one GitLab write call."""

    status: str
    response: Any | None = None
    http_status: int | None = None
    write_id: str | None = None
    draft_note_id: int | None = None
    discussion_id: str | None = None
    discussion_note_id: int | None = None
    create_kind: str | None = None
    expected_position: dict[str, Any] | None = None
    expected_body: str | None = None

    def __post_init__(self) -> None:
        """Reject accidental expansion of the write outcome vocabulary."""

        if self.status not in {
            "posted",
            "invalid_position",
            "definite_failure",
            "ambiguous_create",
            "write_failed",
        }:
            raise ValueError("invalid GitLab write outcome")
        if self.write_id is not None and re.fullmatch(r"[0-9a-f]{32}", self.write_id) is None:
            raise ValueError("invalid GitLab write identity")
        if self.create_kind not in {None, "draft", "discussion"}:
            raise ValueError("invalid GitLab create kind")
        if self.status in {"invalid_position", "definite_failure", "ambiguous_create"} and (
            self.create_kind is None
        ):
            raise ValueError("create outcome requires an endpoint kind")
        if self.status == "write_failed" and self.create_kind is not None:
            raise ValueError("non-create write outcome cannot carry a create kind")

    @property
    def posted(self) -> bool:
        return self.status == "posted"

    @property
    def invalid_position(self) -> bool:
        return self.status == "invalid_position"

    @property
    def definite_failure(self) -> bool:
        return self.status == "definite_failure"

    @property
    def ambiguous_create(self) -> bool:
        return self.status == "ambiguous_create"

    @property
    def write_failed(self) -> bool:
        """Retain the conservative non-create write compatibility predicate."""

        return self.status == "write_failed"


class GitLabResponseTooLarge(Exception):
    """GitLab response exceeded the bounded read budget."""


class _SameOriginRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Allow HTTPS redirects only within the configured GitLab origin."""

    def redirect_request(
        self,
        request: urllib.request.Request,
        file_pointer: Any,
        code: int,
        message: str,
        headers: Any,
        new_url: str,
    ) -> urllib.request.Request | None:
        if request.get_method() not in {"GET", "HEAD"}:
            return None
        redirected = super().redirect_request(
            request, file_pointer, code, message, headers, new_url
        )
        if redirected is None:
            return None
        try:
            original = urllib.parse.urlsplit(request.full_url)
            destination = urllib.parse.urlsplit(redirected.full_url)
            original_port = original.port or 443
            destination_port = destination.port or 443
        except ValueError:
            return None
        if (
            original.scheme.lower() != "https"
            or destination.scheme.lower() != "https"
            or original.hostname != destination.hostname
            or destination.username is not None
            or destination.password is not None
            or original_port != destination_port
        ):
            return None
        return redirected


class _DeadlineHTTPHandler(urllib.request.HTTPHandler, urllib.request.HTTPSHandler):
    """Apply a shared read deadline before urllib parses HTTP or HTTPS headers."""

    def __init__(self, deadline: float) -> None:
        super().__init__()
        self._deadline = deadline

    def do_open(
        self,
        http_class: Callable[..., http.client.HTTPConnection],
        req: urllib.request.Request,
        **http_conn_args: Any,
    ) -> Any:
        def response_with_deadline(*args: Any, **kwargs: Any) -> http.client.HTTPResponse:
            response = http.client.HTTPResponse(*args, **kwargs)
            # Install before the status line so each refill uses the remaining
            # budget, including in proxy CONNECT and interim responses.
            response.fp = io.BufferedReader(_DeadlineBody(response.fp, self._deadline))
            return response

        def connect(*args: Any, **kwargs: Any) -> http.client.HTTPConnection:
            connection = http_class(*args, **kwargs)
            connection.response_class = response_with_deadline
            return connection

        return super().do_open(connect, req, **http_conn_args)


def _open_gitlab_request(request: urllib.request.Request) -> Any:
    """Restrict same-origin HTTPS redirects to reads without a shared deadline."""

    if isinstance(request, _RetryableRequest) and request.deadline is not None:
        timeout = min(float(DEFAULT_HTTP_TIMEOUT_SECONDS), request.deadline - time.monotonic())
        if timeout <= 0:
            raise TimeoutError
        # urllib drains a followed redirect's body and reuses the initial timeout.
        opener = urllib.request.build_opener(
            _NoRedirectHandler(), _CountRequestAttempts(), _DeadlineHTTPHandler(request.deadline)
        )
        return opener.open(request, timeout=timeout)
    opener = urllib.request.build_opener(_SameOriginRedirectHandler(), _CountRequestAttempts())
    return opener.open(request, timeout=float(DEFAULT_HTTP_TIMEOUT_SECONDS))


class _RetryableRequest(urllib.request.Request):
    is_retry = False
    deadline: float | None = None


class _CountRequestAttempts(urllib.request.BaseHandler):
    """Count requests entering the HTTP transport, including actual redirect follow-ups."""

    def http_request(self, request: urllib.request.Request) -> urllib.request.Request:
        count_gitlab_attempt(retry=isinstance(request, _RetryableRequest) and request.is_retry)
        return request

    https_request = http_request


def _read_limited_response(response: Any, deadline: float) -> bytes:
    """Read a complete GitLab response within the success budget."""

    try:
        return _read_bounded_response(
            response, deadline=deadline, limit=MAX_API_RESPONSE_BODY_BYTES, label="GitLab response"
        )
    except GitLabProviderError as exc:
        raise GitLabResponseTooLarge(
            f"GitLab response exceeds {MAX_API_RESPONSE_BODY_BYTES} bytes"
        ) from exc


def _read_error_body(error: urllib.error.HTTPError, deadline: float | None) -> str | None:
    """Close the response and read a bounded error detail when a deadline is given."""

    try:
        if deadline is None or error.fp is None:
            return None
        body = _read_bounded_response(
            error.fp, deadline=deadline, limit=MAX_API_ERROR_BODY_BYTES, label="GitLab error"
        )
        return body.decode("utf-8", errors="replace")
    except (http.client.HTTPException, OSError, ValueError):
        return None
    finally:
        with suppress(http.client.HTTPException, OSError, ValueError):
            error.close()


def _error_description(body: str | None) -> str:
    if body is None:
        return "response body unavailable"
    return truncate_plain_text(redact_sensitive(body), 2_000)


def _transport_error_description(error: Exception) -> str:
    if isinstance(error, http.client.HTTPException) or (
        isinstance(error, urllib.error.URLError)
        and isinstance(error.reason, http.client.HTTPException)
    ):
        return "incomplete or invalid HTTP response"
    return redact_sensitive(str(error))


def _retry_after_seconds(header_value: str | None) -> float | None:
    """Parse a `Retry-After` header: integer seconds or an HTTP-date."""

    if not header_value:
        return None
    header_value = header_value.strip()
    if not header_value:
        return None
    try:
        return max(0.0, float(header_value))
    except ValueError:
        pass
    try:
        # email.utils handles RFC 7231 IMF-fixdate without depending on
        # locale or pulling in third-party libraries.
        from datetime import datetime, timezone
        from email.utils import parsedate_to_datetime

        when = parsedate_to_datetime(header_value)
        delta = (when - datetime.now(timezone.utc)).total_seconds()
        return max(0.0, delta)
    except (TypeError, ValueError):
        return None


def api_request_url(
    url: str,
    api_token: str,
    auth_header: str,
    data: dict[str, Any] | None = None,
    method: str = "GET",
    *,
    user_agent: str | None = None,
    read_deadline: float | None = None,
) -> Any | None:
    """Call a GitLab API URL and return parsed JSON, `{}` for empty success, or None."""

    if user_agent is None:
        user_agent = resolve_forge_api_user_agent(os.environ)
    else:
        user_agent = resolve_forge_api_user_agent({FORGE_API_USER_AGENT_VARIABLE: user_agent})
    headers = {
        auth_header: api_token,
        "Content-Type": "application/json",
        "User-Agent": user_agent,
    }

    body = json.dumps(data).encode("utf-8") if data is not None else None
    request = _RetryableRequest(url, data=body, headers=headers, method=method)

    retryable_statuses = {429, 500, 502, 503, 504}
    # Only GET is retried. GitLab note writes do not expose an idempotency
    # key here: retrying create, publish, update/resolve, or delete after a
    # lost response can duplicate notes or treat an already-completed write
    # as a failure and trigger destructive cleanup.
    max_attempts = 3 if method.upper() == "GET" else 1
    last_error: Exception | None = None

    for attempt in range(max_attempts):
        request.is_retry = attempt > 0
        retry_after: float | None = None
        deadline = time.monotonic() + DEFAULT_HTTP_TIMEOUT_SECONDS
        if read_deadline is not None:
            if time.monotonic() >= read_deadline:
                return None
            deadline = min(deadline, read_deadline)
            request.deadline = deadline
        try:
            with _open_gitlab_request(request) as response:
                raw = _read_limited_response(response, deadline).decode("utf-8")
                if not raw:
                    return {}
                return json.loads(raw)
        except urllib.error.HTTPError as exc:
            if exc.code not in retryable_statuses or attempt == max_attempts - 1:
                error_deadline = (
                    None if read_deadline is not None and 300 <= exc.code < 400 else deadline
                )
                message = _error_description(_read_error_body(exc, error_deadline))
                print(
                    f"GitLab API error {exc.code} for {method} {url}: {message}",
                    file=sys.stderr,
                )
                return None
            retry_after = _retry_after_seconds(
                exc.headers.get("Retry-After") if exc.headers is not None else None
            )
            _read_error_body(exc, None)
            last_error = exc
        except GitLabResponseTooLarge as exc:
            print(f"GitLab API response too large for {method} {url}: {exc}", file=sys.stderr)
            return None
        except (http.client.HTTPException, OSError) as exc:
            if attempt == max_attempts - 1:
                print(
                    f"GitLab API request failed for {method} {url}: "
                    f"{_transport_error_description(exc)}",
                    file=sys.stderr,
                )
                return None
            last_error = exc
        except (ValueError, RecursionError):
            print(f"GitLab API returned invalid JSON for {method} {url}.", file=sys.stderr)
            return None

        delay = (
            min(max(retry_after, 0.0), 60.0) if retry_after is not None else min(1.0 + attempt, 5.0)
        )
        if read_deadline is not None and time.monotonic() + delay >= read_deadline:
            return None
        with measure_retry_sleep():
            time.sleep(delay)

    if last_error is not None:
        print(
            f"GitLab API request failed for {method} {url}: "
            f"{_transport_error_description(last_error)}",
            file=sys.stderr,
        )
    return None


def _parse_response_body(response: bytes) -> Any:
    """Parse a GitLab response body as JSON or return `{}` for empty success."""

    if not response:
        return {}
    return json.loads(response.decode("utf-8"))


def _is_invalid_position_error(status: int, body: str) -> bool:
    """Return whether GitLab rejected an inline position without creating a note."""

    if status not in {400, 422}:
        return False
    field_pattern = r"\b(position|line_code|new_line|old_line|new_path|old_path|base_sha|head_sha|start_sha|diff|line|path)\b"
    reason_pattern = (
        r"\b(invalid|missing|not found|does not exist|can't be blank|"
        r"is required|must be a valid)\b"
    )
    return bool(re.search(rf"(?i){field_pattern}.*{reason_pattern}", body))


def api_write_url_detailed(
    url: str,
    api_token: str,
    auth_header: str,
    data: dict[str, Any],
    method: str = "POST",
    *,
    create_kind: str | None = None,
    write_id: str | None = None,
    user_agent: str | None = None,
) -> GitLabWriteResult:
    """Call one write once and classify create ambiguity without retrying."""

    if create_kind not in {None, "draft", "discussion"}:
        raise ValueError("unsupported GitLab create response kind")

    if user_agent is None:
        user_agent = resolve_forge_api_user_agent(os.environ)
    else:
        user_agent = resolve_forge_api_user_agent({FORGE_API_USER_AGENT_VARIABLE: user_agent})
    headers = {
        auth_header: api_token,
        "Content-Type": "application/json",
        "User-Agent": user_agent,
    }
    body = json.dumps(data).encode("utf-8")
    request = urllib.request.Request(url, data=body, headers=headers, method=method)

    deadline = time.monotonic() + DEFAULT_HTTP_TIMEOUT_SECONDS
    try:
        with _open_gitlab_request(request) as response:
            parsed = _parse_response_body(_read_limited_response(response, deadline))
            if create_kind == "draft":
                created_draft = created_draft_note(parsed, "inline discussion draft")
                if created_draft is None:
                    return GitLabWriteResult(
                        "ambiguous_create", write_id=write_id, create_kind=create_kind
                    )
                return GitLabWriteResult(
                    "posted",
                    created_draft.response,
                    write_id=write_id,
                    draft_note_id=created_draft.note_id,
                    create_kind="draft",
                )
            if create_kind == "discussion":
                created_discussion = created_discussion_note(parsed)
                if created_discussion is None:
                    return GitLabWriteResult(
                        "ambiguous_create", write_id=write_id, create_kind=create_kind
                    )
                return GitLabWriteResult(
                    "posted",
                    created_discussion.response,
                    write_id=write_id,
                    discussion_id=created_discussion.discussion_id,
                    discussion_note_id=created_discussion.note_id,
                    create_kind="discussion",
                )
            return GitLabWriteResult("posted", parsed)
    except urllib.error.HTTPError as exc:
        raw_body = _read_error_body(exc, deadline)
        safe_body = _error_description(raw_body)
        print(f"GitLab API error {exc.code} for {method} {url}: {safe_body}", file=sys.stderr)
        if (
            create_kind is not None
            and raw_body is not None
            and _is_invalid_position_error(exc.code, raw_body)
        ):
            return GitLabWriteResult("invalid_position", write_id=write_id, create_kind=create_kind)
        if create_kind is not None:
            status = (
                "ambiguous_create"
                if exc.code == 408 or 300 <= exc.code < 400 or 500 <= exc.code < 600
                else "definite_failure"
            )
            return GitLabWriteResult(
                status, http_status=exc.code, write_id=write_id, create_kind=create_kind
            )
        return GitLabWriteResult("write_failed", http_status=exc.code)
    except GitLabResponseTooLarge as exc:
        print(f"GitLab API response too large for {method} {url}: {exc}", file=sys.stderr)
        return GitLabWriteResult(
            "ambiguous_create" if create_kind is not None else "write_failed",
            write_id=write_id,
            create_kind=create_kind,
        )
    except (http.client.HTTPException, OSError) as exc:
        print(
            f"GitLab API request failed for {method} {url}: {_transport_error_description(exc)}",
            file=sys.stderr,
        )
        return GitLabWriteResult(
            "ambiguous_create" if create_kind is not None else "write_failed",
            write_id=write_id,
            create_kind=create_kind,
        )
    except (ValueError, RecursionError):
        print(f"GitLab API returned invalid JSON for {method} {url}.", file=sys.stderr)
        return GitLabWriteResult(
            "ambiguous_create" if create_kind is not None else "write_failed",
            write_id=write_id,
            create_kind=create_kind,
        )


def print_user_id_failure_banner(reason: str) -> None:
    """Surface a missing GitLab /user response as a posting precondition failure."""

    banner = (
        "==================================================================\n"
        "  OCR POSTING FAILED: could not resolve the current GitLab user.\n"
        f"  Reason: {reason}\n"
        "  The script cannot safely identify previous bot notes, so normal\n"
        "  review publishing is disabled before creating any GitLab notes.\n"
        "  Verify the GitLab API token has /user read access and re-run.\n"
        "=================================================================="
    )
    print(banner, file=sys.stderr)


def fetch_posting_identity(
    server_url: str, api_token: str, auth_header: str, *, user_agent: str | None = None
) -> tuple[int | None, str | None]:
    """Return the validated live GitLab id and username, or a closed failure."""

    try:
        identity = fetch_current_user_identity(
            f"{server_url}/api/v4",
            lambda url: api_request_url(
                url, api_token, auth_header, method="GET", user_agent=user_agent
            ),
        )
    except GitLabIdentityError as exc:
        print_user_id_failure_banner(str(exc))
        return None, None
    return identity.user_id, identity.username


def load_gitlab_config() -> GitLabConfig | None:
    """Load GitLab configuration and choose the correct authentication header."""

    server_url = getenv("CI_SERVER_URL", "https://gitlab.com").rstrip("/")
    project_id = getenv("CI_PROJECT_ID")
    merge_request_iid = getenv("CI_MERGE_REQUEST_IID")

    api_token = getenv("GITLAB_API_TOKEN")

    if not project_id or not merge_request_iid:
        print(
            "Not a merge request pipeline or missing GitLab CI variables.",
            file=sys.stderr,
        )
        return None

    if not api_token:
        print(
            "Missing GITLAB_API_TOKEN; a dedicated GitLab API token is required for OCR posting.",
            file=sys.stderr,
        )
        return None

    try:
        parsed_server = urllib.parse.urlsplit(server_url)
        parsed_server_port = parsed_server.port
        parsed_server_hostname = parsed_server.hostname
        parsed_server_username = parsed_server.username
        parsed_server_password = parsed_server.password
    except ValueError:
        print("CI_SERVER_URL must be an absolute HTTPS URL.", file=sys.stderr)
        return None
    if (
        parsed_server.scheme.lower() != "https"
        or not parsed_server_hostname
        or (parsed_server_port is None and parsed_server.netloc.endswith(":"))
        or parsed_server_username is not None
        or parsed_server_password is not None
        or parsed_server.query
        or parsed_server.fragment
    ):
        print("CI_SERVER_URL must be an absolute HTTPS URL.", file=sys.stderr)
        return None

    try:
        user_agent = resolve_forge_api_user_agent(os.environ)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return None

    auth_header = "PRIVATE-TOKEN"
    current_user_id, current_username = fetch_posting_identity(
        server_url, api_token, auth_header, user_agent=user_agent
    )

    return GitLabConfig(
        server_url=server_url,
        project_id=project_id,
        merge_request_iid=merge_request_iid,
        api_token=api_token,
        auth_header=auth_header,
        current_user_id=current_user_id,
        current_username=current_username,
        forge_api_user_agent=user_agent,
    )


def api_request(
    config: GitLabConfig,
    endpoint: str,
    data: dict[str, Any] | None = None,
    method: str = "POST",
    *,
    read_deadline: float | None = None,
) -> Any | None:
    """Call the GitLab MR API and return parsed JSON, `{}` for empty success, or None."""

    return api_request_url(
        url=f"{config.api_base}{endpoint}",
        api_token=config.api_token,
        auth_header=config.auth_header,
        data=data,
        method=method,
        user_agent=config.forge_api_user_agent,
        **({"read_deadline": read_deadline} if read_deadline is not None else {}),
    )


def api_get_paginated(
    config: GitLabConfig,
    endpoint: str,
    per_page: int = 100,
    max_pages: int = 10,
    *,
    read_deadline: float | None = None,
) -> list[Any] | None:
    """Fetch a bounded number of paginated GitLab API results."""

    items: list[Any] = []
    last_page_size = 0
    options = {"read_deadline": read_deadline} if read_deadline is not None else {}

    for page in range(1, max_pages + 1):
        separator = "&" if "?" in endpoint else "?"
        page_endpoint = f"{endpoint}{separator}per_page={per_page}&page={page}"
        result = api_request(config, page_endpoint, method="GET", **options)

        if result is None:
            return None

        if not isinstance(result, list):
            print(
                f"GitLab API returned an unexpected payload for {page_endpoint}.",
                file=sys.stderr,
            )
            return None

        if not result:
            return items

        items.extend(result)
        last_page_size = len(result)

        if last_page_size < per_page:
            return items

    separator = "&" if "?" in endpoint else "?"
    sentinel_endpoint = f"{endpoint}{separator}per_page={per_page}&page={max_pages + 1}"
    sentinel = api_request(config, sentinel_endpoint, method="GET", **options)
    if sentinel is None:
        return None
    if not isinstance(sentinel, list):
        print(
            f"GitLab API returned an unexpected payload for {sentinel_endpoint}.",
            file=sys.stderr,
        )
        return None
    if not sentinel:
        return items

    # Reached max_pages and confirmed at least one extra page. Operators need
    # to see this because un-fetched old bot notes will linger across runs.
    print(
        f"GitLab API pagination hit max_pages={max_pages} for {endpoint} "
        "with additional results; refusing to use an incomplete snapshot.",
        file=sys.stderr,
    )
    return None


def plain_note_id(value: Any) -> int | None:
    """Extract one exact positive note id from a regular-note response."""

    if not isinstance(value, dict):
        return None
    raw_id = value.get("id")
    if isinstance(raw_id, int) and not isinstance(raw_id, bool) and raw_id > 0:
        return raw_id
    return None


@dataclass(frozen=True)
class DraftNoteCreation:
    """Validated draft note creation response."""

    response: dict[str, Any]
    note_id: int


def draft_note_id(value: Any) -> int | None:
    """Extract draft note id from a GitLab Draft Notes API object."""

    if not isinstance(value, dict):
        return None

    raw_id = value.get("id")
    if isinstance(raw_id, bool):
        return None

    if isinstance(raw_id, int) and not isinstance(raw_id, bool) and raw_id > 0:
        return raw_id
    return None


def created_draft_note(response: Any, context: str) -> DraftNoteCreation | None:
    """Validate that a create-draft API response contains a publishable id."""

    if response is None:
        return None

    note_id = draft_note_id(response)
    if note_id is None:
        print(
            f"GitLab Draft Notes API response for {context} did not contain a usable id.",
            file=sys.stderr,
        )
        return None

    return DraftNoteCreation(response=response, note_id=note_id)


@dataclass(frozen=True)
class DiscussionNoteCreation:
    """Validated direct discussion identity needed by current-run rollback."""

    response: dict[str, Any]
    discussion_id: str
    note_id: int


def discussion_id(value: Any) -> str | None:
    """Return one endpoint-safe GitLab discussion identity."""

    return value if valid_discussion_id(value) else None


def created_discussion_note(response: Any) -> DiscussionNoteCreation | None:
    """Validate a direct-create response with one usable discussion note."""

    if not isinstance(response, dict):
        return None
    parsed_discussion_id = discussion_id(response.get("id"))
    notes = response.get("notes")
    if (
        parsed_discussion_id is None
        or not isinstance(notes, list)
        or len(notes) != 1
        or not isinstance(notes[0], dict)
    ):
        print(
            "GitLab Discussions API create response did not contain a usable identity.",
            file=sys.stderr,
        )
        return None
    note_id = notes[0].get("id")
    if isinstance(note_id, bool) or not isinstance(note_id, int) or note_id <= 0:
        print(
            "GitLab Discussions API create response did not contain a usable note id.",
            file=sys.stderr,
        )
        return None
    return DiscussionNoteCreation(response, parsed_discussion_id, note_id)


def delete_plain_note(config: GitLabConfig, note_id: int) -> bool:
    """Delete a top-level merge request note by note id."""

    response = api_request(config, f"/notes/{note_id}", method="DELETE")
    return response is not None


def update_plain_note(config: GitLabConfig, note_id: int, body: str) -> GitLabWriteResult:
    """Update one known toolkit-owned summary without retrying the write."""

    return api_write_url_detailed(
        url=f"{config.api_base}/notes/{note_id}",
        api_token=config.api_token,
        auth_header=config.auth_header,
        data={"body": build_marked_note_body(body)},
        method="PUT",
        user_agent=config.forge_api_user_agent,
    )


def approve_merge_request(config: GitLabConfig, sha: str) -> GitLabWriteResult:
    """Approve exactly one merge-request head without retrying the write."""

    return api_write_url_detailed(
        url=f"{config.api_base}/approve",
        api_token=config.api_token,
        auth_header=config.auth_header,
        data={"sha": sha},
        user_agent=config.forge_api_user_agent,
    )


def delete_discussion_note(config: GitLabConfig, discussion_id: str, note_id: int) -> bool:
    """Delete a note inside a merge request discussion thread."""

    response = api_request(config, f"/discussions/{discussion_id}/notes/{note_id}", method="DELETE")
    return response is not None


def delete_draft_note(config: GitLabConfig, draft_note_id_value: int) -> bool:
    """Delete a pending draft note owned by the authenticated user."""

    response = api_request(config, f"/draft_notes/{draft_note_id_value}", method="DELETE")
    return response is not None


def resolve_discussion(config: GitLabConfig, discussion_id: str) -> bool:
    """Mark a merge request discussion as resolved."""

    response = api_request(
        config,
        f"/discussions/{discussion_id}?resolved=true",
        method="PUT",
    )
    return response is not None


def post_note(config: GitLabConfig, body: str, fingerprint: str | None = None) -> Any | None:
    """Post a normal Merge Request note directly."""

    return api_request(
        config,
        "/notes",
        {"body": build_marked_note_body(body, fingerprint=fingerprint)},
    )


def post_draft_note(
    config: GitLabConfig,
    body: str,
    position: dict[str, Any] | None = None,
    fingerprint: str | None = None,
) -> Any | None:
    """Create a GitLab draft note.

    If position is provided, the draft note becomes an inline diff draft.
    If position is omitted, it becomes a regular MR draft note.
    """

    payload: dict[str, Any] = {
        "note": build_marked_note_body(
            body,
            fingerprint=fingerprint,
            max_chars=MAX_INLINE_NOTE_CHARS if position is not None else MAX_NOTE_CHARS,
            inline=position is not None,
        )
    }
    if position is not None:
        payload["position"] = position

    return api_request(config, "/draft_notes", payload)


def post_inline_note_detailed(
    config: GitLabConfig,
    path: str,
    line: int,
    body: str,
    refs: dict[str, str],
    fingerprint: str | None = None,
    old_path: str | None = None,
    write_id: str | None = None,
    repeat: str | None = None,
) -> GitLabWriteResult:
    """Post one direct inline note with an independent write identity."""

    write_id = write_id or secrets.token_hex(16)
    marked_body = build_marked_note_body(
        body,
        fingerprint=fingerprint,
        write_id=write_id,
        max_chars=MAX_INLINE_NOTE_CHARS,
        inline=True,
        repeat=repeat,
    )
    position = build_text_position(path, line, refs, old_path=old_path)
    result = api_write_url_detailed(
        url=f"{config.api_base}/discussions",
        api_token=config.api_token,
        auth_header=config.auth_header,
        data={"body": marked_body, "position": position},
        create_kind="discussion",
        write_id=write_id,
        user_agent=config.forge_api_user_agent,
    )
    return replace(result, expected_body=marked_body, expected_position=position)


def post_inline_draft_note_detailed(
    config: GitLabConfig,
    path: str,
    line: int,
    body: str,
    refs: dict[str, str],
    fingerprint: str | None = None,
    old_path: str | None = None,
    write_id: str | None = None,
    repeat: str | None = None,
    position: dict[str, Any] | None = None,
) -> GitLabWriteResult:
    """Create one inline draft note with an independent write identity."""

    write_id = write_id or secrets.token_hex(16)
    marked_body = build_marked_note_body(
        body,
        fingerprint=fingerprint,
        write_id=write_id,
        max_chars=MAX_INLINE_NOTE_CHARS,
        inline=True,
        repeat=repeat,
    )
    position = position or build_text_position(path, line, refs, old_path=old_path)
    result = api_write_url_detailed(
        url=f"{config.api_base}/draft_notes",
        api_token=config.api_token,
        auth_header=config.auth_header,
        data={
            "note": marked_body,
            "position": position,
        },
        create_kind="draft",
        write_id=write_id,
        user_agent=config.forge_api_user_agent,
    )
    return replace(result, expected_body=marked_body, expected_position=position)


@posting_stage("publish")
def publish_draft_note(config: GitLabConfig, draft_note_id_value: int) -> bool:
    """Publish one draft note created by this script run."""

    response = api_request(
        config,
        f"/draft_notes/{draft_note_id_value}/publish",
        method="PUT",
    )
    return response is not None


def publish_created_draft_notes(config: GitLabConfig, transaction: PostingTransaction) -> bool:
    """Publish each draft identity from this transaction at most once."""

    if post_mode() != "draft":
        return True

    for note_id in transaction.consume_drafts_for_publication():
        if not publish_draft_note(config, note_id):
            print(f"Failed to publish OCR draft note id={note_id}.", file=sys.stderr)
            return False

    return True


def post_review_note(
    config: GitLabConfig,
    body: str,
    transaction: PostingTransaction,
    fingerprint: str | None = None,
) -> Any | None:
    """Post a regular MR note using the configured posting mode."""

    if post_mode() == "draft":
        response = post_draft_note(config, body, fingerprint=fingerprint)
        created = created_draft_note(response, "MR note draft")
        if created is None:
            return None
        if not transaction.record_draft(created.note_id):
            return None
        return created.response

    response = post_note(config, body, fingerprint=fingerprint)
    note_id = plain_note_id(response)
    if note_id is None or not transaction.record_plain(note_id):
        return None
    return response


def bounded_note_text(title: str, body: str, fingerprint: str | None = None) -> str:
    """Bound the submitted regular-note body, preserving the title budget."""
    body_budget = note_body_budget(MAX_NOTE_CHARS, fingerprint)
    full_body = f"{title}\n\n{body}" if title else body
    if len(full_body) <= body_budget and len(full_body.encode("utf-8")) <= body_budget:
        return full_body

    title_overhead = len(title.encode("utf-8")) + 2 if title else 0
    content_budget = max(0, body_budget - title_overhead)
    bounded_body = truncate_note_body(body, max_chars=content_budget)
    final_body = f"{title}\n\n{bounded_body}" if title else bounded_body
    if len(final_body) > body_budget or len(final_body.encode("utf-8")) > body_budget:
        final_body = truncate_note_body(final_body, max_chars=body_budget)

    return final_body


def post_review_note_bounded(
    config: GitLabConfig,
    title: str,
    body: str,
    transaction: PostingTransaction,
    fingerprint: str | None = None,
) -> Any | None:
    """Post a bounded regular MR note using the configured posting mode."""

    return post_review_note(
        config, bounded_note_text(title, body, fingerprint), transaction, fingerprint=fingerprint
    )


def get_diff_refs(config: GitLabConfig) -> dict[str, str] | None:
    """Fetch GitLab MR diff refs for the commit reviewed by this CI job."""

    versions = api_get_paginated(config, "/versions", max_pages=20)
    if not isinstance(versions, list) or not versions:
        print(
            "GitLab MR versions are unavailable; inline comments will fall back to notes.",
            file=sys.stderr,
        )
        return None

    reviewed_head = effective_reviewed_sha(
        {
            "CI_MERGE_REQUEST_SOURCE_BRANCH_SHA": getenv("CI_MERGE_REQUEST_SOURCE_BRANCH_SHA"),
            "CI_MERGE_REQUEST_EVENT_TYPE": getenv("CI_MERGE_REQUEST_EVENT_TYPE"),
            "CI_COMMIT_SHA": getenv("CI_COMMIT_SHA"),
        }
    )
    if not reviewed_head:
        print(
            "CI MR source/head commit SHA is unavailable; inline comments will fall back to notes.",
            file=sys.stderr,
        )
        return None

    matching_version = None
    for version in versions:
        if not isinstance(version, dict):
            continue
        if str(version.get("head_commit_sha") or "") == reviewed_head:
            matching_version = version
            break

    if matching_version is None:
        print(
            "GitLab MR versions do not include the effective CI reviewed head "
            f"{reviewed_head}; "
            "inline comments will fall back to notes.",
            file=sys.stderr,
        )
        return None

    refs = {
        "base_sha": str(matching_version.get("base_commit_sha", "")),
        "start_sha": str(matching_version.get("start_commit_sha", "")),
        "head_sha": str(matching_version.get("head_commit_sha", "")),
    }

    if not all(refs.values()):
        print(
            "GitLab MR version for CI head SHA lacks complete diff refs.",
            file=sys.stderr,
        )
        return None

    return refs


def build_text_position(
    path: str,
    line: int,
    refs: dict[str, str],
    old_path: str | None = None,
) -> dict[str, Any]:
    """Build a GitLab text diff position for an added/new line."""

    return {
        "position_type": "text",
        "new_path": path,
        "old_path": old_path or path,
        "new_line": line,
        "base_sha": refs["base_sha"],
        "start_sha": refs["start_sha"],
        "head_sha": refs["head_sha"],
    }


def post_discussion(
    config: GitLabConfig,
    path: str,
    line: int,
    body: str,
    refs: dict[str, str],
    fingerprint: str | None = None,
    old_path: str | None = None,
) -> Any | None:
    """Post an inline discussion directly on a specific new-line position."""

    return api_request(
        config,
        "/discussions",
        {
            "body": build_marked_note_body(
                body,
                fingerprint=fingerprint,
                max_chars=MAX_INLINE_NOTE_CHARS,
                inline=True,
            ),
            "position": build_text_position(path, line, refs, old_path=old_path),
        },
    )


def post_draft_discussion(
    config: GitLabConfig,
    path: str,
    line: int,
    body: str,
    refs: dict[str, str],
    fingerprint: str | None = None,
    old_path: str | None = None,
) -> Any | None:
    """Create an inline draft discussion on a specific new-line position."""

    return post_draft_note(
        config,
        body,
        position=build_text_position(path, line, refs, old_path=old_path),
        fingerprint=fingerprint,
    )


def post_review_discussion(
    config: GitLabConfig,
    path: str,
    line: int,
    body: str,
    refs: dict[str, str],
    transaction: PostingTransaction,
    fingerprint: str | None = None,
    old_path: str | None = None,
    repeat: str | None = None,
    draft_position: Callable[[str, int], dict[str, Any] | None] | None = None,
    before_draft_create: Callable[[], bool] | None = None,
) -> GitLabWriteResult:
    """Post an inline discussion using the configured posting mode."""

    write_id = secrets.token_hex(16)
    if post_mode() == "draft":
        position = draft_position(path, line) if draft_position else None
        if draft_position and position is None:
            return GitLabWriteResult("invalid_position", create_kind="draft")
        if before_draft_create is not None and not before_draft_create():
            return GitLabWriteResult("write_failed")
        result = post_inline_draft_note_detailed(
            config,
            path,
            line,
            body,
            refs,
            fingerprint=fingerprint,
            old_path=old_path,
            write_id=write_id,
            repeat=repeat,
            position=position,
        )
        if result.ambiguous_create:
            from ocr_toolkit.posting.reconciliation import reconcile_ambiguous_inline_create

            result = replace(
                reconcile_ambiguous_inline_create(config, result),
                expected_body=result.expected_body,
                expected_position=result.expected_position,
            )
        if not result.posted:
            return result
        if result.draft_note_id is None or not transaction.record_draft(result.draft_note_id):
            return GitLabWriteResult("ambiguous_create", write_id=write_id, create_kind="draft")
        return result

    result = post_inline_note_detailed(
        config,
        path,
        line,
        body,
        refs,
        fingerprint=fingerprint,
        old_path=old_path,
        write_id=write_id,
        repeat=repeat,
    )
    if result.ambiguous_create:
        from ocr_toolkit.posting.reconciliation import reconcile_ambiguous_inline_create

        result = replace(
            reconcile_ambiguous_inline_create(config, result),
            expected_body=result.expected_body,
            expected_position=result.expected_position,
        )
    if not result.posted:
        return result
    if (
        result.discussion_id is None
        or result.discussion_note_id is None
        or not transaction.record_discussion(result.discussion_id, result.discussion_note_id)
    ):
        return GitLabWriteResult("ambiguous_create", write_id=write_id, create_kind="discussion")
    return result
