"""Public CLI parser and dispatch contracts."""

from __future__ import annotations

import contextlib
import io
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import pytest

from ocr_toolkit import __version__, cli, configure, mcp_config, preflight, review_runner
from ocr_toolkit.evidence.artifacts import repository_artifacts
from ocr_toolkit.posting import workflow
from ocr_toolkit.result_diagnostics import EVIDENCE_UNCONFIRMED_EXIT
from tests.support import patched_attr


@pytest.mark.parametrize(
    ("local", "option"),
    (
        (False, "--result"),
        (False, "--stderr"),
        (True, "--result"),
        (True, "--stderr"),
        (True, "--report"),
        (True, "--debug-dir"),
    ),
)
@pytest.mark.parametrize("boundary", ("root", "descendant", "alias"))
def test_review_outputs_cannot_use_private_artifact_directory(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    local: bool,
    option: str,
    boundary: str,
) -> None:
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("OCR_REVIEW_CONTEXT_MODE", "off")
    private = repository_artifacts().directory
    output = private if boundary == "root" else private / "nested" / "output"
    if boundary == "alias":
        alias = tmp_path / "output-alias"
        alias.symlink_to(private, target_is_directory=True)
        output = alias / "output"
    defaults = {"--result": tmp_path / "result.json", "--stderr": tmp_path / "stderr"}
    arguments = ["review", *(["--local"] if local else [])]
    for flag, path in {**defaults, option: output}.items():
        arguments.extend((flag, str(path)))
    previous_result = defaults["--result"]
    previous_result.write_text("previous output", encoding="utf-8")

    assert cli.main(arguments) == os.EX_TEMPFAIL
    assert "outside private working artifacts" in capsys.readouterr().err
    assert not private.exists()
    assert not defaults["--stderr"].exists()
    assert not (tmp_path / "result.json.md").exists()
    assert previous_result.read_text(encoding="utf-8") == "previous output"


