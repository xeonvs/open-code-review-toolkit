"""Verify the installed-image launch contract without modifying the installation."""

import os
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from ocr_toolkit.darwin_launch import DarwinOCR


@pytest.mark.skipif(sys.platform != "darwin", reason="requires macOS launch constraints")
def test_macos_rejects_replacement_before_it_can_write(tmp_path, qualified_native_ocr):
    binary, version = qualified_native_ocr(
        "OCR_FEDERATION_QUALIFY_BINARY", handoff="local_review_incremental"
    )
    path = str(Path(binary).resolve(strict=True))
    guard = DarwinOCR.qualify(path, "local_review_incremental")
    assert guard is not None and guard.version == version
    with (tmp_path / "output").open("w+b") as output:
        assert guard.run(["--version"], stdout=output, stderr=output, env={}, timeout=10) == 0
        output.seek(0)
        assert version.encode() in output.read()
        # A harmless substituted executable would print the marker if main() ran.
        output.seek(0)
        output.truncate()
        substituted = replace(guard, path="/usr/bin/printf")
        with pytest.raises(OSError):
            substituted.run(
                ["replacement executed"], stdout=output, stderr=output, env={}, timeout=10
            )
        output.seek(0)
        assert b"replacement executed" not in output.read()


def test_unqualified_file_cannot_select_a_macos_launch_requirement(tmp_path):
    path = tmp_path / "unqualified"
    path.write_text("fixture")
    assert DarwinOCR.qualify(os.fspath(path), "local_review_incremental") is None
