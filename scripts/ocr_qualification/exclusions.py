"""Qualify native exclusion metadata without widening selected coverage."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from . import core, execution, peer

EXPECTED = {
    "result": "passed",
    "reasons": ["binary", "default_path", "deleted", "unsupported_ext"],
    "identity": "path-and-item-id",
    "excluded_fingerprints": False,
    "selected_partition_preserved": True,
    "excluded_selected_overlap": False,
    "range": "explicit-immutable",
}


def validate_exclusions(
    result: dict[str, Any], expected: dict[str, str], *, expected_selected: frozenset[str]
) -> None:
    """Bind every exclusion to selection while preserving the terminal denominator."""
    from ocr_toolkit.result_contract import OcrResultContractError, parse_result_outcome

    try:
        outcome = parse_result_outcome(result)
    except OcrResultContractError as exc:
        raise core.CompatibilityError("exclusion probe lost the terminal partition") from exc
    if outcome.kind != "clean":
        core._fail("excluded files changed the selected terminal outcome")
    manifest = result.get("manifest", {})
    coverage = manifest.get("coverage", {})
    excluded = coverage.get("excluded")
    if not isinstance(excluded, list) or len(excluded) != len(expected):
        core._fail("exclusion probe omitted changed selection exclusions")
    observed: dict[str, str] = {}
    identities: set[str] = set()
    selected = {item["item_id"] for item in coverage["selected"]}
    selected_paths: set[str] = set()
    for item in coverage["selected"]:
        path = item.get("path")
        if not isinstance(path, str) or not path:
            core._fail("exclusion probe lost selected path identity")
        selected_paths.add(path)
    if (
        selected_paths != expected_selected
        or len(coverage["selected"]) != len(expected_selected)
        or {item["item_id"] for item in coverage["completed"]} != selected
    ):
        core._fail("exclusion probe changed the expected selected/completed fixture")
    for item in excluded:
        if not isinstance(item, dict):
            core._fail("exclusion probe returned a malformed item")
        identity = item.get("item_id")
        path = item.get("path")
        reason = item.get("exclude_reason")
        if (
            not isinstance(identity, str)
            or not identity
            or identity in identities
            or identity in selected
            or not isinstance(path, str)
            or path in selected_paths
            or path in observed
            or expected.get(path) != reason
            or "fingerprint" in item
        ):
            core._fail("exclusion probe lost selection identity or disjointness")
        identities.add(identity)
        observed[path] = reason
    if observed != expected:
        core._fail("exclusion probe disagrees with preview reasons")


def exclusion_probe(binary: Path, directory: Path) -> dict[str, object]:
    """Cross preview and JSON review using real changed, deleted and binary files."""
    root = directory / "exclusions-probe"
    root.mkdir()
    env = execution._isolated_probe_environment(root / "git-home")
    repo, base, _ = execution._synthetic_repo(
        root,
        env,
        context_files={
            "deleted.py": "removed = True\n",
            "unknown.unsupported": "first\n",
            "example_test.py": "first = True\n",
            "binary.py": "first = True\n",
        },
    )
    (repo / "deleted.py").unlink()
    (repo / "unknown.unsupported").write_text("second\n")
    (repo / "example_test.py").write_text("second = True\n")
    (repo / "binary.py").write_bytes(b"second\x00binary\n")
    execution._run(["git", "add", "-A"], cwd=repo, env=env)
    execution._run(["git", "commit", "-m", "selection exclusions"], cwd=repo, env=env)
    head = execution._run(["git", "rev-parse", "HEAD"], cwd=repo, env=env).strip()
    args = [str(binary), "review", "--from", base, "--to", head, "--format", "json"]
    preview = json.loads(execution._run([*args, "--preview"], cwd=repo, env=env))
    expected = {
        "deleted.py": "deleted",
        "unknown.unsupported": "unsupported_ext",
        "example_test.py": "default_path",
        "binary.py": "binary",
    }
    observed = {
        item["path"]: item.get("exclude_reason")
        for item in preview.get("files", [])
        if item.get("path") in expected
    }
    if observed != expected:
        core._fail(f"exclusion preview fixture disagrees: {observed!r}")
    with peer._stub_gateway() as url:
        env.update(
            OCR_LLM_URL=url,
            OCR_LLM_TOKEN="synthetic-token",
            OCR_LLM_MODEL="synthetic-model",
            OCR_LLM_PROTOCOL="openai",
            OCR_TELEMETRY_ENABLED="false",
        )
        result = json.loads(
            execution._run([*args, "--audience", "agent", "--concurrency", "1"], cwd=repo, env=env)
        )
    from ocr_toolkit.review_range import ReviewRange, admit_native_range

    admit_native_range(result, ReviewRange(base, head))
    validate_exclusions(result, expected, expected_selected=frozenset({"example.py"}))
    return dict(EXPECTED)


def mixed_preview(binary: Path, directory: Path, *, early_patch: bool = False) -> None:
    """Bind the candidate's actual status and priority decisions to the toolkit reader."""
    from ocr_toolkit.evidence.gitlink_projection import (
        make_gitlink_projection,
        plan_review_input,
        qualify_review_preview,
    )
    from ocr_toolkit.evidence.repository import GitRepositoryReader, RepositoryEvidenceError
    from ocr_toolkit.result_contract import EXCLUSION_REASONS

    root = directory / "mixed-preview"
    root.mkdir()
    env = execution._isolated_probe_environment(root / "home")
    repo, base, _ = execution._synthetic_repo(
        root,
        env,
        context_files={
            "drop.py": "gone\n",
            "old.py": "rename = 1\n",
            "mode.py": "keep = True\n",
            "same.py": "pure\0rename\n",
            "drop.bin": "gone\0\n",
            "turn.py": "before\n",
            "back.py": "before\0\n",
            ".gitignore": "ignored.dat\n",
            ".gitattributes": "opaque.py -diff\n",
            "move.bin": "move\0\n" * 100,
        },
    )
    for name in ("drop.py", "drop.bin"):
        (repo / name).unlink()
    (repo / "same.py").rename(repo / "renamed.py")
    (repo / ".env").write_text("EXAMPLE=1\n")
    (repo / "large.py").write_text("x = 1\n" * 80000)
    (repo / "old.py").rename(repo / "new.py")
    (repo / "mode.py").chmod(0o755)
    (repo / "empty.py").touch()
    (repo / "move.bin").rename(repo / "moved.bin")
    (repo / "moved.bin").write_bytes(b"move\0\n" * 99 + b"edit\0\n")
    (repo / "vendor").mkdir()
    for name in ("asset", "turn.py", "vendor/lib.go", "ignored.dat", "photo.jpg"):
        (repo / name).write_bytes(b"content\0\n")
    for name in ("opaque.py", "back.py", "added.py", "skip.py", "other.unknown", "example_test.py"):
        (repo / name).write_text("value = 3\n")
    if early_patch:
        # 1.14.0-5 omit tracked ignored paths entirely. Keep the positive
        # partition exact and test that omission separately below.
        (repo / "ignored.dat").unlink()
    execution._run(["git", "add", "-Af"], cwd=repo, env=env)
    execution._run(["git", "commit", "-m", "mixed selection"], cwd=repo, env=env)
    head = execution._run(["git", "rev-parse", "HEAD"], cwd=repo, env=env).strip()
    rules = root / "rules.json"
    rules.write_bytes(core.canonical_json({"exclude": ["skip.py", "photo.jpg"]}))
    raw = execution._run(
        [
            str(binary),
            "review",
            "--from",
            base,
            "--to",
            head,
            "--preview",
            "--format",
            "json",
            "--rule",
            str(rules),
        ],
        cwd=repo,
        env=env,
    )
    reader = GitRepositoryReader(repo)
    projection = make_gitlink_projection(reader, plan_review_input(reader, base, head))
    try:
        selection = qualify_review_preview(projection, raw.encode())
    except RepositoryEvidenceError as exc:
        raise core.QualificationContractMismatch(
            "mixed preview partition changed", reason="invalid-preview"
        ) from exc
    expected = dict.fromkeys(
        ("asset", "turn.py", "drop.bin", "back.py", "opaque.py", "photo.jpg", "moved.bin"), "binary"
    )
    expected.update(
        {
            "vendor/lib.go": "provider_directory",
            "ignored.dat": "gitignore",
            "skip.py": "user_exclude",
            ".env": "secret_exclude",
            "large.py": "too_large",
            "drop.py": "deleted",
            "other.unknown": "unsupported_ext",
            "example_test.py": "default_path",
        }
    )
    header_only = {"new.py", "renamed.py", "mode.py", "empty.py"}
    selected = {"added.py", "example.py"}
    if any(item.reason == "unchanged" for item in selection.excluded):
        expected.update(dict.fromkeys(header_only, "unchanged"))
    else:
        selected.update(header_only)
    if set(expected.values()) | {"unchanged"} != EXCLUSION_REASONS:
        core._fail("mixed preview must exercise the complete toolkit exclusion vocabulary")
    if early_patch:
        del expected["ignored.dat"]
        (repo / "ignored.dat").write_bytes(b"content\0\n")
        execution._run(["git", "add", "-f", "ignored.dat"], cwd=repo, env=env)
        execution._run(["git", "commit", "-m", "ignored patch"], cwd=repo, env=env)
        extra = execution._run(["git", "rev-parse", "HEAD"], cwd=repo, env=env).strip()
        ignored = execution._run(
            [
                str(binary),
                "review",
                "--from",
                base,
                "--to",
                extra,
                "--preview",
                "--format",
                "json",
                "--rule",
                str(rules),
            ],
            cwd=repo,
            env=env,
        )
        if json.loads(ignored)["files"] != json.loads(raw)["files"]:
            core._fail("early patch changed its tracked-ignore omission")
    if (
        {item.entry.path: item.reason for item in selection.excluded} != expected
        or {item.path for item in selection.selected} != selected
        or not any(
            item.old_path == "move.bin" and item.new_path == "moved.bin"
            for item in projection.ordinary_diff
        )
    ):
        raise core.QualificationContractMismatch(
            "mixed preview priority changed", reason="invalid-preview"
        )
