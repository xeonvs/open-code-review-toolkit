"""Deterministic local model peer and strict synthetic exchange grammar."""

from __future__ import annotations

import contextlib
import http.client
import http.server
import json
import re
import threading
from collections.abc import Callable, Iterator
from typing import Any

from . import core, settings


class _StubHandler(http.server.BaseHTTPRequestHandler):
    """Deterministic OpenAI-compatible response sequence for OCR probes."""

    request_count = 0
    tokens_per_request = 2
    grouping_tokens_per_request = 2
    grouping_mode = "singletons"
    grouping_pair: tuple[str, str] | None = None
    grouping_inventories: list[list[core.GroupingInventoryEntry]] = []
    main_mode = "findings"
    comment_mode = "default"
    completion_caps: list[object] = []
    request_stages: list[str] = []
    prior_finding_semantics: set[str] = set()
    recheck_instruction_requests = 0
    capture_reasoning = False
    reasoning_requests: list[dict[str, object]] = []
    reasoning_overflow = False
    capture_controls = False
    control_requests: list[dict[str, object]] = []
    control_overflow = False
    context_reads: dict[str, tuple[str, ...]] = {}
    observed_context_reads: set[str] = set()
    observed_rules = False
    rule_marker = "#### Nullability and Reference Types"
    tool_script: Callable[[dict[str, Any]], tuple[dict[str, Any], str]] | None = None
    analysis_script: Callable[[dict[str, Any]], tuple[dict[str, Any], str]] | None = None

    @staticmethod
    def _message_contents(messages: list[Any]) -> list[str]:
        """Return only text message content from one bounded probe request."""

        return [
            content
            for message in messages
            if isinstance(message, dict) and isinstance((content := message.get("content")), str)
        ]

    @classmethod
    def _grouping_files(
        cls, messages: list[Any], *, tool: bool
    ) -> list[core.GroupingInventoryEntry]:
        """Extract one version-bound grouping inventory and retain structural evidence."""

        entries = parse_grouping_inventory(messages, tool=tool)
        cls.grouping_inventories.append(entries)
        return entries

    @classmethod
    def _is_grouping_request(cls, messages: list[Any]) -> bool:
        """Distinguish the tool-free grouping task from OCR's tool-free plan task."""

        return any(
            content.startswith(settings.GROUPING_PROMPT_PREFIX)
            and settings.GROUPING_RESPONSE_BOUNDARY in content
            for content in cls._message_contents(messages)
        )

    @classmethod
    def _review_path(cls, messages: list[Any]) -> str | None:
        """Extract the first path from OCR's public review-files XML block."""

        for content in cls._message_contents(messages):
            if match := re.search(r'<file path="([^"\r\n]+)">', content):
                return match.group(1)
        return None

    def do_POST(self) -> None:
        """Serve a bounded synthetic exchange and record only the consumed wire facts."""
        allowed_paths = {"/v1/chat/completions"}
        if type(self).capture_reasoning or type(self).capture_controls:
            allowed_paths.add("/v1/responses")
        if type(self).capture_controls:
            allowed_paths.add("/v1/messages")
        if self.path not in allowed_paths:
            self.send_error(404)
            return
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0 or length > settings.MAX_HTTP_BYTES:
            self.send_error(400)
            return
        try:
            request = json.loads(self.rfile.read(length))
        except json.JSONDecodeError:
            self.send_error(400)
            return
        if not isinstance(request, dict):
            self.send_error(400)
            return
        if type(self).capture_controls:
            if len(type(self).control_requests) < 32:
                stream = request.get("stream")
                type(self).control_requests.append(
                    {
                        "path": self.path,
                        "stream_present": "stream" in request,
                        "stream_boolean": stream if type(stream) is bool else None,
                        "stream_options_present": "stream_options" in request,
                    }
                )
            else:
                type(self).control_overflow = True
            self.send_error(400, "Synthetic request capture; no model execution")
            return
        if type(self).capture_reasoning:
            reasoning = request.get("reasoning")
            if len(type(self).reasoning_requests) < 32:
                type(self).reasoning_requests.append(
                    {
                        "path": self.path,
                        "root_present": "reasoning_effort" in request,
                        "root_effort": request.get("reasoning_effort"),
                        "nested_present": isinstance(reasoning, dict) and "effort" in reasoning,
                        "nested_effort": reasoning.get("effort")
                        if isinstance(reasoning, dict)
                        else None,
                        "summary": reasoning.get("summary")
                        if isinstance(reasoning, dict)
                        else None,
                    }
                )
            else:
                type(self).reasoning_overflow = True
            self.send_error(400, "Synthetic request capture; no model execution")
            return
        type(self).completion_caps.append(request.get("max_completion_tokens"))
        messages = request.get("messages")
        if not isinstance(messages, list):
            self.send_error(400)
            return
        type(self).request_count += 1
        tools = request.get("tools")
        tool_names: set[str] = set()
        if isinstance(tools, list):
            for tool in tools:
                function = tool.get("function") if isinstance(tool, dict) else None
                if isinstance(function, dict) and isinstance(function.get("name"), str):
                    tool_names.add(function["name"])
        message: dict[str, Any]
        grouping_tool = settings.GROUPING_TOOL in tool_names
        if grouping_tool or (not tool_names and type(self)._is_grouping_request(messages)):
            if grouping_tool and len(tools) != 1:
                self.send_error(400)
                return
            try:
                entries = type(self)._grouping_files(messages, tool=grouping_tool)
                indices = [entry.index for entry in entries]
            except core.CompatibilityError:
                self.send_error(400)
                return
            if type(self).grouping_mode == "combined":
                # OCR may discard a whole suggestion that exceeds files.maxItems.
                schema = tools[0]["function"] if grouping_tool else {}
                for key in ("parameters", "properties", "groups", "items", "properties", "files"):
                    schema = schema.get(key, {}) if isinstance(schema, dict) else None
                limit = schema.get("maxItems", len(indices)) if isinstance(schema, dict) else None
                if type(limit) is not int or limit <= 0:
                    self.send_error(400)
                    return
                groups = [
                    {"label": "compatibility-group", "files": indices[start : start + limit]}
                    for start in range(0, len(indices), limit)
                ]
            else:
                pair = type(self).grouping_pair or ()
                paired = [entry.index for entry in entries if entry.path in pair]
                groups = [
                    {"label": str(index), "files": paired if index in paired else [index]}
                    for index in indices
                    if index not in paired[1:]
                ]
            if grouping_tool:
                function = {
                    "name": settings.GROUPING_TOOL,
                    "arguments": json.dumps({"groups": groups}),
                }
                message = {
                    "role": "assistant",
                    "content": None,
                    "tool_calls": [{"id": "call-groups", "type": "function", "function": function}],
                }
                finish_reason = "tool_calls"
            else:
                message = {"role": "assistant", "content": json.dumps(groups)}
                finish_reason = "stop"
            stage = "grouping"
        elif not tool_names:
            message = {
                "role": "assistant",
                "content": "Summary: Review the changed code.\n\nIssues\n(none)",
            }
            finish_reason = "stop"
            stage = "plan"
        elif "approve_all_comments" in tool_names:
            message = {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {
                        "id": "call-filter",
                        "type": "function",
                        "function": {"name": "approve_all_comments", "arguments": "{}"},
                    }
                ],
            }
            finish_reason = "tool_calls"
            stage = "filter"
        else:
            contents = type(self)._message_contents(messages)
            if any(settings.PRIOR_FINDING_RECHECK_MARKER in item for item in contents):
                type(self).recheck_instruction_requests += 1
            if "submit_analysis" in tool_names and type(self).analysis_script is not None:
                function, call_id = type(self).analysis_script(request)
                stage = "analysis"
            elif "submit_analysis" in tool_names:
                tool_results = " ".join(
                    message["content"]
                    for message in messages
                    if isinstance(message, dict)
                    and message.get("role") == "tool"
                    and str(message.get("tool_call_id", "")).startswith("analysis-")
                    and isinstance(message.get("content"), str)
                    and not message["content"].startswith("Error:")
                )
                observation = re.search(r"\bobs-\d+\b", tool_results)
                if observation or "file_read" not in tool_names:
                    arguments = {
                        "markdown": "The example return value changed."
                        + (f" [[{observation.group()}]]" if observation else ""),
                        "declared_completion": "partial",
                    }
                    function = {"name": "submit_analysis", "arguments": json.dumps(arguments)}
                else:
                    function = {
                        "name": "file_read",
                        "arguments": '{"side":"new","file_path":"example.py","start_line":1,"end_line":2}',
                    }
                call_id = f"analysis-{type(self).request_count}"
                stage = "analysis"
            elif type(self).tool_script is not None:
                try:
                    function, call_id = type(self).tool_script(request)
                except core.CompatibilityError as exc:
                    self.send_error(400, str(exc))
                    return
                stage = "main"
            elif type(self).context_reads:
                type(self).observed_rules |= any(
                    type(self).rule_marker in content for content in contents
                )
                type(self).observed_context_reads.update(
                    context_read_observations(messages, type(self).context_reads)
                )
                remaining = sorted(
                    type(self).context_reads.keys() - type(self).observed_context_reads
                )
                if remaining and type(self).request_count <= 16 and "file_read" in tool_names:
                    function = {
                        "name": "file_read",
                        "arguments": json.dumps(
                            {"file_path": remaining[0], "start_line": 1, "end_line": 20}
                        ),
                    }
                else:
                    function = {"name": "task_done", "arguments": "{}"}
                call_id = f"context-{type(self).request_count}"
                stage = "main"
            elif type(self).main_mode in {"exhaust-tools", "exhaust-tools-incomplete"}:
                if "file_read" in tool_names:
                    function = {
                        "name": "file_read",
                        "arguments": json.dumps(
                            {"file_path": "example.py", "start_line": 1, "end_line": 1}
                        ),
                    }
                    call_id = f"call-read-{type(self).request_count}"
                    stage = "main"
                else:
                    function = {"name": "task_done", "arguments": "{}"}
                    if type(self).main_mode == "exhaust-tools-incomplete":
                        # This provider exists in normal rounds but is absent
                        # from grace declarations. Rejection must not count as
                        # an executed read or complete the task.
                        function = {
                            "name": "file_read",
                            "arguments": json.dumps({"file_path": "example.py"}),
                        }
                    call_id = "call-grace-verdict"
                    stage = "grace"
            else:
                prior_comment = any(
                    isinstance(message, dict)
                    and any(
                        isinstance(call, dict)
                        and isinstance(call.get("function"), dict)
                        and call["function"].get("name") == "code_comment"
                        for call in message.get("tool_calls", [])
                    )
                    for message in messages
                )
                later_round = any("### Previously Confirmed Findings" in item for item in contents)
                if later_round:
                    type(self).prior_finding_semantics.add("filter_survivors_as_confirmed")
                if not prior_comment and not later_round:
                    path = type(self)._review_path(messages)
                    if path is None:
                        self.send_error(400)
                        return
                    arguments = json.dumps(
                        {
                            "comments": [
                                {
                                    "content": "Synthetic compatibility finding.",
                                    "existing_code": "    return 2",
                                    "path": path,
                                    "thinking": "Synthetic private compatibility reasoning.",
                                    "category": "maintainability",
                                    "severity": "low",
                                }
                            ]
                        }
                    )
                    if type(self).comment_mode != "default":
                        arguments = _comment_probe_arguments(type(self).comment_mode, path)
                    function = {"name": "code_comment", "arguments": arguments}
                    call_id = "call-comment"
                else:
                    function = {"name": "task_done", "arguments": "{}"}
                    call_id = "call-done"
                stage = "main"
            message = {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {
                        "id": call_id,
                        "type": "function",
                        "function": function,
                    }
                ],
            }
            finish_reason = "tool_calls"
        type(self).request_stages.append(stage)
        usage_tokens = (
            type(self).grouping_tokens_per_request
            if stage == "grouping"
            else type(self).tokens_per_request
        )
        payload = json.dumps(
            {
                "id": f"compat-{type(self).request_count}",
                "object": "chat.completion",
                "model": "synthetic-model",
                "choices": [{"index": 0, "message": message, "finish_reason": finish_reason}],
                "usage": {
                    "prompt_tokens": usage_tokens - 1,
                    "completion_tokens": 1,
                    "total_tokens": usage_tokens,
                },
            }
        ).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)
        self.wfile.flush()
        self.close_connection = True

    def log_message(self, _format: str, *_args: Any) -> None:
        return


