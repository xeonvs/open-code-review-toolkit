"""Run the signed enriched selection controls through detached GitLab jobs."""

import json
import tempfile
from dataclasses import dataclass
from pathlib import Path

from ocr_toolkit import cli, gitlab_history, gitlab_history_groups, local_reuse_session
from ocr_toolkit.posting.markers import note_review_revision
from ocr_toolkit.review_range import ReviewRange
from tests.gitlab_history_peer import BOT
from tests.test_gitlab_history_traces import _run_review
from tests.test_posting_timing import _git


def fixture_diffs(root, base, head, paths, *, added=()):
    """Read the plain text fixtures in one Git process, retaining per-file hunks."""
    patch = _git(
        root,
        "diff",
        "--no-renames",
        "--src-prefix=a/",
        "--dst-prefix=b/",
        base,
        head,
        "--",
        *sorted(paths),
    )
    # Hunk content always has a prefix, even when it contains a diff header.
    by_header = {}
    for section in patch.split("\ndiff --git "):
        header, _, body = section.removeprefix("diff --git ").partition("\n")
        assert header not in by_header
        if body.startswith("new file mode ") and "@@" not in body:
            assert header in {f"a/{path} b/{path}" for path in added}
            by_header[header] = ""
        else:
            by_header[header] = body[body.index("@@") :].rstrip() + "\n"
    assert set(by_header) == {f"a/{path} b/{path}" for path in paths}
    return [
        dict(
            old_path=path,
            new_path=path,
            diff=by_header[f"a/{path} b/{path}"],
            **({"new_file": True} if path in added else {}),
        )
        for path in sorted(paths)
    ]


def start_runner(invocation, compat, root, runner, head):
    """Fetch only this revision and its ancestors into a job-private Git store."""
    env = compat.execution._isolated_probe_environment(runner.with_suffix(".home"))
    for key in ("HOME", "TMPDIR", "XDG_CACHE_HOME", "XDG_CONFIG_HOME", "XDG_DATA_HOME"):
        invocation.setenv(key, env[key])
    invocation.setattr(tempfile, "tempdir", env["TMPDIR"])
    runner.mkdir(mode=0o700)
    _git(runner, "init", "-q", "--template=")
    _git(runner, "fetch", "-q", "--no-tags", "--no-recurse-submodules", root.as_uri(), head)
    _git(runner, "checkout", "-q", "--detach", head)
    invocation.chdir(runner)
    invocation.setenv("CI_PROJECT_DIR", str(runner))
    assert (runner / ".git").is_dir()
    assert not (runner / ".git/objects/info/alternates").exists()
    assert not gitlab_history.ARTIFACT.exists()


def without_parent(monkeypatch):
    """Keep normal recording and force a full comparison by withholding the parent."""

    def missing(self, run):
        raise gitlab_history.Fallback(gitlab_history.FullReason.NO_PARENT_JOB)

    monkeypatch.setattr(gitlab_history_groups.GroupHistory, "parent", missing)


def assert_origins(parent, child, retained):
    """Every omitted group keeps its entire signed record across the push."""
    assert child["body"]["parent"] == (parent["mac"] if retained else None)
    current = child["body"]["job"]["job"]
    held = [g for g in child["body"]["groups"] if g["job"] != current]
    assert len(held) == len(retained)
    assert all(g in parent["body"]["groups"] for g in held)


@dataclass
class SignedJobs:
    directory: Path
    root: Path
    monkeypatch: object
    compat: object
    forge: object
    model: str
    peer: object
    paths: set[str]
    rules: bool = False
    diagram_mode: str = "off"
    pair: tuple[str, str] | None = None

    def run(
        self,
        job,
        head,
        *,
        enabled,
        expected_groups,
        guard=None,
        ineligible=None,
        observe=None,
        expect_rejection=False,
    ):
        refs = ReviewRange(self.forge.base, head)
        runner = self.directory / f"runner-{job}"
        output = self.directory / f"output-{job}"
        output.mkdir(mode=0o700)
        diffs = fixture_diffs(self.root, refs.base, head, self.paths)
        self.forge.advance(head, _git(self.root, "rev-parse", f"{head}^"), job, diffs)
        with self.monkeypatch.context() as invocation:
            start_runner(invocation, self.compat, self.root, runner, head)
            if observe is not None:
                observe(runner, head)
            if not enabled:
                without_parent(invocation)
            if guard is not None:
                invocation.setattr(local_reuse_session, "_independent_paths", guard)
            result, endpoints, stages, _ = _run_review(
                output,
                invocation,
                self.compat,
                refs,
                self.peer,
                job=job,
                forge=self.forge,
                gateway=self.model,
                rule_exclusion=self.rules,
                diagram_mode=self.diagram_mode,
                expect_rejection=expect_rejection,
            )
            assignments = {(path,) for path in expected_groups}
            if self.pair:
                assert set(self.pair) <= expected_groups
                assignments.difference_update((path,) for path in self.pair)
                assignments.add(tuple(sorted(self.pair)))
            assert self.peer.groups == assignments
            if expect_rejection:
                assert result is None and not gitlab_history.ARTIFACT.exists()
                return None, None, [], endpoints, stages
            coverage = result["manifest"]["coverage"]
            assert {row["path"] for row in coverage["completed"]} == expected_groups
            assert {row["path"] for row in coverage["excluded"]} == self.paths - expected_groups
            assert not coverage["reused"]
            assert cli.main(["post", "--result", str(output / "result.json")]) == 0
            roots = [
                note
                for note in self.forge.notes.values()
                if note["author"] == BOT
                and note.get("position")
                and note_review_revision(note["body"]) == (head, self.forge.version_id)
            ]
            raw = gitlab_history.ARTIFACT.read_bytes()
            signed = json.loads(raw)
            assert signed["mac"] == gitlab_history._mac(
                gitlab_history_groups.DOMAIN, signed["body"]
            )
            groups = signed["body"]["groups"]
            assert len(groups) == len(assignments) + len(self.paths - expected_groups)
            assert {tuple(sorted(g["members"])) for g in groups if g["job"] == job} == {
                tuple(sorted(map(gitlab_history_groups._tag, members))) for members in assignments
            }
            assert {tuple(g["members"]) for g in groups if g["job"] != job} == {
                (gitlab_history_groups._tag(p),) for p in self.paths - expected_groups
            }
            if ineligible is not None:
                eligible = {p for group in groups if group["eligible"] for p in group["members"]}
                assert eligible == {gitlab_history_groups._tag(p) for p in self.paths - ineligible}
            self.forge.finish(raw)
            return result, signed, roots, endpoints, stages
