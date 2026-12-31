"""Register bounded, reproducible property-test profiles for the shared suite."""

from __future__ import annotations

import hashlib
import json
import os
import platform
from collections.abc import Callable
from contextlib import contextmanager
from itertools import zip_longest
from pathlib import Path
from typing import Any, Protocol

import pytest
from hypothesis import settings

from ocr_toolkit import native_capabilities, preflight

settings.register_profile(
    "ocr-ci", max_examples=100, derandomize=True, database=None, deadline=1000, print_blob=False
)
# Hypothesis ignores explicit seeds when derandomize is enabled.
settings.register_profile(
    "ocr-local", parent=settings.get_profile("ocr-ci"), max_examples=1000, derandomize=False
)
settings.load_profile("ocr-ci")


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--native-first",
        action="store_true",
        help="Schedule native OCR tests early across modules.",
    )


@pytest.hookimpl(trylast=True)
def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """Keep long native variants out of the same worker's final queue."""
    if not config.getoption("--native-first"):
        return
    native: dict[Path, list[pytest.Item]] = {}
    ordinary = []
    for item in items:
        if "native_candidate_inventory" in getattr(item, "fixturenames", ()):
            native.setdefault(item.path, []).append(item)
        else:
            ordinary.append(item)
    # xdist queues a second test even with --maxschedchunk=1. Take one case
    # per module per round so adjacent variants can run on different workers.
    items[:] = [item for row in zip_longest(*native.values()) for item in row if item is not None]
    items.extend(ordinary)


@pytest.fixture
def fresh_auto_approve(request: pytest.FixtureRequest) -> None:
    """Keep the CLI approval cache local to the job that sets OCR_AUTO_APPROVE."""
    from ocr_toolkit.posting.settings import auto_approve

    auto_approve.cache_clear()
    request.addfinalizer(auto_approve.cache_clear)


@pytest.fixture
def set_post_mode(
    monkeypatch: pytest.MonkeyPatch, request: pytest.FixtureRequest
) -> Callable[[str], None]:
    """Keep the per-process CLI mode local to each simulated job."""
    from ocr_toolkit.posting.settings import post_mode

    def select(mode: str) -> None:
        monkeypatch.setenv("OCR_POST_MODE", mode)
        post_mode.cache_clear()

    request.addfinalizer(post_mode.cache_clear)
    return select


