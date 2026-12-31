"""Fail-fast checks for OCR CI before LLM review spend."""

from __future__ import annotations

import hashlib
import http.client
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, BinaryIO, Literal, NoReturn

from ocr_toolkit.common.provider_http import (
    resolve_forge_api_user_agent,
)
from ocr_toolkit.common.redaction import environment_secret_values, redact_sensitive
from ocr_toolkit.local_chatgpt import (
    LocalChatGPTError,
    auth_mode,
    native_store,
    provider_entry,
    require_supported_version,
    verify_storage_override,
)
from ocr_toolkit.native_capabilities import (
    NativeCapability,
    qualified_local_review_assets,
    require_native_inference_url,
)
from ocr_toolkit.provider_config import (
    HEADER_NAME_RE,
    ProviderConfig,
    ProviderConfigError,
    provider_config_from_environment,
    provider_endpoint_summary,
    provider_url_notice,
)
from ocr_toolkit.providers.gitlab import (
    TARGET_PROTECTION_MODE_VARIABLE,
    GitLabProviderError,
    parse_target_protection_mode,
)
from ocr_toolkit.providers.local_config import validate_local_context
from ocr_toolkit.review_identity import full_sha, validate_detached_merge_request_pipeline
from ocr_toolkit.review_model import admitted_model

HTTP_TIMEOUT_SECONDS = 30
MAX_RESPONSE_BODY_BYTES = 2_000_000
RESPONSE_READ_CHUNK_BYTES = 64 * 1024
DEFAULT_REQUEST_HEADERS = {
    "Accept": "application/json",
    "User-Agent": "open-code-review-ci-preflight/1.0",
}
RECOMMENDED_OCR_VERSION = "1.15.7"
SUPPORTED_OCR_VERSIONS = (
    "1.15.0",
    "1.15.1",
    "1.15.2",
    "1.15.3",
    "1.15.4",
    "1.15.5",
    "1.15.6",
    "1.15.7",
)
DEPRECATED_OCR_VERSIONS = ()
# Retain the public constant as the recommended pin, not as the runtime acceptance policy.
EXPECTED_OCR_VERSION = RECOMMENDED_OCR_VERSION


