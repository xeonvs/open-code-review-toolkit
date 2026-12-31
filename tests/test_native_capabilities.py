"""Runtime support alone cannot authorize an unqualified native handoff."""

import hashlib
import os
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from ocr_toolkit import native_capabilities, preflight
from ocr_toolkit.diagrams.lifecycle import DiagramExecution
from ocr_toolkit.native_capabilities import supports_native_capability
from tests.diagrams.support import REVIEW_RANGE

QUALIFIED = tuple(
    version
    for version, handoffs in native_capabilities._QUALIFIED_HANDOFFS.items()
    if {"diagram_output", "gitlink_projection"} <= handoffs
)
UNQUALIFIED = (None, "99.99.99", "1.13.0", "v1.13.7", "1.13.7 ")


@pytest.mark.parametrize("version", QUALIFIED)
def test_exact_qualified_versions_enable_optional_diagram_collector(tmp_path, version):
    execution = DiagramExecution.prepare(
        "local",
        local=True,
        native_version=version,
        review_range=REVIEW_RANGE,
        path=tmp_path / "diagram.json",
    )
    assert execution.collector is not None
    assert execution.result.state == "not-generated"
    assert supports_native_capability(version, "gitlink_projection")


@pytest.mark.parametrize("version", UNQUALIFIED)
def test_unqualified_diagram_version_is_optional_and_does_not_create_output(tmp_path, version):
    """Keep future and malformed identities outside optional handoff qualification."""
    path = tmp_path / "diagram.json"
    execution = DiagramExecution.prepare(
        "local",
        local=True,
        native_version=version,
        review_range=REVIEW_RANGE,
        path=path,
    )
    assert execution.result.state == "unsupported"
    assert execution.collector is None
    assert not path.exists()
    assert not supports_native_capability(version, "gitlink_projection")


@given(
    st.one_of(
        st.text(max_size=80),
        st.sampled_from(QUALIFIED),
        st.sampled_from(
            [
                prefix + version + suffix
                for version in QUALIFIED
                for prefix, suffix in (("v", ""), ("", " "), ("", ".0"))
            ]
        ),
    ),
    st.sampled_from(["diagram_output", "gitlink_projection"]),
)
def test_qualification_never_follows_version_prefix_or_a_future_patch(version, capability):
    assert supports_native_capability(version, capability) == (version in QUALIFIED)


def test_query_admission_follows_explicit_qualification_not_url_syntax(monkeypatch):
    url = "https://gateway.example.invalid/v1?tag=one&tag=two&encoded=a%2Fb"
    with pytest.raises(ValueError, match="query parameters"):
        native_capabilities.require_native_inference_url("unqualified", url)
    monkeypatch.setattr(
        native_capabilities,
        "_QUALIFIED_HANDOFFS",
        {"qualified-fixture": frozenset({"inference_query"})},
    )
    native_capabilities.require_native_inference_url("qualified-fixture", url)
    native_capabilities.require_native_inference_url(
        "unqualified", "https://gateway.example.invalid/v1"
    )


def test_preview_only_gitignore_omissions_require_exact_qualification(tmp_path, monkeypatch):
    executable = tmp_path / "ocr"
    payload = b"synthetic qualified binary"
    executable.write_bytes(payload)
    identity = (len(payload), hashlib.sha256(payload).hexdigest())
    capability = "gitignore_preview_exclusions"
    monkeypatch.setattr(
        native_capabilities,
        "_QUALIFIED_LOCAL_ASSETS",
        {
            "1.14.6": {capability: frozenset({identity})},
            "1.14.7": {"local_review_incremental": frozenset({identity})},
        },
    )
    assert (
        preflight.qualified_local_executable_identity(str(executable), "1.14.6", capability)
        == identity
    )
    assert (
        preflight.qualified_local_executable_identity(str(executable), "1.14.7", capability) is None
    )
    executable.write_bytes(payload.upper())
    assert (
        preflight.qualified_local_executable_identity(str(executable), "1.14.6", capability) is None
    )


def test_review_reuse_requires_its_own_exact_handoff(monkeypatch):
    monkeypatch.setattr(
        native_capabilities,
        "_QUALIFIED_HANDOFFS",
        {
            "1.14.5": frozenset({"gitlink_projection"}),
            "1.14.6": frozenset({"local_review_continuation"}),
            "1.14.7": frozenset({"local_review_incremental"}),
        },
    )
    assert not supports_native_capability("1.14.5", "local_review_continuation")
    assert not native_capabilities.supports_reuse_selection("1.14.5")
    assert supports_native_capability("1.14.6", "local_review_continuation")
    assert not native_capabilities.supports_reuse_selection("1.14.6")
    assert not supports_native_capability("1.14.7", "local_review_continuation")
    assert native_capabilities.supports_reuse_selection("1.14.7")
    assert not native_capabilities.supports_reuse_selection("1.14.8")


def test_reuse_requires_the_exact_verified_executable_bytes(tmp_path, monkeypatch):
    version, capability = "1.14.9", "local_review_continuation"
    binary = tmp_path / "ocr"
    original = b"release asset"
    binary.write_bytes(original)
    identity = (len(original), hashlib.sha256(original).hexdigest())
    monkeypatch.setitem(
        native_capabilities._QUALIFIED_LOCAL_ASSETS, version, {capability: frozenset({identity})}
    )
    assert preflight.local_review_executable_qualified(str(binary), version, capability)
    assert not preflight.local_review_executable_qualified(
        str(binary), version, "local_review_incremental"
    )
    binary.write_bytes(b"rebuilt asset")
    assert binary.stat().st_size == len(original)
    assert not preflight.local_review_executable_qualified(str(binary), version, capability)