class CliTests(unittest.TestCase):
    """Bind public command parsing and dispatch to the intended runtime owner."""

    def test_required_subcommands_parse(self) -> None:
        parser = cli.build_parser()

        self.assertEqual(parser.parse_args(["preflight"]).command, "preflight")
        self.assertEqual(parser.parse_args(["configure"]).command, "configure")
        self.assertEqual(parser.parse_args(["mcp-config"]).command, "mcp-config")
        self.assertEqual(parser.parse_args(["post"]).command, "post")
        self.assertEqual(
            parser.parse_args(
                ["dlp-audit", "--state-dir", "/synthetic", "scan", "--stdin"]
            ).command,
            "dlp-audit",
        )

    def test_analysis_publication_requires_exact_flag(self) -> None:
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            cli.main(["post", "--i"])

    def test_invalid_top_level_command_keeps_normal_cli_error(self) -> None:
        with (
            contextlib.redirect_stderr(io.StringIO()) as stderr,
            self.assertRaises(SystemExit) as raised,
        ):
            cli.main(["unknown-command"])
        self.assertEqual(raised.exception.code, 2)
        self.assertIn("invalid choice", stderr.getvalue())

    def test_review_rejects_removed_private_retention_option(self) -> None:
        """Keep the obsolete retention interface absent without a compatibility alias."""
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as raised:
            cli.main(
                [
                    "review",
                    "--result",
                    "result.json",
                    "--stderr",
                    "ocr.log",
                    "--preserve-private-artifacts",
                ]
            )
        self.assertEqual(raised.exception.code, 2)

    def test_review_dispatch_forwards_local_debug_directory(self) -> None:
        """Forward one explicit local diagnostics directory through the normal runner."""
        calls: list[tuple[Path, Path, list[str], bool, Path]] = []

        def run_review(
            result: Path, stderr: Path, arguments: list[str], *, local: bool, debug_dir: Path
        ) -> int:
            """Observe the public CLI handoff without executing a model review."""
            calls.append((result, stderr, arguments, local, debug_dir))
            return 0

        with patched_attr(review_runner, "run_evidence_review", run_review):
            result = cli.main(
                [
                    "review",
                    "--result",
                    "result.json",
                    "--stderr",
                    "ocr.log",
                    "--local",
                    "--debug-dir",
                    "private-debug",
                    "--",
                    "--from",
                    "base",
                    "--to",
                    "head",
                ]
            )
        self.assertEqual(result, 0)
        self.assertEqual(
            calls,
            [
                (
                    Path("result.json"),
                    Path("ocr.log"),
                    ["--from", "base", "--to", "head"],
                    True,
                    Path("private-debug"),
                )
            ],
        )

    def test_review_without_private_handoff_has_distinct_exit(self) -> None:
        def no_handoff(*_args: object, **_kwargs: object) -> int:
            raise review_runner.ReviewRunnerNoHandoff("another review owns this checkout")

        with (
            patched_attr(review_runner, "run_evidence_review", no_handoff),
            contextlib.redirect_stderr(io.StringIO()) as stderr,
        ):
            result = cli.main(["review", "--result", "result.json", "--stderr", "ocr.log"])

        self.assertEqual(result, os.EX_TEMPFAIL)
        self.assertIn("another review owns this checkout", stderr.getvalue())

    def test_top_level_version_uses_centralized_package_metadata(self) -> None:
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout), self.assertRaises(SystemExit) as raised:
            cli.main(["--version"])

        self.assertEqual(raised.exception.code, 0)
        self.assertEqual(stdout.getvalue().strip(), f"ocr-ci {__version__}")

    def test_post_dispatch_forwards_artifact_paths(self) -> None:
        calls: list[list[str]] = []
        with patched_attr(workflow, "main", lambda args: calls.append(args) or 3):
            result = cli.main(["post", "--result", "result.json", "--stderr", "ocr.log"])

        self.assertEqual(result, 3)
        self.assertEqual(calls, [["result.json", "ocr.log"]])

    def test_raw_source_checkout_import_has_no_duplicate_release_version(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            package = Path(directory) / "ocr_toolkit"
            package.mkdir()
            source = Path(__file__).resolve().parents[1] / "src" / "ocr_toolkit" / "__init__.py"
            (package / "__init__.py").write_text(
                source.read_text(encoding="utf-8"), encoding="utf-8"
            )
            command = (
                "import sys; "
                f"sys.path.insert(0, {directory!r}); "
                "import ocr_toolkit; print(ocr_toolkit.__version__)"
            )
            completed = subprocess.run(
                [sys.executable, "-c", command],
                capture_output=True,
                check=True,
                text=True,
            )

        self.assertEqual(completed.stdout.strip(), "0+unknown")


if __name__ == "__main__":
    unittest.main()


@pytest.mark.parametrize("command", ["local workspace", "local commit", "local range", "review"])
def test_analysis_help_explains_limits_and_local_modes(command, capsys):
    with pytest.raises(SystemExit) as exit_info:
        cli.main([*command.split(), "--help"])
    assert exit_info.value.code == 0
    help_text = " ".join(capsys.readouterr().out.split())
    assert "--analysis=auto" in help_text and "--analysis=advice" in help_text
    assert "512,000 bytes and 8,192 lines" in help_text
    assert "default 100,000" in help_text and "Zero means unlimited" in help_text
    assert ("OCR_ANALYSIS=label" in help_text) == (command == "review")


@pytest.mark.parametrize("analysis_args", [("--analysis",), ()])
def test_analysis_reuse_mode_dispatch(
    tmp_path, monkeypatch, capsys, isolated_review_workspace, analysis_args
):
    monkeypatch.delenv("OCR_ANALYSIS_MAX_TOKENS_BUDGET", raising=False)
    if analysis_args:
        monkeypatch.delenv("OCR_ANALYSIS", raising=False)
    else:
        monkeypatch.setenv("OCR_ANALYSIS", "true")

    calls = 0

    def capture_run(_result, _stderr, ocr_args, *, artifacts, state, dlp_enabled):
        nonlocal calls
        calls += 1
        assert "--analysis" not in ocr_args
        assert state.analysis.native_args() == [
            "--analysis",
            "--analysis-max-tokens-budget",
            "100000",
        ]
        assert state.incremental and state.incremental_session is None
        assert dlp_enabled
        assert artifacts.review_run_lock.is_file()
        return 2

    monkeypatch.setattr(review_runner, "_run_evidence_review", capture_run)
    assert (
        cli.main(
            [
                "review",
                "--local",
                "--reuse",
                *analysis_args,
                "--result",
                str(tmp_path / "review.json"),
                "--stderr",
                str(tmp_path / "review.stderr"),
                "--",
                "--from",
                "base",
                "--to",
                "head",
            ]
        )
        == 2
    )
    diagnostic = capsys.readouterr().err
    assert calls == 1
    assert "Behavior/Impact Analysis uses a full review" in diagnostic
    assert "deprecated" not in diagnostic


def test_analysis_settings_do_not_reach_other_commands(monkeypatch):
    monkeypatch.setenv("OCR_ANALYSIS", "true")
    monkeypatch.setenv("OCR_ANALYSIS_MAX_TOKENS_BUDGET", "unrelated")
    monkeypatch.setattr(preflight, "main", lambda *, local=False: 2 if local else 3)
    monkeypatch.setattr(configure, "main", lambda: 4)
    monkeypatch.setattr(mcp_config, "configure_mcp_servers", lambda: 5)
    monkeypatch.setattr(cli.telemetry_cli, "run", lambda args: 6 if args.no_costs else 7)
    assert cli.main(["preflight", "--local"]) == 2
    assert cli.main(["preflight"]) == 3
    assert cli.main(["configure"]) == 4
    assert cli.main(["mcp-config"]) == 5
    assert cli.main(["telemetry", "report", "--no-costs"]) == 6


@pytest.mark.parametrize("reason", ["evidence-use-unconfirmed", "action-unconfirmed"])
def test_advice_cannot_change_review_rejection_codes(monkeypatch, reason):
    from types import SimpleNamespace

    def reject(*args, **kwargs):
        raise review_runner.ReviewRejected(reason, SimpleNamespace(requires_evidence_mcp=True), 0)

    monkeypatch.setattr(review_runner, "run_evidence_review", reject)
    code = cli.main(
        [
            "review",
            "--local",
            "--result",
            "r",
            "--stderr",
            "e",
            "--analysis=advice",
            "--",
            "--commit",
            "HEAD",
        ]
    )
    assert code == (EVIDENCE_UNCONFIRMED_EXIT if reason == "evidence-use-unconfirmed" else 2)


@pytest.mark.parametrize(
    "flags,tail",
    [
        (["--analysis=auto", "--analysis-max-tokens-budget", "0"], []),
        (["--analysis=advice", "--analysis=on"], []),
        (["--analysis"], ["--analysis=off"]),
        (["--analysis-max-tokens-budget", "25"], ["--analysis-max-tokens-budget=20"]),
    ],
)
def test_local_conflicts_and_unlimited_auto_stop_before_model(
    tmp_path, monkeypatch, isolated_review_workspace, flags, tail, capsys
):
    monkeypatch.delenv("OCR_ANALYSIS_MAX_TOKENS_BUDGET", raising=False)
    monkeypatch.setattr(
        review_runner, "_run_evidence_review", lambda *_a, **_kw: pytest.fail("model")
    )
    assert (
        cli.main(
            [
                "review",
                "--local",
                "--result",
                str(tmp_path / "r"),
                "--stderr",
                str(tmp_path / "e"),
                *flags,
                "--",
                "--commit",
                "HEAD",
                *tail,
            ]
        )
        == 2
    )
    if "--analysis=auto" in flags:
        assert (
            "--analysis=auto requires a positive separate Analysis token budget"
            in capsys.readouterr().err
        )


def test_only_toolkit_may_signal_target_retry(monkeypatch):
    args = ["review", "--result", "r", "--stderr", "e", "--", "--commit", "HEAD"]
    monkeypatch.setattr(review_runner, "run_evidence_review", lambda *a, **kw: 77)
    assert cli.main(args) == 2

    def stopped(*args, **kwargs):
        raise review_runner.RetryTargetReview()

    monkeypatch.setattr(review_runner, "run_evidence_review", stopped)
    assert cli.main(args) == 77


def test_poll_interval(monkeypatch):
    for value, expected in [("", 60), ("0", 0), ("17", 17), ("86400", 86400)]:
        monkeypatch.setenv("OCR_REVIEW_FRESHNESS_SECONDS", value)
        assert review_runner.freshness_interval() == expected
    for value in ("-1", "86401", "1.5", "junk"):
        monkeypatch.setenv("OCR_REVIEW_FRESHNESS_SECONDS", value)
        with pytest.raises(review_runner.ReviewRunnerError):
            review_runner.freshness_interval()