class PreflightError(Exception):
    """A required OCR CI preflight check failed."""


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Prevent urllib from forwarding secret headers across redirects."""

    def redirect_request(self, *_args: Any, **_kwargs: Any) -> None:
        return None


URL_OPENER = urllib.request.build_opener(_NoRedirectHandler)


def _set_response_timeout(response: Any, timeout: float) -> None:
    """Best-effort update of the underlying socket timeout before each read."""

    try:
        sock = response.fp.raw._sock
    except AttributeError:
        return
    sock.settimeout(timeout)


def _safe_url(url: str) -> str:
    """Return a URL safe for CI diagnostics."""

    try:
        parsed = urllib.parse.urlsplit(url)
    except ValueError:
        return "<invalid URL>"
    safe = parsed._replace(netloc=parsed.netloc.rsplit("@", 1)[-1], query="", fragment="")
    return redact_sensitive(urllib.parse.urlunsplit(safe))


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


def _gitlab_api_root() -> str:
    api_root = _env("CI_API_V4_URL")
    if api_root:
        return api_root.rstrip("/")

    server_url = _env("CI_SERVER_URL")
    if not server_url:
        raise PreflightError("CI_SERVER_URL or CI_API_V4_URL is required")
    return f"{server_url.rstrip('/')}/api/v4"


def _request_json(url: str, headers: dict[str, str], *, diagnostic: bool = False) -> Any:
    """Fetch bounded metadata. Optional diagnostics get one short attempt and no error body."""

    parsed_url = urllib.parse.urlsplit(url)
    if headers and (parsed_url.scheme != "https" or not parsed_url.netloc):
        raise PreflightError(f"Refusing to send credentials to non-HTTPS URL: {_safe_url(url)}")

    request_headers: dict[str, str] = dict(DEFAULT_REQUEST_HEADERS)
    for key, value in headers.items():
        if not HEADER_NAME_RE.fullmatch(key) or "\r" in value or "\n" in value:
            raise PreflightError(f"GET {_safe_url(url)} contains an invalid HTTP header")
        request_headers[key] = value

    raw_body = b""
    last_error: Exception | None = None
    deadline = time.monotonic() + (5 if diagnostic else HTTP_TIMEOUT_SECONDS)
    retryable_statuses = {408, 429, 500, 502, 503, 504}
    for attempt in range(1 if diagnostic else 3):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise PreflightError(f"GET {_safe_url(url)} timed out after {HTTP_TIMEOUT_SECONDS}s")
        request = urllib.request.Request(url, headers=request_headers, method="GET")
        try:
            with URL_OPENER.open(request, timeout=remaining) as response:
                if diagnostic and (
                    response.status != 200
                    or any(
                        value.strip()
                        for key in ("Link", "X-Next-Page", "Content-Range")
                        for value in response.headers.get_all(key, [])
                    )
                ):
                    raise PreflightError("Incomplete model metadata")
                chunks: list[bytes] = []
                total_bytes = 0
                while total_bytes < MAX_RESPONSE_BODY_BYTES:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise TimeoutError
                    _set_response_timeout(response, remaining)
                    read = response.read1 if diagnostic else response.read
                    chunk = read(
                        min(RESPONSE_READ_CHUNK_BYTES, MAX_RESPONSE_BODY_BYTES - total_bytes)
                    )
                    if not chunk:
                        break
                    chunks.append(chunk)
                    total_bytes += len(chunk)
                if total_bytes >= MAX_RESPONSE_BODY_BYTES:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise TimeoutError
                    _set_response_timeout(response, remaining)
                    if response.read(1):
                        raise PreflightError(
                            f"GET {_safe_url(url)} response exceeds {MAX_RESPONSE_BODY_BYTES} bytes"
                        )
                raw_body = b"".join(chunks)
                if diagnostic and response.length:
                    raise PreflightError("Truncated model metadata")
            break
        except urllib.error.HTTPError as exc:
            if diagnostic:
                exc.close()
                raise PreflightError("Model metadata unavailable") from None
            raw_error = exc.read(16_384).decode("utf-8", errors="replace").strip()
            if exc.code not in retryable_statuses or attempt == 2:
                detail = f": {redact_sensitive(raw_error)}" if raw_error else ""
                raise PreflightError(
                    f"GET {_safe_url(url)} failed with HTTP {exc.code}{detail}"
                ) from exc
            last_error = exc
        except TimeoutError as exc:
            if diagnostic:
                raise PreflightError("Model metadata timeout") from None
            last_error = exc
            if attempt == 2:
                raise PreflightError(
                    f"GET {_safe_url(url)} timed out after {HTTP_TIMEOUT_SECONDS}s"
                ) from exc
        except OSError as exc:
            if diagnostic:
                raise PreflightError("Model metadata unavailable") from None
            last_error = exc
            if attempt == 2:
                raise PreflightError(
                    f"GET {_safe_url(url)} failed: {redact_sensitive(str(exc))}"
                ) from exc
        sleep_seconds = min(1.0, max(0.0, deadline - time.monotonic()))
        if sleep_seconds:
            time.sleep(sleep_seconds)
    else:
        raise PreflightError(f"GET {_safe_url(url)} failed: {redact_sensitive(str(last_error))}")

    if not raw_body:
        return None

    try:
        if diagnostic:
            return json.loads(
                raw_body.decode("utf-8"),
                object_pairs_hook=_unique_metadata,
                parse_constant=_reject_metadata_constant,
            )
        return json.loads(raw_body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise PreflightError(f"GET {_safe_url(url)} returned non-JSON metadata") from exc


def _reject_metadata_constant(_value: str) -> NoReturn:
    """Reject non-JSON numeric constants anywhere in the diagnostic catalog."""

    raise PreflightError("Invalid metadata number")


def _unique_metadata(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """Reject ambiguous objects before deciding whether a model is listed."""

    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise PreflightError("Duplicate metadata field")
    return fields


def metadata_enabled() -> bool:
    """Share the existing preflight opt-in with post-failure metadata reads."""

    return _env("OCR_LLM_VALIDATE_MODEL", "false").lower() in {"true", "1", "yes", "on", "auto"}


def display_model(provider: ProviderConfig, model: str) -> str | None:
    """Repeat only an admitted configured name visible under existing validation settings."""

    if model != provider.model or not (metadata_enabled() or _is_allowed_model(model)):
        return None
    forbidden = (
        *environment_secret_values(),
        *((provider.token,) if provider.token else ()),
        *provider.request_controls.extra_headers.values(),
    )
    return admitted_model(model, forbidden=forbidden)


def model_listing(provider: ProviderConfig, model: str) -> Literal["yes", "no", "unknown"]:
    """Check one catalog without following pagination or inferring inference access."""

    try:
        payload = _request_json(
            provider.require_models_url(), provider.request_headers(), diagnostic=True
        )
    except (
        PreflightError,
        ProviderConfigError,
        http.client.HTTPException,
        ValueError,
        RecursionError,
        OSError,
    ):
        return "unknown"
    if isinstance(payload, dict):
        if (
            set(payload) - {"data", "object", "has_more"}
            or payload.get("has_more", False) is not False
        ):
            return "unknown"
        if payload.get("object", "list") != "list":
            return "unknown"
        payload = payload.get("data")
    if not isinstance(payload, list):
        return "unknown"
    listed = False
    for row in payload:
        identifier = row.get("id") if isinstance(row, dict) else None
        if not isinstance(identifier, str) or not identifier or identifier.strip() != identifier:
            return "unknown"
        listed |= identifier == model
    return "yes" if listed else "no"


def validate_gitlab_access() -> None:
    """Verify the configured bot token can read this project and MR."""

    try:
        user_agent = resolve_forge_api_user_agent(os.environ)
    except ValueError as exc:
        raise PreflightError(str(exc)) from exc
    token = _env("GITLAB_API_TOKEN")
    project_id = _env("CI_PROJECT_ID")
    mr_iid = _env("CI_MERGE_REQUEST_IID")
    if not token:
        raise PreflightError("GITLAB_API_TOKEN is required")
    if not project_id or not mr_iid:
        raise PreflightError("CI_PROJECT_ID and CI_MERGE_REQUEST_IID are required")

    api_root = _gitlab_api_root()
    project_id_encoded = urllib.parse.quote_plus(project_id)
    headers = {"PRIVATE-TOKEN": token, "User-Agent": user_agent}

    print("Validating GitLab token access to project and merge request")
    _request_json(f"{api_root}/user", headers)
    _request_json(f"{api_root}/projects/{project_id_encoded}", headers)
    _request_json(f"{api_root}/projects/{project_id_encoded}/merge_requests/{mr_iid}", headers)


def validate_gitlab_review_settings() -> None:
    """Reject unsupported MR CI identity and target policy before network or model work."""

    try:
        parse_target_protection_mode(os.environ.get(TARGET_PROTECTION_MODE_VARIABLE))
        validate_detached_merge_request_pipeline(
            os.environ, expected_source_sha=full_sha(os.environ.get("CI_COMMIT_SHA", ""))
        )
    except (GitLabProviderError, ValueError) as exc:
        raise PreflightError(str(exc)) from exc


def validate_ocr_binary(*, executable: str | None = None, announce: bool = True) -> str:
    """Verify that the external OCR binary has the supported release."""

    executable = executable or shutil.which("ocr")
    if executable is None:
        raise PreflightError(
            "Open Code Review binary 'ocr' was not found on PATH; install it separately"
        )
    try:
        completed = subprocess.run(
            [executable, "--version"],
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise PreflightError(f"Cannot run ocr --version: {redact_sensitive(str(exc))}") from exc
    output = f"{completed.stdout}\n{completed.stderr}".strip()
    if completed.returncode != 0:
        raise PreflightError(
            f"ocr --version exited {completed.returncode}: {redact_sensitive(output)}"
        )
    lines = completed.stdout.strip().splitlines()
    banner = re.fullmatch(
        r"(?:open-code-review|Open Code Review|ocr)[ \t]+v?([0-9]+\.[0-9]+\.[0-9]+)"
        r"(?P<metadata>[ \t]+.*)?",
        lines[0] if lines else "",
    )
    if banner is None or re.search(r"[0-9]+\.[0-9]+\.[0-9]+", banner["metadata"] or ""):
        raise PreflightError(
            "Unsupported Open Code Review version; expected one qualified stable version, "
            f"got {redact_sensitive(output)!r}"
        )
    version = banner.group(1)
    if version not in SUPPORTED_OCR_VERSIONS:
        raise PreflightError(
            f"Unsupported or unqualified Open Code Review version {version}. "
            f"Install a qualified patch starting at {SUPPORTED_OCR_VERSIONS[0]} "
            f"(recommended {RECOMMENDED_OCR_VERSION})."
        )
    if announce:
        print(f"Open Code Review binary validated: {version}")
    return version


def local_review_executable_qualified(
    executable: str, version: str | None, capability: NativeCapability
) -> bool:
    """Match the resolved executable's complete bytes to a qualified consumer."""

    return qualified_local_executable_identity(executable, version, capability) is not None


