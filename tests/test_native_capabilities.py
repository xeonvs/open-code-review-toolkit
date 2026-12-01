"""Runtime support alone cannot authorize an unqualified native handoff."""

import hashlib
import os
import stat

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
    assert not native_capabilities.supports_incremental_selection("1.14.5")
    assert supports_native_capability("1.14.6", "local_review_continuation")
    assert not native_capabilities.supports_incremental_selection("1.14.6")
    assert not supports_native_capability("1.14.7", "local_review_continuation")
    assert native_capabilities.supports_incremental_selection("1.14.7")
    assert not native_capabilities.supports_incremental_selection("1.14.8")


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


def test_staging_uses_the_canonical_basename_and_verified_bytes(tmp_path, monkeypatch):
    asset = b"verified bytes"
    binary = tmp_path / "release-asset"
    binary.write_bytes(asset)
    session = tmp_path / "session"
    session.mkdir(mode=0o700)
    identity = (len(asset), hashlib.sha256(asset).hexdigest())
    capability = "local_review_incremental"
    monkeypatch.setitem(
        native_capabilities._QUALIFIED_LOCAL_ASSETS, "1.14.9", {capability: frozenset({identity})}
    )

    staged = session / "ocr"
    assert preflight.stage_local_review_executable(
        str(binary), "1.14.9", capability, session
    ) == str(staged)
    assert staged.read_bytes() == asset
    assert stat.S_IMODE(staged.stat().st_mode) == 0o500
    assert list(session.iterdir()) == [staged]

    other_session = tmp_path / "other-session"
    other_session.mkdir(mode=0o700)
    binary.write_bytes(b"incorrect byte")
    assert (
        preflight.stage_local_review_executable(str(binary), "1.14.9", capability, other_session)
        is None
    )
    assert list(other_session.iterdir()) == []
    assert staged.read_bytes() == asset


@pytest.mark.parametrize("existing", ["file", "symlink", "dangling"])
def test_staging_preserves_a_preexisting_basename(tmp_path, monkeypatch, existing):
    asset = b"verified bytes"
    binary = tmp_path / "release-asset"
    binary.write_bytes(asset)
    session = tmp_path / "session"
    session.mkdir(mode=0o700)
    identity = (len(asset), hashlib.sha256(asset).hexdigest())
    capability = "local_review_continuation"
    monkeypatch.setitem(
        native_capabilities._QUALIFIED_LOCAL_ASSETS, "1.14.9", {capability: frozenset({identity})}
    )
    target = tmp_path / "existing-target"
    staged = session / "ocr"
    if existing == "file":
        staged.write_bytes(b"existing bytes")
    else:
        if existing == "symlink":
            target.write_bytes(b"existing bytes")
        staged.symlink_to(target)

    assert (
        preflight.stage_local_review_executable(str(binary), "1.14.9", capability, session) is None
    )
    assert list(session.iterdir()) == [staged]
    if existing == "file":
        assert staged.read_bytes() == b"existing bytes"
    else:
        assert staged.readlink() == target
        if existing == "symlink":
            assert target.read_bytes() == b"existing bytes"
        else:
            assert not target.exists()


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
