"""Public local source grammar, report ownership and refusal before dispatch."""

import os
import stat
import tempfile
from pathlib import Path

import pytest

from ocr_toolkit import cli, local_cli, review_runner
from ocr_toolkit.evidence.artifacts import locked_review_run, repository_artifacts
from tests.test_workspace_capture import repo as repo


@pytest.fixture
def checkout(repo, tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir(mode=0o700)
    for name in tuple(os.environ):
        if name.startswith(("OCR_", "CI_")):
            monkeypatch.delenv(name)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.chdir(repo)
    return home


def _reject(arguments):
    try:
        code = cli.main(arguments)
    except SystemExit as exc:
        code = exc.code
    assert code == 2


@pytest.mark.parametrize("obsolete", ["--continue-local", "--incremental"])
@pytest.mark.parametrize(
    "prefix",
    [
        ["review", "--local", "--result", "r", "--stderr", "e"],
        ["local", "range", "main", "HEAD"],
        ["local", "workspace"],
    ],
)
@pytest.mark.parametrize("separator", [[], ["--"]])
def test_removed_switches_never_reach_setup(checkout, monkeypatch, obsolete, prefix, separator):
    def forbidden(*args, **kwargs):
        pytest.fail("artifact or review work started")

    monkeypatch.setattr(local_cli, "capture_workspace", forbidden)
    monkeypatch.setattr(review_runner, "run_evidence_review", forbidden)
    _reject([*prefix, *separator, obsolete])
    assert not list(checkout.iterdir()) and not Path("r").exists()


@pytest.mark.parametrize(
    "args",
    [
        ["workspace", "--reuse"],
        ["range", "base"],
        ["commit", "HEAD", "--include-untracked", "file"],
        ["workspace", "--plan", "file.md"],
        ["workspace", "--analysis=off", "--plan", "file.md"],
        ["workspace", "--analysis", "--plan", "file.md", "--plan", "other.md"],
        ["workspace", "--analysis=advice", "--plan", "file.md"],
        ["commit", "HEAD", "--analysis=auto", "--analysis-max-tokens-budget", "0"],
        ["workspace", "--analysis", "--", "--analysis=false"],
        ["workspace", "--analysis", "--", "--plan", "file.md"],
        ["range", "base", "head", "--", "--commit", "HEAD"],
        ["workspace", "--", "-cHEAD"],
        ["commit", "HEAD", "--", "--repo=other"],
        ["workspace", "--include-untracked", "private*"],
        ["workspace", "--include-untracked", "../plan.md"],
    ],
)
def test_conflicts_stop_before_outputs_or_model(checkout, monkeypatch, args):
    monkeypatch.setattr(
        review_runner, "run_evidence_review", lambda *a, **kw: pytest.fail("review")
    )
    monkeypatch.setenv("OCR_ANALYSIS", "true")
    _reject(["local", *args])
    assert not list(checkout.iterdir())


@pytest.mark.parametrize("args", [[], ["commit"], ["workspace"], ["range"]])
def test_short_help_groups_only_applicable_options(args, capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(["local", *args, "--help"])
    assert exc.value.code == 0
    help_text = capsys.readouterr().out
    assert "Examples" in help_text
    if not args:
        assert all("ocr-ci local " + name in help_text for name in ("commit", "range", "workspace"))
        assert "--plan" not in help_text
    else:
        assert ("--include-untracked" in help_text) == (args == ["workspace"])
        assert ("--reuse" in help_text) == (args != ["workspace"])
        assert "--analysis --plan FILE" in help_text
        assert help_text.index("Examples") < help_text.index("Advanced output")


@pytest.mark.parametrize("source", ["workspace", "commit", "range"])
@pytest.mark.parametrize("code", [0, 1])
def test_real_capture_and_partial_delivery_use_distinct_private_runs(
    repo, checkout, monkeypatch, capsys, source, code
):
    captures = []
    folders = set()
    (repo / "new.py").write_text("extra = True\n")
    (repo / "more.py").write_text("extra = False\n")

    def record(result, stderr, options, **settings):
        outputs = (result, stderr, settings["report_path"])
        assert {file.name for file in outputs} == {"review.json", "review.stderr", "review.md"}
        assert all(file.parent == result.parent and not file.exists() for file in outputs)
        assert result.parent.parent == checkout / ".ocr-toolkit" / "reports"
        assert result.parent not in folders
        folders.add(result.parent)
        for directory in (result.parent, result.parent.parent, result.parent.parent.parent):
            assert stat.S_IMODE(directory.stat().st_mode) == 0o700
        assert settings["local"] and settings["plan_path"] == "PLAN.md"
        assert settings["reuse"] is (source == "range")
        if source == "workspace":
            snapshot = settings["workspace"]
            assert snapshot.root.is_dir()
            assert set(snapshot.changed) == {"app.py", "new.py", "more.py"}
            captures.append(snapshot.root)
            expected = []
        else:
            assert settings["workspace"] is None
            expected = (
                ["--commit", "HEAD"] if source == "commit" else ["--from", "main", "--to", "HEAD"]
            )
        assert options == [*expected, "--no-filter", "--analysis"]
        with tempfile.TemporaryDirectory() as scratch:
            staged = [Path(scratch) / file.name for file in outputs]
            for file in staged:
                file.touch(mode=0o600)
            settings["delivery"].publish(*staged)
        return code

    monkeypatch.setattr(review_runner, "run_evidence_review", record)
    positionals = {
        "workspace": ["--include-untracked", "new.py", "--include-untracked", "more.py"],
        "commit": ["HEAD"],
        "range": ["main", "HEAD", "--reuse"],
    }[source]
    for _ in range(2):
        assert (
            cli.main(
                [
                    "local",
                    source,
                    "--analysis",
                    *positionals,
                    "--plan",
                    "PLAN.md",
                    "--",
                    "--no-filter",
                ]
            )
            == code
        )
        output = capsys.readouterr()
        assert "Local report" in output.err
        assert any(str(folder / "review.md") in output.err for folder in folders)
    assert len(folders) == 2 and not any(root.exists() for root in captures)
    assert all((folder / "review.json").exists() for folder in folders)


@pytest.mark.parametrize(
    "case",
    [
        "inside",
        "case-checkout",
        "unicode-alias",
        "parent",
        "permissive",
        "alias",
        "state",
        "debug",
        "existing",
        "nested",
        "link",
        "collision",
        "missing-home",
        "relative-home",
        "empty-repo",
    ],
)
def test_unsafe_destinations_do_not_launch_ocr(repo, checkout, tmp_path, monkeypatch, case):
    monkeypatch.setattr(
        review_runner, "run_evidence_review", lambda *a, **kw: pytest.fail("review")
    )
    args = ["local", "commit", "HEAD"]
    target = tmp_path / "prior"
    target.write_text("unchanged")
    root = checkout / ".ocr-toolkit"
    if case == "inside":
        monkeypatch.setenv("HOME", str(repo))
    elif case == "case-checkout":
        args += ["--report", str(repo.with_name(repo.name.swapcase()) / "report")]
    elif case == "unicode-alias":
        args += [
            "--report",
            str(tmp_path / "Résumé"),
            "--stderr",
            str(tmp_path / "re\u0301sume\u0301"),
        ]
    elif case == "parent":
        root.symlink_to(tmp_path, target_is_directory=True)
    elif case == "permissive":
        root.mkdir()
        root.chmod(0o755)
    elif case == "alias":
        args += ["--report", str(target.parent / "same"), "--result", str(target.parent / "same")]
    elif case == "state":
        args += ["--report", str(checkout / ".ocr-toolkit-state" / "report")]
    elif case == "debug":
        args += ["--debug-dir", str(tmp_path / "out"), "--result", str(tmp_path / "out" / "report")]
    elif case == "existing":
        args += ["--stderr", str(target)]
    elif case == "nested":
        args += ["--report", str(tmp_path / "out"), "--stderr", str(tmp_path / "out" / "stderr")]
    elif case == "link":
        (tmp_path / "alias").symlink_to(tmp_path, target_is_directory=True)
        args += ["--result", str(tmp_path / "alias" / "result")]
    elif case == "collision":
        (root / "reports" / "used").mkdir(parents=True, mode=0o700)
        root.chmod(0o700)
        (root / "reports").chmod(0o700)
        monkeypatch.setattr(local_cli.secrets, "token_hex", lambda size: "used")
    elif case == "empty-repo":
        monkeypatch.chdir(tmp_path)
    else:
        monkeypatch.setenv(
            "HOME", "relative" if case == "relative-home" else str(tmp_path / "missing")
        )
    _reject(args)
    assert target.read_text() == "unchanged"
    assert not (repo / ".ocr-toolkit").exists()


def test_explicit_destinations_and_legacy_script_plan(checkout, tmp_path, monkeypatch):
    def record(result, stderr, options, **settings):
        assert result == tmp_path / "result" and stderr == tmp_path / "stderr"
        assert settings["report_path"] == tmp_path / "report"
        assert settings["plan_path"] == "plan.md" and settings["local"]
        assert options == ["--commit", "HEAD", "--analysis"]
        return 0

    monkeypatch.setattr(review_runner, "run_evidence_review", record)
    flags = [
        "--result",
        str(tmp_path / "result"),
        "--report",
        str(tmp_path / "report"),
        "--stderr",
        str(tmp_path / "stderr"),
        "--analysis",
        "--plan",
        "plan.md",
    ]
    assert cli.main(["local", "commit", "HEAD", *flags]) == 0
    assert cli.main(["review", "--local", *flags, "--", "--commit", "HEAD"]) == 0
    assert not list(checkout.iterdir())


def test_workspace_lock_contention_has_no_output(checkout):
    with locked_review_run(repository_artifacts()):
        assert cli.main(["local", "workspace"]) == os.EX_TEMPFAIL
    assert not list(checkout.iterdir())


def test_changed_run_directory_cannot_prove_delivery(checkout, monkeypatch, capsys):
    def replace(result, *_args, **_kwargs):
        result.parent.rename(result.parent.with_name("moved"))
        result.parent.mkdir(mode=0o700)
        (result.parent / "review.md").write_text("different file")
        return 0

    monkeypatch.setattr(review_runner, "run_evidence_review", replace)
    _reject(["local", "commit", "HEAD"])
    assert "Local report saved" not in capsys.readouterr().err


def test_safe_failure_report_is_announced_after_cleanup(checkout, monkeypatch, capsys):
    def fail(*args, report_path, **kwargs):
        with tempfile.TemporaryDirectory() as scratch:
            folder = Path(scratch)
            (folder / "report").write_text("Review stopped.")
            kwargs["delivery"].publish(folder / "result", folder / "stderr", folder / "report")
        raise review_runner.ReviewRunnerError("Review failed safely")

    monkeypatch.setattr(review_runner, "run_evidence_review", fail)
    _reject(["local", "workspace"])
    (report,) = checkout.glob(".ocr-toolkit/reports/*/review.md")
    diagnostic = capsys.readouterr().err
    assert str(report) in diagnostic and "Review failed safely" in diagnostic


@pytest.mark.parametrize("kind", ["missing", "shared", "fifo"])
def test_short_cli_refuses_incomplete_or_shared_staged_report(
    checkout, tmp_path, monkeypatch, capsys, kind
):
    source = tmp_path / "staged.md"
    original = tmp_path / "original"
    original.write_text("caller data")
    if kind == "shared":
        source.hardlink_to(original)
    elif kind == "fifo":
        os.mkfifo(source)

    def incomplete(*_args, delivery, **_kwargs):
        delivery.publish(tmp_path / "missing.json", tmp_path / "missing.log", source)
        return 0

    monkeypatch.setattr(review_runner, "run_evidence_review", incomplete)
    _reject(["local", "commit", "HEAD"])
    assert not list(checkout.glob(".ocr-toolkit/reports/*/review.md"))
    assert "Local report saved" not in capsys.readouterr().err
    assert original.read_text() == "caller data"


@pytest.mark.parametrize("target", ["report", "result", "stderr", "parent", "after", "unrelated"])
def test_short_cli_never_claims_another_writers_file(
    checkout, tmp_path, monkeypatch, capsys, target
):
    folder = tmp_path / "user"
    folder.mkdir()
    flags = [
        value for key in ("report", "result", "stderr") for value in ("--" + key, str(folder / key))
    ]
    other = folder / (target if target in {"result", "stderr"} else "report")

    def race(result, stderr, options, *, delivery, **kwargs):
        if target == "parent":
            folder.rename(tmp_path / "moved")
            folder.mkdir()
        if target == "unrelated":
            other.write_text("another writer")
            raise review_runner.ReviewRunnerError("stopped")
        if target != "after":
            other.write_text("another writer")
        files = [tmp_path / name for name in ("json", "log", "md")]
        for file in files:
            file.write_bytes(b"ours")
        delivery.publish(*files)
        if target == "after":
            other.rename(tmp_path / "old")
            other.write_text("another writer")
        return 0

    monkeypatch.setattr(review_runner, "run_evidence_review", race)
    _reject(["local", "commit", "HEAD", *flags])
    assert other.read_text() == "another writer"
    assert "Local report saved" not in capsys.readouterr().err


@pytest.mark.parametrize(
    "extra",
    [
        ["--result", "private-name"],
        ["--report", "private-name"],
        ["--stderr", "private-name"],
        ["--debug-dir", "private-name"],
        ["--preview"],
        ["--preview=private-name"],
        ["--", "--preview"],
        ["--", "--preview=false"],
        ["--", "-p"],
        ["--", "--output=private-name"],
        ["--", "--plan"],
        ["--", "--resume", "private-name"],
    ],
)
def test_preview_invalid_flags_never_dispatch(checkout, monkeypatch, capsys, extra):
    import json

    def unexpected(*args, **kwargs):
        pytest.fail("preview started review or allocated outputs")

    monkeypatch.setattr(local_cli, "_paths", unexpected)
    monkeypatch.setattr(review_runner, "run_review", unexpected)
    before = dict(os.environ)
    assert cli.main(["local", "commit", "HEAD", "--preview=json", *extra]) == 2
    output = capsys.readouterr()
    assert dict(os.environ) == before
    assert "private-name" not in output.out and not output.err
    assert json.loads(output.out)["decision"] in {"refused", "unknown"}
    assert not list(checkout.iterdir()) and not Path("private-name").exists()


def test_preview_rejects_enabled_telemetry_before_native_setup(checkout, monkeypatch, capsys):
    monkeypatch.setenv("OCR_TELEMETRY_ENABLED", " True ")
    monkeypatch.setattr(local_cli, "run", lambda *a, **k: pytest.fail("native setup started"))
    assert cli.main(["local", "commit", "HEAD", "--preview=json"]) == 2
    assert '"unknown"' in capsys.readouterr().out


def test_preview_invalid_source_and_busy_lock_do_not_leak(checkout, capsys):
    import json

    assert cli.main(["local", "range", "--preview=json", "private-name"]) == 2
    output = capsys.readouterr()
    assert "private-name" not in output.out and not output.err
    assert json.loads(output.out)["reason"] == "invalid"
    with locked_review_run(repository_artifacts()):
        assert cli.main(["local", "commit", "--preview=json", "HEAD"]) == os.EX_TEMPFAIL
    output = capsys.readouterr()
    assert json.loads(output.out)["reason"] == "busy" and not output.err
    assert not list(checkout.iterdir())