def qualified_local_executable_identity(
    executable: str, version: str | None, capability: NativeCapability
) -> tuple[int, str] | None:
    """Return the size and digest of an admitted consumer executable."""

    return match_local_review_asset(executable, qualified_local_review_assets(version, capability))


def stage_local_review_executable(
    executable: str, version: str | None, capability: NativeCapability, session_home: Path
) -> str | None:
    """Stage the verified bytes under the private home used for the whole review."""

    staged = stage_verified_executable(
        executable, qualified_local_review_assets(version, capability), session_home
    )
    return staged[0] if staged else None


def stage_verified_executable(
    executable: str, assets: frozenset[tuple[int, str]], session_home: Path
) -> tuple[str, tuple[int, str]] | None:
    """Return the private copy and its identity from the same read."""
    if not assets:
        return None
    staged = None
    ready = False
    try:
        with tempfile.NamedTemporaryFile(
            mode="w+b", prefix="qualified-ocr-", dir=session_home, delete=False
        ) as output:
            staged = Path(output.name)
            identity = match_local_review_asset(executable, assets, output)
            if identity is None:
                return None
            output.flush()
            os.fchmod(output.fileno(), 0o500)
        if not os.access(staged, os.X_OK):
            return None
        ready = True
        return str(staged), identity
    except OSError:
        return None
    finally:
        if staged is not None and not ready:
            # The review still owns teardown of the enclosing private home.
            try:
                staged.unlink(missing_ok=True)
            except OSError:
                pass


