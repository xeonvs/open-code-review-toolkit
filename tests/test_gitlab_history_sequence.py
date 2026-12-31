"""Exercise detached context-off jobs, including recovery after a missing inventory."""

import json
import os
from copy import deepcopy
from dataclasses import replace

import pytest

from ocr_toolkit import gitlab_history as history
from ocr_toolkit.evidence.artifacts import prepare_artifact_directory, repository_artifacts
from ocr_toolkit.evidence.store import EvidenceStore
from ocr_toolkit.providers import gitlab_ci
from ocr_toolkit.review_range import ReviewRange
from tests.test_gitlab_provider import _setup_identity
from tests.test_local_reuse_session import _edit, _review_preview, load_script

_API_ROOT = "https://gitlab.example.invalid/api/v4"
_PROJECT = f"{_API_ROOT}/projects/7"
_PIPELINES = "/merge_requests/9/pipelines?per_page=100"
_TOKEN = "synthetic-history-bot"


@pytest.mark.parametrize("real_preview", [False, True], ids=["fixture-preview", "native-preview"])
def test_full_review_recovers_after_a_narrowed_gitlab_job(
    tmp_path, monkeypatch, capsys, real_preview, qualified_native_ocr
):
    """Use only the direct parent's inventory and recover after an unseeded child."""

    binary = None
    if real_preview:
        binary, _ = qualified_native_ocr("OCR_FEDERATION_QUALIFY_BINARY")
    execution = load_script().execution
    environment = execution._isolated_probe_environment(tmp_path / "home")
    for key in tuple(os.environ):
        if key.startswith(("CI_", "GIT_", "GITLAB_", "OCR_")):
            monkeypatch.delenv(key)
    for key, value in {
        **environment,
        "CI_API_V4_URL": _API_ROOT,
        "CI_PROJECT_ID": "7",
        "CI_MERGE_REQUEST_PROJECT_ID": "7",
        "CI_MERGE_REQUEST_SOURCE_PROJECT_ID": "7",
        "CI_MERGE_REQUEST_IID": "9",
        "CI_PIPELINE_SOURCE": "merge_request_event",
        "CI_MERGE_REQUEST_EVENT_TYPE": "detached",
        "CI_JOB_NAME": "review",
        "GITLAB_API_TOKEN": _TOKEN,
    }.items():
        monkeypatch.setenv(key, value)

    a, b, c, d = "alpha.md", "release-notes.md", "charlie.md", "delta.md"
    paths = {a, b, c, d}
    initial = {p: f"# Initial {p.removesuffix('.md')}\n" for p in paths}
    reviewed = {p: text.replace("Initial", "Current") for p, text in initial.items()}
    repo, base, _ = execution._synthetic_repo(
        tmp_path,
        environment,
        source_path=a,
        baseline=initial[a],
        changed=reviewed[a],
        context_files={p: initial[p] for p in sorted(paths - {a})},
    )
    first = _edit(repo, environment, {p: reviewed[p] for p in sorted(paths - {a})})
    second = _edit(repo, environment, {a: reviewed[a].replace("Current", "Updated")})
    third = _edit(repo, environment, {b: reviewed[b].replace("Current", "Updated")})
    fourth = _edit(repo, environment, {a: reviewed[a]})
    monkeypatch.setenv("CI_MERGE_REQUEST_DIFF_BASE_SHA", base)

    pipelines = []
    pages = {_PIPELINES: pipelines}
    requests = []

    def read_page(url, token, *, artifact, **_):
        assert url.startswith(f"{_PROJECT}/") and token == _TOKEN
        path = url.removeprefix(_PROJECT)
        requests.append(path)
        assert artifact == path.endswith(f"/artifacts/{history.ARTIFACT.name}")
        if artifact and path not in pages:
            raise gitlab_ci.GitLabProviderError("synthetic artifact unavailable")
        return deepcopy(pages[path]), False

    monkeypatch.setattr(gitlab_ci, "_read_page", read_page)

    def finish_job(index, head):
        pipeline_id, job_id = index + 10, index + 100
        pipeline = dict(
            id=pipeline_id,
            sha=head,
            status="success",
            source="merge_request_event",
            project_id=7,
        )
        pipelines.insert(0, pipeline)
        pages[f"/pipelines/{pipeline_id}/jobs?per_page=100"] = [
            dict(id=job_id, name="review", status="success", commit={"id": head}, pipeline=pipeline)
        ]
        artifact_page = f"/jobs/{job_id}/artifacts/{history.ARTIFACT.name}"
        if history.ARTIFACT.exists():
            payload = history.ARTIFACT.read_text()
            assert all(value not in payload for value in (str(tmp_path), _TOKEN, *paths))
            pages[artifact_page] = json.loads(payload)
        return artifact_page

    def review(index, head, *, fresh, reason=None, parent_job=None, by_rule=frozenset()):
        runner = tmp_path / f"runner-{index}"
        execution._run(
            ["git", "worktree", "add", "--detach", str(runner), head], cwd=repo, env=environment
        )
        parent = execution._run(["git", "rev-parse", "HEAD^"], cwd=runner, env=environment).strip()
        monkeypatch.chdir(runner)
        monkeypatch.setenv("CI_COMMIT_SHA", head)
        monkeypatch.setenv("CI_JOB_ID", str(index + 100))
        monkeypatch.setenv("CI_PIPELINE_ID", str(index + 10))
        pages[f"/repository/commits/{head}"] = {"id": head, "parent_ids": [parent]}

        identity = replace(_setup_identity(base, head, base), ci_job_id=str(index + 100))
        artifacts = repository_artifacts(runner)
        prepare_artifact_directory(artifacts)
        artifacts.policy_rules.write_text(
            json.dumps({"include": ["*.md"], "exclude": sorted(by_rule)})
        )
        args = ["--from", base, "--to", head, "--rule", str(artifacts.policy_rules)]
        if by_rule:
            args.extend(["--exclude", "vendor/**"])
        run = history.History.prepare(
            identity,
            ReviewRange(base, head),
            args,
            artifacts,
            f"- head: `{head}`\n",
            EvidenceStore(),
            {"head": head},
            (),
        )

        def preview(options):
            if binary:
                return execution._run(
                    [binary, "review", *options, "--preview", "--format", "json"],
                    cwd=runner,
                    env=environment,
                ).encode()
            extra = (
                set(options[options.index("--exclude") + 1].split(","))
                if "--exclude" in options
                else set()
            )
            return _review_preview({p: p not in by_rule | extra for p in sorted(paths)})

        before = len(requests)
        raw = preview(args)
        proposal = run.narrow(raw, args)
        skipped = paths - by_rule - fresh
        if skipped:
            assert proposal is not None
            narrowed, candidates = proposal
            if by_rule:
                assert narrowed.count("--exclude") == 1
                assert narrowed[-1].startswith("vendor/**,")
            assert candidates == skipped
            raw = preview(narrowed)
            assert run.confirm(raw, candidates)
            expected_message = f"GitLab history: reusing {len(skipped)} clean files."
        else:
            assert proposal is None and reason is not None
            assert run.fallback == reason
            expected_message = f"GitLab history: full review, reason={reason.value}"
        history.report_selection(run)
        assert capsys.readouterr().err.splitlines() == [expected_message]
        expected_reads = [f"/repository/commits/{head}", _PIPELINES]
        if parent_job is not None:
            expected_reads.extend(
                [
                    f"/pipelines/{parent_job + 10}/jobs?per_page=100",
                    f"/jobs/{parent_job + 100}/artifacts/{history.ARTIFACT.name}",
                ]
            )
        assert requests[before:] == expected_reads
        rows = json.loads(raw)["files"]
        assert {row["path"] for row in rows if row["will_review"]} == fresh
        assert {row["path"]: row["exclude_reason"] for row in rows if not row["will_review"]} == (
            dict.fromkeys(by_rule | skipped, "user_exclude")
        )

        # Supply clean terminal observations for full jobs. The native variant exercises
        # the selection previews, while separate producer qualification observes real traces.
        if not skipped:
            run.clean.update(fresh)
            run.verified_paths.update(fresh)
        excluded = len(skipped | by_rule)
        result = {
            "comments": [],
            "_ocr_toolkit": {
                "publication": {"state": "passed"},
                "review_coverage": {
                    "excluded": excluded,
                    "exclusion_reasons": {"user_exclude": excluded},
                },
            },
        }
        run.seal(result)
        proof = history.verify(result.copy())
        assert proof["skipped"] == history._paths(skipped)
        assert proof["body"]["paths"] == history._paths(paths)
        assert proof["body"]["clean"] == history._paths(set() if skipped else fresh)
        return result, proof

    _, baseline = review(1, first, fresh=paths, reason=history.FullReason.NO_PARENT_JOB)
    history.publish(baseline["body"], open_paths=set())
    first_artifact = finish_job(1, first)
    first_inventory = pages[first_artifact]

    child_result, child = review(2, second, fresh={a}, parent_job=1)
    assert history.producer_available(child)
    pages[first_artifact] = {
        **first_inventory,
        "body": {**first_inventory["body"], "clean": []},
    }
    assert not history.producer_available(child)
    del pages[first_artifact]
    assert not history.producer_available(child)
    assert history.verify(child_result.copy()) == child
    pages[first_artifact] = first_inventory
    assert history.producer_available(child)
    assert not history.ARTIFACT.exists()
    second_artifact = finish_job(2, second)
    assert second_artifact not in pages and first_artifact in pages

    _, recovered = review(
        3, third, fresh=paths, parent_job=2, reason=history.FullReason.PARENT_UNAVAILABLE
    )
    history.publish(recovered["body"], open_paths=set())
    assert finish_job(3, third) in pages

    _, next_child = review(4, fourth, fresh={a}, parent_job=3)
    assert history.producer_available(next_child)
    assert not history.ARTIFACT.exists()

    _, filtered = review(
        5,
        fourth,
        fresh=paths - {b},
        by_rule={b},
        parent_job=3,
        reason=history.FullReason.SETTINGS_CHANGED,
    )
    history.publish(filtered["body"], open_paths=set())
    finish_job(5, fourth)
    fifth = _edit(repo, environment, {a: "# Another revision\n"})
    _, partial = review(6, fifth, fresh={a}, by_rule={b}, parent_job=5)
    assert history.producer_available(partial)
    assert partial["skipped"] == history._paths({c, d})