@contextlib.contextmanager
def _stub_gateway(
    *,
    tokens_per_request: int = 2,
    grouping_tokens_per_request: int = 2,
    grouping_mode: str = "singletons",
    grouping_pair: tuple[str, str] | None = None,
    main_mode: str = "findings",
    comment_mode: str = "default",
    capture_reasoning: bool = False,
    capture_controls: bool = False,
    context_reads: dict[str, tuple[str, ...]] | None = None,
    rule_marker: str = "#### Nullability and Reference Types",
    tool_script: Callable[[dict[str, Any]], tuple[dict[str, Any], str]] | None = None,
    analysis_script: Callable[[dict[str, Any]], tuple[dict[str, Any], str]] | None = None,
) -> Iterator[str]:
    """Serve deterministic responses with configurable real usage accounting."""

    if tokens_per_request < 2 or grouping_tokens_per_request < 2:
        core._fail("stub gateway token usage must be at least two")
    if grouping_mode not in {"singletons", "combined"}:
        core._fail("stub gateway grouping mode is invalid")
    if main_mode not in {"findings", "exhaust-tools", "exhaust-tools-incomplete"}:
        core._fail("stub gateway main mode is invalid")
    _StubHandler.request_count = 0
    _StubHandler.tokens_per_request = tokens_per_request
    _StubHandler.grouping_tokens_per_request = grouping_tokens_per_request
    _StubHandler.grouping_mode = grouping_mode
    _StubHandler.grouping_pair = grouping_pair
    _StubHandler.grouping_inventories = []
    _StubHandler.main_mode = main_mode
    if comment_mode not in {"default", "array", "serialized", "repaired", "rejected"}:
        core._fail("stub comment mode is invalid")
    _StubHandler.comment_mode = comment_mode
    _StubHandler.completion_caps = []
    _StubHandler.request_stages = []
    _StubHandler.prior_finding_semantics = set()
    _StubHandler.recheck_instruction_requests = 0
    _StubHandler.capture_reasoning = capture_reasoning
    _StubHandler.reasoning_requests = []
    _StubHandler.reasoning_overflow = False
    _StubHandler.capture_controls = capture_controls
    _StubHandler.control_requests = []
    _StubHandler.control_overflow = False
    _StubHandler.context_reads = dict(context_reads or {})
    _StubHandler.observed_context_reads = set()
    _StubHandler.observed_rules = False
    _StubHandler.rule_marker = rule_marker
    _StubHandler.tool_script = tool_script
    _StubHandler.analysis_script = analysis_script
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _StubHandler)
    thread = threading.Thread(
        target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True
    )
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/v1"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
        _StubHandler.tool_script = None
        _StubHandler.analysis_script = None