def match_local_review_asset(
    executable: str, assets: frozenset[tuple[int, str]], copy_to: BinaryIO | None = None
) -> tuple[int, str] | None:
    if not assets:
        return None
    descriptor = -1
    try:
        descriptor = os.open(executable, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        before = os.fstat(descriptor)
        expected = {sha256 for size, sha256 in assets if size == before.st_size}
        if not expected or not stat.S_ISREG(before.st_mode):
            return None
        with os.fdopen(descriptor, "rb", closefd=False) as stream:
            digest = hashlib.sha256()
            remaining = before.st_size
            while remaining:
                block = stream.read(min(64 * 1024, remaining))
                if not block:
                    return None
                digest.update(block)
                if copy_to is not None:
                    copy_to.write(block)
                remaining -= len(block)
            if stream.read(1):
                return None
            after = os.fstat(stream.fileno())
            named = os.stat(executable, follow_symlinks=False)
            sha256 = digest.hexdigest()
            if (
                os.path.samestat(after, named)
                and (before.st_size, before.st_mtime_ns, before.st_ctime_ns)
                == (after.st_size, after.st_mtime_ns, after.st_ctime_ns)
                and sha256 in expected
            ):
                return after.st_size, sha256
    except OSError:
        return None
    finally:
        if descriptor >= 0:
            os.close(descriptor)
    return None


def _models_url() -> str:
    try:
        return provider_config_from_environment().require_models_url()
    except ProviderConfigError as exc:
        raise PreflightError(str(exc)) from exc


def _context_length(model: dict[str, Any]) -> int:
    for key in (
        "context_length",
        "contextLength",
        "max_context_length",
        "maxContextLength",
    ):
        value = model.get(key)
        if value is None:
            continue
        try:
            parsed = int(value)
        except (TypeError, ValueError):
            continue
        if parsed > 0:
            return parsed
    return 0


def _allowed_models() -> list[str]:
    """Return exact model ids allowed without querying gateway metadata."""

    value = _env("OCR_LLM_ALLOWED_MODELS")
    if not value:
        return []
    return [item.strip() for item in value.split(",") if item.strip()]


def _is_allowed_model(model_id: str) -> bool:
    """Return whether model id is in the optional offline allowlist."""

    allowed = _allowed_models()
    if not allowed:
        return False
    return model_id in allowed


def _validate_allowed_model(model_id: str, display: str) -> bool:
    """Validate model id against the optional offline allowlist."""

    allowed = _allowed_models()
    if not allowed:
        return False
    if not _is_allowed_model(model_id):
        raise PreflightError(f"OCR_LLM_MODEL {display!r} is not listed in OCR_LLM_ALLOWED_MODELS")
    print(f"OCR model allowed by OCR_LLM_ALLOWED_MODELS: {display}")
    return True


def validate_llm_configuration() -> ProviderConfig:
    """Require all API review inputs before any provider or GitLab HTTP request."""

    try:
        provider = provider_config_from_environment()
        provider.require_inference_url()
        provider.require_token()
        provider.require_model()
    except ProviderConfigError as exc:
        raise PreflightError(str(exc)) from exc
    notice = provider_url_notice(provider)
    if notice:
        print(f"WARNING: {redact_sensitive(notice)}", file=sys.stderr)
    endpoint = provider_endpoint_summary(provider)
    if model := display_model(provider, provider.require_model()):
        endpoint += f" model={model}"
    print(redact_sensitive(endpoint))
    return provider


def validate_llm_model(provider: ProviderConfig | None = None) -> None:
    """Verify the selected model exists in OpenAI-compatible metadata."""

    try:
        provider = provider or provider_config_from_environment()
        model_id = provider.require_model()
    except ProviderConfigError as exc:
        raise PreflightError(str(exc)) from exc
    display = display_model(provider, model_id) or "[withheld]"
    allowlist_matched = _validate_allowed_model(model_id, display)

    validate_mode = _env("OCR_LLM_VALIDATE_MODEL", "false").lower()
    if validate_mode in {"false", "0", "no", "off"}:
        print("OCR LLM /models validation disabled by OCR_LLM_VALIDATE_MODEL=false")
        return
    if not metadata_enabled():
        raise PreflightError("OCR_LLM_VALIDATE_MODEL must be true, false, or auto")

    try:
        headers = provider.request_headers()
    except ProviderConfigError as exc:
        raise PreflightError(str(exc)) from exc

    print("Validating OCR model against LLM gateway metadata")
    try:
        models_url = provider.require_models_url()
    except ProviderConfigError as exc:
        if validate_mode == "auto" and allowlist_matched:
            print(
                "OCR LLM /models URL unavailable; continuing because "
                f"OCR_LLM_MODEL is allowlisted: {redact_sensitive(str(exc))}",
                file=sys.stderr,
            )
            return
        raise PreflightError(str(exc)) from exc
    try:
        payload = _request_json(models_url, headers)
    except PreflightError as exc:
        if validate_mode == "auto" and allowlist_matched:
            print(
                "OCR LLM /models validation unavailable; continuing because "
                f"OCR_LLM_MODEL is allowlisted: {redact_sensitive(str(exc))}",
                file=sys.stderr,
            )
            return
        raise
    items = payload.get("data") if isinstance(payload, dict) else payload
    if not isinstance(items, list):
        raise PreflightError("LLM /models response is not a model list")

    matched_model = next(
        (item for item in items if isinstance(item, dict) and item.get("id") == model_id),
        None,
    )
    if matched_model is None:
        raise PreflightError(f"Gateway model {display!r} was not found in /models")

    context_length = _context_length(matched_model)
    if context_length <= 0:
        print(f"LLM model validated: {display} context_length=unknown")
        return
    print(f"LLM model validated: {display} context_length={context_length}")


def main(*, local: bool = False) -> int:
    """Run all fail-fast checks."""

    try:
        mode = auth_mode(os.environ, local=local)
        if local:
            try:
                validate_local_context(os.environ)
            except ValueError as exc:
                raise PreflightError(str(exc)) from exc
        if mode == "chatgpt":
            provider_entry(os.environ)
        provider = validate_llm_configuration() if mode == "api-key" else None
        binary = None
        if mode == "chatgpt" and os.environ.get("OCR_HOME"):
            candidate = shutil.which("ocr")
            if candidate is None:
                raise PreflightError("Cannot locate OCR for native storage validation.")
            try:
                binary = str(Path(candidate).resolve(strict=True))
            except (OSError, RuntimeError):
                raise PreflightError("Cannot resolve OCR for native storage validation.") from None
        version = (
            validate_ocr_binary(executable=binary) if binary is not None else validate_ocr_binary()
        )
        if provider is not None:
            try:
                require_native_inference_url(version, provider.require_inference_url())
            except ValueError as exc:
                raise PreflightError(str(exc)) from exc
        if mode == "chatgpt":
            require_supported_version(version)
            if binary is not None:
                verify_storage_override(binary)
            native_store(os.environ)
            print(
                "Local ChatGPT preflight: native auth store metadata validated; "
                "OCR checks account, plan permission, and expiry on actual use. "
                "No sign-in or model request was made."
            )
            return 0
        if not local:
            validate_gitlab_review_settings()
            validate_gitlab_access()
        validate_llm_model(provider)
    except (PreflightError, LocalChatGPTError) as exc:
        print(f"OCR preflight failed: {redact_sensitive(str(exc))}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