@pytest.fixture
def isolated_review_workspace(
    tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Keep CLI-owned locks/artifacts outside the developer's active checkout."""

    # Use a separate directory from tmp_path: output-destination tests assert
    # that rejected invocations leave their output directory completely empty.
    monkeypatch.chdir(tmp_path_factory.mktemp("review-workspace"))


def _native_assets(
    releases: list[dict[str, Any]], asset_name: str, receipt: str | None
) -> dict[str, tuple[str, int]]:
    """Select exactly the workflow receipt when qualifying a new executable."""
    if receipt is not None:
        candidate = json.loads(receipt)
        return {candidate["sha256"]: (candidate["version"], candidate["size"])}
    known: dict[str, tuple[str, int]] = {}
    for release in releases:
        if release["status"] != "tested":
            continue
        for asset in release["assets"]:
            if asset["name"] == asset_name:
                known[asset["sha256"]] = (release["version"], asset["size"])
    return known


@pytest.fixture(scope="session")
def native_candidate_inventory() -> Callable[[str], tuple[str, str] | None]:
    """Verify the selected executable against its platform or candidate asset."""

    system = platform.system().lower()
    machine = {"arm64": "arm64", "aarch64": "arm64", "x86_64": "amd64", "AMD64": "amd64"}
    asset_name = f"opencodereview-{system}-{machine.get(platform.machine(), 'unknown')}"
    root = Path(__file__).resolve().parents[1]
    manifest = json.loads((root / "compatibility" / "ocr-support.json").read_text(encoding="utf-8"))
    known = _native_assets(
        manifest["releases"], asset_name, os.environ.get("OCR_QUALIFY_CANDIDATE")
    )

    def select(variable: str) -> tuple[str, str] | None:
        binary = os.environ.get(variable)
        if not binary:
            return None
        with Path(binary).open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
            assert digest in known, "native qualification requires an exact official platform asset"
            version, size = known[digest]
            assert os.fstat(stream.fileno()).st_size == size, (
                "native asset size differs from receipt"
            )
        return binary, version

    return select


@pytest.fixture
def check_darwin_recovery_launches(monkeypatch):
    from ocr_toolkit.darwin_launch import DarwinOCR

    calls = []
    installed = os.environ.get("OCR_FEDERATION_QUALIFY_BINARY")
    original = DarwinOCR.run

    def observe(guard, arguments, **options):
        calls.append((Path(guard.path).resolve(), tuple(arguments)))
        return original(guard, arguments, **options)

    if platform.system() == "Darwin":
        monkeypatch.setattr(DarwinOCR, "run", observe)

    @contextmanager
    def verify(*, resume=False):
        calls.clear()
        yield
        if platform.system() == "Darwin":
            assert installed and calls
            assert all(path == Path(installed).resolve() for path, _ in calls)
            if resume:
                assert any("--resume" in args for _, args in calls)
            assert any("--preview" in args for _, args in calls)
            assert any(
                "--from" in args and "--preview" not in args and ("--resume" in args) == resume
                for _, args in calls
            )

    return verify


@pytest.fixture
def qualified_native_ocr(
    native_candidate_inventory: Callable[[str], tuple[str, str] | None],
    monkeypatch: pytest.MonkeyPatch,
) -> NativeProbe:
    """Admit a verified candidate only inside opt-in tests, before public promotion."""

    def select(variable: str, *, handoff: str | None = None) -> tuple[str, str]:
        candidate = native_candidate_inventory(variable)
        if candidate is None:
            if handoff and os.environ.get("OCR_REQUIRE_NATIVE_RECOVERY") in {"1", "host-policy"}:
                pytest.fail(f"required native recovery missing {variable}")
            pytest.skip(f"set {variable} to an official checksum-verified OCR executable")
        binary, version = candidate
        monkeypatch.setattr(
            preflight, "SUPPORTED_OCR_VERSIONS", (*preflight.SUPPORTED_OCR_VERSIONS, version)
        )
        assert preflight.validate_ocr_binary(executable=binary, announce=False) == version, (
            "native executable version differs from receipt"
        )
        if handoff == "analysis_plan":
            # Only this candidate's isolated test process can exercise an
            # unpublished plan route. Production reads packaged evidence.
            if os.environ.get("OCR_QUALIFY_CANDIDATE"):
                monkeypatch.setitem(
                    native_capabilities._QUALIFIED_HANDOFFS,
                    version,
                    frozenset({"analysis", "analysis_plan", "gitlink_projection"}),
                )
            return binary, version
        if os.environ.get("OCR_QUALIFY_CANDIDATE"):
            capabilities = {"diagram_output", "gitlink_projection"}
            if handoff is not None:
                assert handoff in {"local_review_continuation", "local_review_incremental"}
                capabilities.add(handoff)
                identity = json.loads(os.environ["OCR_QUALIFY_CANDIDATE"])
                monkeypatch.setitem(
                    native_capabilities._QUALIFIED_LOCAL_ASSETS,
                    version,
                    {handoff: frozenset({(identity["size"], identity["sha256"])})},
                )
                if handoff == "local_review_incremental":
                    # The normal selector reads the verified image inventory
                    # separately from recovery capabilities. This candidate
                    # has passed the size and digest check above.
                    monkeypatch.setitem(
                        native_capabilities._INVENTORY,
                        version,
                        {
                            "capabilities": [],
                            "local_review_assets": [
                                {
                                    "name": Path(binary).name,
                                    "size": identity["size"],
                                    "sha256": identity["sha256"],
                                    "capabilities": [],
                                }
                            ],
                        },
                    )
                    capabilities.add("analysis")
            monkeypatch.setitem(
                native_capabilities._QUALIFIED_HANDOFFS,
                version,
                frozenset(capabilities),
            )
        elif handoff is not None and not preflight.local_review_executable_qualified(
            str(Path(binary).resolve(strict=True)), version, handoff
        ):
            if os.environ.get("OCR_REQUIRE_NATIVE_RECOVERY") in {"1", "host-policy"}:
                pytest.fail(f"required native recovery is unqualified for {handoff}")
            pytest.skip(f"the selected OCR asset is unqualified for {handoff}")
        if handoff and platform.system() == "Darwin":
            from ocr_toolkit.darwin_launch import DarwinEnforcementUnavailable, DarwinOCR

            guard = DarwinOCR.identify(str(Path(binary).resolve(strict=True)))
            assert guard is not None
            try:
                guard.verify_host()
            except DarwinEnforcementUnavailable:
                if (
                    os.environ.get("OCR_QUALIFY_CANDIDATE")
                    or os.environ.get("OCR_REQUIRE_NATIVE_RECOVERY") == "1"
                ):
                    pytest.fail("required native recovery needs an enforcing Darwin host")
                pytest.skip(
                    "host cannot enforce installed-image recovery; refusal covered by the CLI contract"
                )
        return binary, version

    return select


class NativeProbe(Protocol):
    def __call__(self, variable: str, *, handoff: str | None = None) -> tuple[str, str]: ...


@pytest.fixture
def checkpoint_output(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Sample short native reviews just before cleanup without sleeping for a heartbeat."""

    import io

    from ocr_toolkit import review_runner
    from ocr_toolkit.review_progress import ReviewProgress

    lines: list[str] = []

    class SampledProgress(ReviewProgress):
        """Use the production phase transitions and a supported memory stream."""

        def __init__(self, _stream: object) -> None:
            self.sink = io.StringIO()
            super().__init__(self.sink)

        def phase(self, stage: str, *, native: Any = None) -> None:
            """Read the actual private session before the runner drops it."""

            if stage == "cleanup":
                self._tick()
                lines.extend(
                    line
                    for line in self.sink.getvalue().splitlines()
                    if line.startswith("OCR file checkpoints:")
                )
            super().phase(stage, native=native)

    monkeypatch.setattr(review_runner, "ReviewProgress", SampledProgress)
    return lines
