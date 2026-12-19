"""Independent token evidence is restricted to completed immutable head blobs."""

import json

import pytest

from ocr_toolkit.analysis_plan import capture_plan
from ocr_toolkit.analysis_quotes import PlanQuotes, technical_tokens
from ocr_toolkit.analysis_source_proof import independent_tokens
from ocr_toolkit.evidence.gitlink_projection import (
    gitlink_selection_proof,
    make_gitlink_projection,
    manifest_item_id,
    qualify_review_preview,
)
from ocr_toolkit.evidence.gitlinks import plan_review_input
from ocr_toolkit.evidence.repository import GitRepositoryReader, RepositoryEvidenceError
from ocr_toolkit.preflight import RECOMMENDED_OCR_VERSION
from tests.support import native_range_input
from tests.test_evidence_repository import git

TOKEN = "EXAMPLE_REVIEW_TIMEOUT_SECONDS=1200"
PLAN = f"# Review plan\n\nUse `{TOKEN}` during the test."
REPORT = f"| Setting | Observation |\n| --- | --- |\n| Timeout | `{TOKEN}` |"


def _selection(projection, excluded):
    rows = []
    insertions = deletions = 0
    counts = {name: (added, removed) for name, added, removed in projection.line_counts}
    for item in projection.ordinary_diff:
        added, removed = counts[item.path]
        row = dict(
            path=item.path,
            status="binary" if item.path in projection.binary_paths else item.preview_status,
            insertions=added,
            deletions=removed,
            will_review=item.path not in excluded,
        )
        if item.path in excluded:
            row["exclude_reason"] = (
                "binary" if item.path in projection.binary_paths else "user_exclude"
            )
        insertions += added
        deletions += removed
        rows.append(row)
    preview = dict(
        files=rows,
        total_insertions=insertions,
        total_deletions=deletions,
        total_files=len(rows),
        reviewable_count=len(rows) - len(excluded),
        excluded_count=len(excluded),
    )
    return qualify_review_preview(projection, json.dumps(preview).encode())


def _result(projection, selection):
    fingerprints = dict(projection.fingerprints)
    records = []
    for entry in selection.selected:
        item = manifest_item_id(entry)
        records.append(dict(path=entry.path, item_id=item, fingerprint=fingerprints[item]))
    return {
        "status": "complete",
        "comments": [],
        "manifest": {
            "schema_version": "ocr.run-manifest/v1",
            "operation": "review",
            "terminal_state": "complete",
            "execution": {"ocr_version": f"v{RECOMMENDED_OCR_VERSION}"},
            "input": {
                **native_range_input(projection.plan.base_sha, projection.plan.head_sha),
                **gitlink_selection_proof(projection, selection.selected),
            },
            "coverage": {
                "selected": records,
                "completed": records.copy(),
                "excluded": [
                    {
                        "path": item.entry.path,
                        "item_id": manifest_item_id(item.entry),
                        "exclude_reason": item.reason,
                    }
                    for item in selection.excluded
                ],
                "failed": [],
                "reused": [],
                "waived": [],
            },
        },
    }