def test_qualification_closes_descriptor_if_fdopen_fails(tmp_path, monkeypatch):
    binary = tmp_path / "ocr"
    binary.write_bytes(b"verified bytes")
    capability = "local_review_continuation"
    identity = (binary.stat().st_size, hashlib.sha256(binary.read_bytes()).hexdigest())
    version = "1.14.9"
    monkeypatch.setitem(
        native_capabilities._QUALIFIED_LOCAL_ASSETS, version, {capability: frozenset({identity})}
    )
    opened = []

    def unavailable(descriptor, *_args, **_kwargs):
        opened.append(descriptor)
        raise OSError("synthetic fdopen failure")

    monkeypatch.setattr(preflight.os, "fdopen", unavailable)
    assert not preflight.local_review_executable_qualified(str(binary), version, capability)
    assert len(opened) == 1
    with pytest.raises(OSError):
        os.fstat(opened[0])


@pytest.mark.parametrize("version", [None, "1.14.11", "1.14.999", "1.14.12"])
@pytest.mark.parametrize("capability", ["local_review_continuation", "local_review_incremental"])
def test_recovery_stages_only_bytes_qualified_for_the_patch(
    tmp_path, monkeypatch, version, capability
):
    source = tmp_path / "ocr"
    payload = b"official release fixture"
    source.write_bytes(payload)
    home = tmp_path / "private"
    home.mkdir(mode=0o700)
    identity = len(payload), hashlib.sha256(payload).hexdigest()
    monkeypatch.setitem(
        native_capabilities._QUALIFIED_LOCAL_ASSETS, "1.14.12", {capability: frozenset({identity})}
    )
    staged = preflight.stage_local_review_executable(str(source), version, capability, home)
    if version != "1.14.12":
        assert staged is None and not list(home.iterdir())
        return
    assert staged is not None
    source.write_bytes(payload.upper())
    assert Path(staged).parent == home and Path(staged).read_bytes() == payload
    assert Path(staged).stat().st_mode & 0o777 == 0o500
    assert preflight.stage_local_review_executable(str(source), version, capability, home) is None
    assert list(home.iterdir()) == [Path(staged)]


@pytest.mark.parametrize("failure", ["missing", "no-exec", "symlink", "chmod"])
def test_unusable_qualified_patch_leaves_no_staged_copy(tmp_path, monkeypatch, failure):
    binary = tmp_path / "ocr"
    payload = b"synthetic release"
    binary.write_bytes(payload)
    home = tmp_path / "private"
    home.mkdir(mode=0o700)
    capability = "local_review_incremental"
    identity = len(payload), hashlib.sha256(payload).hexdigest()
    monkeypatch.setitem(
        native_capabilities._QUALIFIED_LOCAL_ASSETS, "1.14.12", {capability: frozenset({identity})}
    )
    if failure == "symlink":
        binary.rename(tmp_path / "target")
        binary.symlink_to(tmp_path / "target")
    elif failure == "missing":
        binary.unlink()
    elif failure == "no-exec":
        monkeypatch.setattr(os, "access", lambda *_args: False)
    else:

        def denied(*_args):
            raise PermissionError

        monkeypatch.setattr(os, "fchmod", denied)
    assert preflight.stage_local_review_executable(str(binary), "1.14.12", capability, home) is None
    assert not list(home.iterdir())


def test_read_miss_approval_uses_only_the_probed_asset_bytes(tmp_path, monkeypatch):
    version = preflight.RECOMMENDED_OCR_VERSION
    assert len(native_capabilities.qualified_local_review_assets(version, "file_read_misses")) == 2
    assert not native_capabilities.qualified_local_review_assets("1.14.16", "file_read_misses")
    executable = tmp_path / "ocr"
    original = b"release asset"
    identity = (len(original), hashlib.sha256(original).hexdigest())
    monkeypatch.setitem(
        native_capabilities._QUALIFIED_LOCAL_ASSETS,
        version,
        {"file_read_misses": frozenset({identity})},
    )
    executable.write_bytes(original)
    staged = preflight.stage_local_review_executable(
        str(executable), version, "file_read_misses", tmp_path
    )
    assert staged is not None
    executable.write_bytes(b"rebuilt asset")
    assert preflight.local_review_executable_qualified(staged, version, "file_read_misses")
    assert (
        preflight.stage_local_review_executable(
            str(executable), version, "file_read_misses", tmp_path
        )
        is None
    )


def test_gitlab_stages_verified_asset_without_local_recovery(tmp_path, monkeypatch):
    """Only integrity is needed to preview the GitLab selection."""
    binary = tmp_path / "ocr"
    binary.write_bytes(b"synthetic executable")
    identity = binary.stat().st_size, hashlib.sha256(binary.read_bytes()).hexdigest()
    monkeypatch.setattr(
        native_capabilities,
        "_INVENTORY",
        {
            "legacy": ["local_review_incremental"],
            "candidate": {
                "capabilities": [],
                "local_review_assets": [
                    {"name": "ocr", "size": identity[0], "sha256": identity[1], "capabilities": []}
                ],
            },
        },
    )
    for version in (None, "unknown", "legacy"):
        assert not native_capabilities.verified_executables(version)
    assets = native_capabilities.verified_executables("candidate")
    assert assets == {identity}
    assert not native_capabilities.qualified_local_review_assets(
        "candidate", "local_review_incremental"
    )
    staged = preflight.stage_verified_executable(str(binary), assets, tmp_path)
    assert staged and staged[1] == identity
    binary.write_bytes(b"synthetic executablE")
    assert preflight.stage_verified_executable(str(binary), assets, tmp_path) is None
    assert Path(staged[0]).read_bytes() == b"synthetic executable"
