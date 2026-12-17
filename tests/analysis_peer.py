"""Controlled model response for an actual native Analysis tool read."""

import json
import re


def source_probe(path, observations, report, *, start_line=1, end_line=None):
    arguments = {"side": "new", "file_path": path, "start_line": start_line}
    if end_line is not None:
        arguments["end_line"] = end_line

    def inspect_source(request):
        response = next(
            (m["content"] for m in request["messages"] if m.get("tool_call_id") == "read-head"),
            None,
        )
        if response is None:
            return {
                "name": "file_read",
                "arguments": json.dumps(arguments),
            }, "read-head"
        observations.append(response)
        observation = re.search(r"\bobs-\d+\b", response)
        citation = f" [[{observation.group()}]]" if observation else ""
        return {
            "name": "submit_analysis",
            "arguments": json.dumps(
                {"markdown": report + citation, "declared_completion": "partial"}
            ),
        }, "submit-impact"

    return inspect_source