@pytest.mark.parametrize(
    "mode",
    [
        "selected",
        "external",
        "copied",
        "excluded",
        "omitted",
        "mismatch",
        "unchanged",
        "checkout",
        "binary",
        "over_budget",
        "deleted",
        "renamed_plan",
        "edited_plan_copy",
        "unchanged_plan",
        "unchanged_plan_copy",
        "untracked_plan",
        "undecodable",
        "symlink",
    ],
)
def test_only_completed_selected_independent_blob_proves_assignment(tmp_path, mode):
    repo = tmp_path / "repo"
    repo.mkdir()
    plan_path = repo / "PLAN.md"
    readme = repo / "README.md"
    plan_path.write_text(PLAN.rstrip(".") + " in the next pass.")
    initial = TOKEN if mode in {"unchanged", "deleted"} else "Old implementation guidance."
    readme.write_text(initial)
    git(repo, "init", "-b", "main")
    git(repo, "add", ".")
    git(repo, "commit", "-m", "base")
    base = git(repo, "rev-parse", "HEAD")
    if mode == "renamed_plan":
        plan_path.rename(readme)
        plan_path.write_text("Another draft.\n\n" + PLAN)
    else:
        plan_path.write_text(PLAN)
        if mode == "deleted":
            readme.unlink()
        elif mode == "symlink":
            readme.unlink()
            readme.symlink_to(TOKEN)
        elif mode != "unchanged":
            content = {
                "copied": PLAN,
                "edited_plan_copy": PLAN,
                "checkout": "No settings in the reviewed object.",
                "binary": "\x00" + TOKEN,
                "over_budget": TOKEN + "\n" + "x" * 128_000,
            }.get(mode, TOKEN)
            readme.write_text(content)
    if mode.startswith("unchanged_plan"):
        previous = git(repo, "show", "HEAD:PLAN.md")
        plan_path.write_text(previous)
        if mode == "unchanged_plan_copy":
            readme.write_text(previous)
    if mode == "undecodable":
        readme.write_bytes(b"\xff " + TOKEN.encode())
    git(repo, "add", ".")
    git(repo, "commit", "-m", "head")
    head = git(repo, "rev-parse", "HEAD")
    if mode == "checkout":
        readme.write_text(TOKEN)
    if mode in {"edited_plan_copy", "unchanged_plan_copy"}:
        plan_path.write_text(PLAN + "\n\nLocal amendments.")
    if mode == "untracked_plan":
        plan_path = repo / "untracked.md"
        plan_path.write_text(PLAN)
    if mode == "external":
        plan_path = tmp_path / "supplied.md"
        plan_path.write_text(PLAN)
    plan = capture_plan(str(plan_path), explicit_analysis=True)
    reader = GitRepositoryReader(repo, local_only=True)
    if mode == "symlink":
        with pytest.raises(RepositoryEvidenceError, match="non-regular"):
            make_gitlink_projection(reader, plan_review_input(reader, base, head))
        assert PlanQuotes(plan.text).matches(REPORT)
        return
    projection = make_gitlink_projection(reader, plan_review_input(reader, base, head))
    selection = _selection(
        projection, {"README.md"} if mode in {"excluded", "omitted", "binary"} else set()
    )
    payload = _result(projection, selection)
    if mode == "mismatch":
        payload["manifest"]["input"]["resolved_head"] = "a" * 40
    elif mode == "omitted":
        payload["manifest"]["coverage"]["excluded"].clear()
    proof = independent_tokens(
        plan,
        REPORT,
        source_root=repo,
        object_root=repo,
        projection=projection,
        selection=selection,
        native_result=payload,
    )
    allowed = mode in {"selected", "external", "unchanged_plan"}
    assert proof == (frozenset({TOKEN}) if allowed else frozenset())
    assert PlanQuotes(plan.text, proof).matches(REPORT) is not allowed


def test_exact_technical_occurrences_keep_other_matching_material_protected():
    assert technical_tokens(TOKEN) == {TOKEN}
    assert not technical_tokens("ethnomusicologicalrepresentations")
    assert technical_tokens(TOKEN.replace("1200", "2100")) != {TOKEN}
    assert not technical_tokens(TOKEN + "é")
    quotes = PlanQuotes(
        PLAN + "\n\nRestart the separate private coordination process.", frozenset({TOKEN})
    )
    assert not quotes.matches(REPORT + f"\n\nApply (`{TOKEN}`).")
    assert quotes.matches(f"Use `{TOKEN}` during the test.")
    assert quotes.matches(
        f"The restart says `{TOKEN}`. Restart the separate private coordination process."
    )
    assert quotes.matches(f"Consider `OTHER_{TOKEN}` when running verification.")
    assert PlanQuotes(TOKEN, frozenset({TOKEN})).matches(REPORT)


@pytest.mark.parametrize("width", [15, 16, 30, 31, 32, 256, 257])
def test_complete_identifier_boundaries(width):
    token = "SETTING_" + "X" * (width - 8)
    permitted = technical_tokens(token)
    assert bool(permitted) is (16 <= width <= 256)
    claim = f"`{token}`"
    quote = PlanQuotes(f"Private introduction.\n\n{claim}\n\nPrivate end.", permitted)
    assert quote.matches(f"A {claim} and another {claim}.") is (not permitted)


def test_proof_bounds_fall_back_to_protected_matching():
    tokens = " ".join(f"EXAMPLE_SETTING_{index}" for index in range(129))
    assert not technical_tokens(tokens)
    plan = "x" * (512_000 - len(TOKEN)) + TOKEN
    assert len(plan) == 512_000
    quotes = PlanQuotes(plan, technical_tokens(plan))
    assert quotes.matches("y" * (64_000 - len(TOKEN)) + TOKEN)


@pytest.mark.parametrize("suffix", [",production", ";local", "@host", "?suffix", "%20", "&arg=x"])
def test_compound_assignment_cannot_supply_or_receive_prefix_proof(suffix):
    value = "ALLOWED_DEPLOYMENT_ENVIRONMENTS=staging"
    assert technical_tokens(value) == {value}
    assert value not in technical_tokens(value + suffix)
    assert PlanQuotes(f"Private setting: {value}", frozenset({value})).matches(value + suffix)