def context_read_observations(
    messages: list[Any], expected: dict[str, tuple[str, ...]]
) -> set[str]:
    """Bind captured project values to their actual file_read call and path."""

    calls: dict[str, str] = {}
    seen: set[str] = set()
    for message in messages:
        if not isinstance(message, dict) or message.get("role") != "assistant":
            continue
        tools = message.get("tool_calls", [])
        if not isinstance(tools, list):
            continue
        for call in tools:
            if not isinstance(call, dict) or not isinstance(call.get("id"), str):
                continue
            identity = call["id"]
            if identity in seen:
                calls.pop(identity, None)
                continue
            seen.add(identity)
            function = call.get("function")
            if not isinstance(function, dict) or function.get("name") != "file_read":
                continue
            try:
                args = json.loads(function.get("arguments", ""))
            except (ValueError, TypeError, RecursionError):
                continue
            path = args.get("file_path") if isinstance(args, dict) else None
            if isinstance(path, str) and path in expected:
                calls[identity] = path
    observed = set()
    for message in messages:
        if not isinstance(message, dict) or message.get("role") != "tool":
            continue
        identity = message.get("tool_call_id")
        if not isinstance(identity, str) or identity not in calls:
            continue
        content = message.get("content")
        path = calls[identity]
        if isinstance(content, str) and all(marker in content for marker in expected[path]):
            observed.add(path)
    return observed


