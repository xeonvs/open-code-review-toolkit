"""Exercise the actual installed local audit CLI outside the source checkout."""

from __future__ import annotations

import json
import stat
import subprocess
import sys
from pathlib import Path


def main() -> int:
    """Smoke-test installed command/worker delivery and remove its synthetic input."""

    if len(sys.argv) != 3:
        raise SystemExit("usage: installed_dlp_audit.py CLI PRIVATE_TEST_ROOT")
    executable = Path(sys.argv[1]).resolve(strict=True)
    root = Path(sys.argv[2]).resolve()
    root.mkdir(mode=0o700)
    state = root / "state"
    environment = {"HOME": str(root), "PATH": ""}
    completed = subprocess.run(
        [str(executable), "dlp-audit", "--state-dir", str(state), "scan", "--stdin"],
        input="The version is wrong.\nUse `version` now.\nCheck [docs](https://example.invalid/%76ersion).\n",
        cwd=root,
        env=environment,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr
    baseline = json.loads(completed.stdout)
    assert baseline["complete"] is True and baseline["units"] == 4
    assert baseline["rejections"] == 0 and "version" not in completed.stdout
    assert baseline["schema_overlap"] == {"plain": 1, "reference": 3, "limited": 0, "unmatched": 0}
    report = (state / f"run-{baseline['run']}.md").read_text()
    assert "Ordinary prose only — 1" in report and "version" not in report
    assert "Field reference or strict match — 3" in report
    command = [str(executable), "dlp-audit", "--state-dir", str(state)]
    replay = subprocess.run(
        [*command, "scan", "--snapshot", baseline["corpus"]],
        cwd=root,
        env={**environment, "OCR_REVIEW_LANGUAGE": "ru"},
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    )
    after = json.loads(replay.stdout)
    assert after["schema_overlap"] == baseline["schema_overlap"]
    translated = (state / f"run-{after['run']}.md").read_text()
    assert "Ссылка на поле или строгое совпадение — 3" in translated and "version" not in translated
    for output in (completed.stdout, replay.stdout, report, translated):
        assert "example.invalid" not in output and "%76ersion" not in output
    comparison = subprocess.run(
        [*command, "compare", baseline["run"], after["run"]],
        cwd=root,
        env=environment,
        capture_output=True,
        text=True,
        timeout=30,
        check=True,
    )
    assert not any(json.loads(comparison.stdout).values())
    assert stat.S_IMODE(state.stat().st_mode) == 0o700
    assert stat.S_IMODE((state / f"run-{baseline['run']}.json").stat().st_mode) == 0o600
    cleanup = subprocess.run(
        [str(executable), "dlp-audit", "--state-dir", str(state), "cleanup", baseline["corpus"]],
        cwd=root,
        env=environment,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert cleanup.returncode == 0, cleanup.stderr
    assert json.loads(cleanup.stdout)["raw_removed"] is True
    assert not list(state.glob("raw-*"))
    print(json.dumps({"installed_audit": True, "private": True, "raw_removed": True}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
