"""Check private ChatGPT binding across native proof, history and restoration."""

import hashlib
import json
import subprocess
from dataclasses import replace

import pytest

from ocr_toolkit import local_registration, native_capabilities, preflight, review_runner
from tests.test_local_continuation import _payload, _prepare

REGISTRATION = "ab12" * 16
OTHER = "cd34" * 16
RUN = "synthetic-run"


def _proof(identifier=REGISTRATION, run=RUN):
    """Build the native receipt independently of the readback implementation."""

    message = b"\x00".join([b"ocr.chatgpt-binding/v1", identifier.encode(), run.encode()])
    return {"run_id": run, "sha256": hashlib.sha256(message).hexdigest()}


def _partial():
    """Return one completed item and one outstanding item under the original client."""

    result = _payload()
    manifest = result["manifest"]
    manifest["run_id"] = RUN
    manifest["execution"].update(provider="chatgpt", chatgpt_binding=_proof())
    return result


def test_reconstruction_preserves_the_original_proof(tmp_path):
    """The bridge gets a new ID but must retain the old authenticated receipt."""

    def prepare(identifier):
        return _prepare(tmp_path, registration=identifier, auth_scope=identifier)

    session = prepare(REGISTRATION)
    session.admit(_partial(), forbidden=())
    assert session.save()
    assert REGISTRATION not in session.path.read_text()
    assert prepare(OTHER).prior is None
    assert _prepare(tmp_path).prior is None
    retry = prepare(REGISTRATION)
    home = tmp_path / "session"
    bridge = retry.native_session(home)
    assert bridge and bridge != RUN
    (path,) = home.rglob("*.jsonl")
    assert REGISTRATION not in path.read_text()
    manifest = json.loads(path.read_text().splitlines()[-1])["run_manifest"]
    assert manifest["run_id"] == bridge
    assert manifest["execution"]["chatgpt_binding"] == _proof()

    # Even an authenticated checkpoint cannot lend proof from a different client.
    session.pending = replace(session.pending, binding=_proof(OTHER))
    assert session.save()
    assert prepare(REGISTRATION).prior is None


@pytest.mark.parametrize(
    "proof", [None, {}, _proof(OTHER), _proof(run="other"), {**_proof(), "extra": 1}]
)
def test_unconfirmed_work_cannot_seed_a_checkpoint(tmp_path, proof):
    """Reject missing, foreign, stale or open-ended native proof before recovery."""

    result = _partial()
    result["manifest"]["execution"]["chatgpt_binding"] = proof
    with pytest.raises(ValueError, match="registration proof"):
        local_registration.manifest_binding(REGISTRATION, result["manifest"])
    session = _prepare(tmp_path, registration=REGISTRATION, auth_scope=REGISTRATION)
    session.admit(result, forbidden=())
    assert not session.save() and not session.path.exists()


@pytest.mark.parametrize(
    "answer", [REGISTRATION, OTHER, "", "invalid", REGISTRATION + "\nextra", "timeout"]
)
def test_save_requires_the_original_active_registration(tmp_path, monkeypatch, capsys, answer):
    """Exercise post-cleanup staging, status parsing and the actual history writer."""

    store = tmp_path / "auth/chatgpt"
    store.mkdir(mode=0o700, parents=True)
    for name in ("accounts.json", "host.json"):
        account = store / name
        account.write_text("{}")
        account.chmod(0o600)

    def status(args, **options):
        """Simulate only native status output, keeping the real storage checks."""

        assert args == ["staged", "auth", "status", "--registration-id"]
        assert options["env"]["OCR_HOME"] == str(tmp_path)
        assert options["stderr"] == subprocess.DEVNULL
        if answer == "timeout":
            raise subprocess.TimeoutExpired(args, 10)
        options["stdout"].write((answer + "\n").encode())
        return subprocess.CompletedProcess(args, 0)

    monkeypatch.setattr(
        local_registration.preflight, "stage_local_review_executable", lambda *args: "staged"
    )
    monkeypatch.setattr(local_registration.subprocess, "run", status)
    state = review_runner.ReviewRunState(local=True, reuse=True)
    state.registration = local_registration.Registration(store, "ocr", "test", None, REGISTRATION)
    assert REGISTRATION not in repr(state.registration)
    session = _prepare(tmp_path, registration=REGISTRATION, auth_scope=state.bind_history(store))
    session.admit(_partial(), forbidden=())
    state.continuation = session
    assert review_runner._save_local_history(state, 1) is (answer == REGISTRATION)
    assert session.path.exists() is (answer == REGISTRATION)
    stderr = capsys.readouterr().err
    assert REGISTRATION not in stderr and OTHER not in stderr


@pytest.mark.parametrize("version", preflight.SUPPORTED_OCR_VERSIONS)
def test_released_binaries_keep_the_metadata_contract(version):
    """Native ChatGPT login support alone cannot qualify registration binding."""

    assert native_capabilities.supports_native_capability(version, "chatgpt_auth")
    assert not native_capabilities.qualified_local_review_assets(version, "chatgpt_registration")


def test_status_is_mandatory_only_for_the_qualified_executable(tmp_path, monkeypatch):
    """Neither an unrecognized binary nor a broken status command can opt into reuse."""

    binary = tmp_path / "candidate"
    binary.write_bytes(b"synthetic executable")
    asset = (binary.stat().st_size, hashlib.sha256(binary.read_bytes()).hexdigest())
    monkeypatch.setitem(
        native_capabilities._QUALIFIED_LOCAL_ASSETS,
        "candidate",
        {"chatgpt_registration": frozenset({asset})},
    )
    store = tmp_path / "auth/chatgpt"
    executable = str(binary)
    with pytest.raises(ValueError, match="registration is unavailable"):
        local_registration.Registration.prepare(store, executable, executable, "candidate", None)
    binary.write_bytes(b"unqualified executable")
    assert (
        local_registration.Registration.prepare(store, executable, executable, "candidate", None)
        is None
    )