def _tool_inventory(messages: list[Any]) -> str:
    """Keep the exact file list separate from optional change evidence."""
    users = [m for m in messages if isinstance(m, dict) and m.get("role") == "user"]
    if len(users) != 1 or not isinstance(text := users[0].get("content"), str):
        core._fail("expected one grouping user prompt")
    text = text.removesuffix("\n")
    suffix = next((s for s in settings.GROUPING_TOOL_SUFFIXES if text.endswith(s)), None)
    if not text.startswith(settings.GROUPING_TOOL_PREFIX) or suffix is None:
        core._fail("unexpected grouping tool prompt")
    block = text.removeprefix(settings.GROUPING_TOOL_PREFIX).removesuffix(suffix)
    inventory, header, evidence = block.partition(settings.GROUPING_EVIDENCE_HEADER)
    if header:
        rows = evidence.splitlines()
        if not 1 <= len(rows) <= settings.MAX_GROUPING_EVIDENCE_ROWS or any(
            not row.startswith("- ") or not row[2:].strip() for row in rows
        ):
            core._fail("invalid grouping evidence rows")
    return inventory.removesuffix("\n")


def parse_grouping_inventory(
    messages: list[Any], *, tool: bool = False
) -> list[core.GroupingInventoryEntry]:
    """Parse the same strict indexed inventory in either grouping protocol."""

    pattern = re.compile(
        r"\[(?P<index>0|[1-9][0-9]{0,2})\] "
        r"(?P<status>ADDED|MODIFIED|DELETED|RENAMED)   "
        r"(?P<path>[^\r\n]{1,1000}) "
        r"\(\+(?P<insertions>0|[1-9][0-9]{0,9})/-(?P<deletions>0|[1-9][0-9]{0,9})\)"
    )

    blocks = [_tool_inventory(messages)] if tool else []
    for content in _StubHandler._message_contents(messages):
        if (
            not content.startswith(settings.GROUPING_PROMPT_PREFIX)
            or settings.GROUPING_RESPONSE_BOUNDARY not in content
        ):
            continue
        inventory, remainder = content[len(settings.GROUPING_PROMPT_PREFIX) :].split(
            settings.GROUPING_RESPONSE_BOUNDARY, 1
        )
        if settings.GROUPING_RESPONSE_BOUNDARY in remainder:
            core._fail("grouping prompt contains duplicate response boundaries")
        blocks.append(inventory)
    if len(blocks) != 1:
        core._fail("grouping prompt must contain exactly one changed-file inventory")

    lines = blocks[0].splitlines()
    if not lines or len(lines) > settings.MAX_GROUPING_INVENTORY_ENTRIES:
        core._fail("grouping inventory has an invalid entry count")
    entries: list[core.GroupingInventoryEntry] = []
    observed_paths: set[str] = set()
    for line in lines:
        match = pattern.fullmatch(line)
        if match is None:
            core._fail("OCR emitted an invalid grouping inventory entry")
        index = int(match.group("index"))
        path = match.group("path")
        insertions = int(match.group("insertions"))
        deletions = int(match.group("deletions"))
        if (
            index != len(entries)
            or len(path) > settings.MAX_GROUPING_PATH_CHARS
            or path in observed_paths
            or insertions > settings.MAX_GROUPING_CHURN
            or deletions > settings.MAX_GROUPING_CHURN
        ):
            core._fail("OCR emitted an invalid grouping inventory value")
        observed_paths.add(path)
        entries.append(
            core.GroupingInventoryEntry(
                index=index,
                status=match.group("status"),
                path=path,
                insertions=insertions,
                deletions=deletions,
            )
        )
    return entries


