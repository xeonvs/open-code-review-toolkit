"""Measure the cache counters emitted by a qualified OCR against a local provider."""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from ocr_toolkit import review_runner
from ocr_toolkit.posting.formatting import format_token_usage_summary, summarize_result
from ocr_toolkit.posting.payloads import build_marked_note_body
from ocr_toolkit.posting.workflow import summary_with_run_marker
from ocr_toolkit.result_usage import normalize_token_usage
from ocr_toolkit.telemetry.metrics.technical import technical_summary
from ocr_toolkit.telemetry.publications import parse_publication
from tests.test_ocr_compat import load_script


def _reply(protocol, cached):
    """Complete one review with 4096 input tokens, including any cache work."""

    if protocol == "anthropic":
        usage = {"input_tokens": 4096, "output_tokens": 503}
        if cached is not None:
            usage.update(
                input_tokens=2048 if cached else 4096,
                cache_read_input_tokens=1800 if cached else 0,
                cache_creation_input_tokens=248 if cached else 0,
            )
        return {
            "id": "msg_synthetic",
            "type": "message",
            "role": "assistant",
            "model": "synthetic-model",
            "content": [{"type": "tool_use", "id": "toolu_done", "name": "task_done", "input": {}}],
            "stop_reason": "tool_use",
            "usage": usage,
        }
    if protocol == "openai-responses":
        usage = {"input_tokens": 4096, "output_tokens": 503, "total_tokens": 4599}
        if cached is not None:
            usage["input_tokens_details"] = {"cached_tokens": 1800 if cached else 0}
        return {
            "id": "resp_synthetic",
            "object": "response",
            "status": "completed",
            "model": "synthetic-model",
            "output": [
                {
                    "type": "function_call",
                    "id": "fc_done",
                    "call_id": "call_done",
                    "name": "task_done",
                    "arguments": "{}",
                    "status": "completed",
                }
            ],
            "usage": usage,
        }
    usage = {"prompt_tokens": 4096, "completion_tokens": 503, "total_tokens": 4599}
    if cached is not None:
        usage["prompt_tokens_details"] = {"cached_tokens": 1800 if cached else 0}
    message = {
        "role": "assistant",
        "tool_calls": [
            {
                "id": "call_done",
                "type": "function",
                "function": {"name": "task_done", "arguments": "{}"},
            }
        ],
    }
    return {
        "id": "chatcmpl_synthetic",
        "object": "chat.completion",
        "model": "synthetic-model",
        "choices": [{"index": 0, "message": message, "finish_reason": "tool_calls"}],
        "usage": usage,
    }


@pytest.mark.parametrize("protocol", ["openai", "anthropic", "openai-responses"])
@pytest.mark.parametrize("cached", [True, False, None], ids=["reported", "zero", "omitted"])
def test_native_cache_usage(tmp_path, monkeypatch, qualified_native_ocr, protocol, cached):
    """Compare provider usage with native JSON and the Toolkit projection."""

    binary, _version = qualified_native_ocr("OCR_GITLINK_QUALIFY_BINARY")
    compat = load_script()
    environment = compat.execution._isolated_probe_environment(tmp_path / "home")
    lines = "".join(f"sample_{index} = 1\n" for index in range(20))
    repo, base, head = compat.execution._synthetic_repo(
        tmp_path, environment, baseline=lines, changed=lines.replace("= 1", "= 2")
    )
    monkeypatch.chdir(repo)
    requests = []

    class Peer(BaseHTTPRequestHandler):
        """Serve the protocol-specific terminal tool call."""

        def do_POST(self):
            """Count only bounded model calls on the isolated endpoint."""
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= compat.settings.MAX_HTTP_BYTES or len(requests) >= 3:
                self.send_error(400)
                return
            self.rfile.read(size)
            requests.append(self.path)
            payload = json.dumps(_reply(protocol, cached)).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

    with ThreadingHTTPServer(("127.0.0.1", 0), Peer) as server:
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
        result, stderr = tmp_path / "result.json", tmp_path / "stderr"
        try:
            status = review_runner.run_review(
                result,
                stderr,
                [
                    "--from",
                    base,
                    "--to",
                    head,
                    "--effort",
                    "low",
                    "--concurrency",
                    "1",
                    "--no-filter",
                    "--format",
                    "json",
                    "--audience",
                    "agent",
                ],
                ocr_binary=binary,
                child_environment=environment,
            )
        finally:
            server.shutdown()
            thread.join(timeout=5)
    assert status == 0, stderr.read_text()[-320:]
    native = json.loads(result.read_text())
    endpoint = {
        "openai": "chat/completions",
        "anthropic": "messages",
        "openai-responses": "responses",
    }
    assert requests == ["/v1/" + endpoint[protocol]]
    summary = native["summary"]
    assert summary["files_reviewed"] == 1
    assert summary["input_tokens"] == 4096
    assert summary["output_tokens"] == 503
    assert summary["total_tokens"] == 4599
    expected = {"input": 4096, "output": 503, "total": 4599}
    if cached:
        expected["cached"] = 1800
        if protocol == "anthropic":
            expected["cache_write"] = 248
    assert summary.get("cache_read_tokens") == expected.get("cached")
    assert summary.get("cache_write_tokens") == expected.get("cache_write")
    assert normalize_token_usage(native) == expected

    note = summarize_result(
        0,
        0,
        0,
        0,
        token_usage_summary=format_token_usage_summary(native),
        review_model="synthetic-model",
    )
    published = parse_publication(build_marked_note_body(summary_with_run_marker(note, "a" * 32)))
    assert published and published["tokens"] == expected
    prices = {
        "synthetic-model": {
            "prompt": "1",
            "completion": "2",
            "input_cache_read": "0.5",
            "input_cache_write": "1.25",
        }
    }
    cost = technical_summary([published], {}, prices=prices, costs=True)["cost"]
    effect = cost["cache_effect"]
    if cached:
        # 1800 reads save 900 at the test rates. 248 writes cost an extra 62.
        assert effect["full_price_usd"] == 5102
        assert effect["cache_difference_usd"] == (838 if protocol == "anthropic" else 900)
    else:
        assert cost["estimated_usd"] == 5102
        assert effect["cache_difference_usd"] is None