def _require_exact_grouping_inventory(
    observed: list[core.GroupingInventoryEntry],
    expected: list[core.GroupingInventoryEntry],
) -> None:
    """Reject status, churn, path, or ordering drift in one grouping inventory."""

    if observed != expected:
        core._fail("semantic grouping review emitted an unexpected status/churn inventory")


def _comment_probe_records(path: str) -> list[dict[str, str]]:
    """Build a bounded comment batch whose public fields must survive intact."""

    return [
        {
            "content": f'Use "guard" before step {number}.',
            "existing_code": "    return 2",
            "suggestion_code": "    return 3",
            "path": path,
            "severity": "low",
            "category": "bug",
        }
        for number in (1, 2)
    ]


def _comment_probe_arguments(mode: str, path: str) -> str:
    """Serialize controlled correct, recoverable and suspect tool arguments."""

    records = _comment_probe_records(path)
    if mode == "array":
        return json.dumps({"comments": records})
    serialized = json.dumps(records)
    if mode == "repaired":
        serialized = serialized.replace('\\"guard\\"', '"guard"')
    elif mode == "rejected":
        serialized = (
            '[{"content":"Use "guard","existing_code":"    return 2",'
            '"suggestion_code":"    return 3","path":' + json.dumps(path) + "}]"
        )
    return json.dumps({"comments": serialized})
