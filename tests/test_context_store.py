"""Hostile persistence and opaque-handle contracts for the context store."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

import pytest

from ocr_toolkit.context import store as context_store
from ocr_toolkit.context.store import ContextStore, ContextStoreError, PendingContextRecord

RUN_ID = "synthetic_run_0001"
POLICY_DIGEST = "a" * 64


def pending(
    *,
    canonical_object: str = "private-object-1",
    expiry: int = 200,
    text: str = "Synthetic admitted issue context.",
) -> PendingContextRecord:
    return PendingContextRecord(
        source="reference:tracker",
        adapter="tracker",
        tenant="engineering",
        canonical_object=canonical_object,
        resource_class="issue",
        descriptor="issue",
        projections={
            "model": {"descriptor": "issue", "text": text},
            "publish": {"descriptor": "issue"},
            "retain": {
                "digest": hashlib.sha256(text.encode()).hexdigest(),
                "expiry": expiry,
                "state": "admitted",
                "version": "v1",
            },
        },
        version="v1",
        digest=hashlib.sha256(text.encode()).hexdigest(),
        mutable=True,
        expiry=expiry,
    )


def remediation_pending(*, expiry: int = 200) -> PendingContextRecord:
    root = "Finding: validate the command argument before execution."
    reply = "The current branch adds the missing validation and regression test."
    digest = hashlib.sha256(f"{root}\n{reply}".encode()).hexdigest()
    return PendingContextRecord(
        source="forge_remediation",
        adapter="gitlab",
        tenant="current_project",
        canonical_object=f"thread-{digest}",
        resource_class="remediation_thread",
        descriptor="remediation_thread",
        projections={
            "model": {
                "descriptor": "remediation_thread",
                "remediation_thread": {
                    "root": {"text": root, "author_pseudonym": "actor-0123456789abcdef"},
                    "anchor_state": "current",
                    "replies": [
                        {
                            "order": 0,
                            "author_class": "user",
                            "author_pseudonym": "actor-fedcba9876543210",
                            "text": reply,
                            "created_at": 110,
                            "updated_at": 120,
                        }
                    ],
                    "completeness": "complete",
                    "counts": {"replies": 1, "resolved": 0, "outdated": 0},
                },
            },
            "publish": {"descriptor": "remediation_thread", "state": "admitted"},
            "retain": {
                "count": 1,
                "digest": digest,
                "expiry": expiry,
                "state": "admitted",
                "version": "v1",
            },
        },
        version="v1",
        digest=digest,
        mutable=True,
        expiry=expiry,
    )


def ci_pending(*, expiry: int = 200) -> PendingContextRecord:
    """Return one exact provider-neutral CI outcome projection."""

    outcome = {
        "check": "functional-tests",
        "revision": "reviewed_head",
        "status": "passed",
        "requirement": "required",
        "scope": {"mode": "declared", "path_prefixes": ["src/", "tests/"]},
        "origin": "same_revision_pipeline",
        "completed_at": 120,
    }
    digest = hashlib.sha256(
        json.dumps(outcome, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    return PendingContextRecord(
        source="forge:ci_outcomes",
        adapter="gitlab",
        tenant="project",
        canonical_object="ci-outcome-safe",
        resource_class="ci_outcome",
        descriptor="ci_outcome",
        projections={
            "model": {"descriptor": "ci_outcome", "ci_outcome": outcome},
            "publish": {"descriptor": "ci_outcome"},
            "retain": {
                "digest": digest,
                "expiry": expiry,
                "state": "passed",
                "version": "120",
            },
        },
        version="120",
        digest=digest,
        mutable=False,
        expiry=expiry,
    )


def commit(path: Path, **kwargs: object) -> ContextStore:
    parameters = {
        "run_id": RUN_ID,
        "policy_digest": POLICY_DIGEST,
        "completeness": {"reference:tracker": "complete"},
        "records": [pending()],
        "created_at": 100,
        "expiry": 200,
        "token_bytes": lambda size: b"x" * size,
    }
    parameters.update(kwargs)
    return ContextStore.commit(path, **parameters)  # type: ignore[arg-type]


def test_context_read_snapshot_expires_after_success_and_failure(tmp_path, monkeypatch):
    from ocr_toolkit.context.dlp import admission

    path = tmp_path / "context.json"
    text = "Synthetic admitted issue context."
    expected = commit(path, records=[pending(text=text)], token_bytes=os.urandom)
    original = admission.environment_secret_values
    snapshots = []

    def snapshot():
        result = original()
        snapshots.append(text in result)
        return result

    def read():
        return ContextStore.read(
            path, expected_run_id=RUN_ID, expected_policy_digest=POLICY_DIGEST, now=101
        )

    monkeypatch.setattr(admission, "environment_secret_values", snapshot)
    assert read() == expected
    monkeypatch.setenv("OCR_LLM_TOKEN", text)
    with pytest.raises(ContextStoreError):
        read()
    monkeypatch.delenv("OCR_LLM_TOKEN")
    assert read() == expected
    assert snapshots == [False, True, False]


def test_context_lifetime_starts_at_creation_in_both_readback_and_handle_resolution(
    tmp_path,
) -> None:
    target = tmp_path / "context.json"
    store = commit(target)
    with pytest.raises(ContextStoreError, match="lifetime"):
        ContextStore.read(
            target, expected_run_id=RUN_ID, expected_policy_digest=POLICY_DIGEST, now=99
        )
    with pytest.raises(ContextStoreError, match="unavailable"):
        store.get(store.records[0].handle, run_id=RUN_ID, policy_digest=POLICY_DIGEST, now=99)


def test_context_readback_rejects_escaped_surrogate_through_its_closed_error(tmp_path) -> None:
    target = tmp_path / "context.json"
    commit(target)
    document = json.loads(target.read_text())
    document["completeness"] = "\ud800"
    target.write_text(json.dumps(document, ensure_ascii=True))
    with pytest.raises(ContextStoreError, match="finite UTF-8 JSON"):
        ContextStore.read(
            target, expected_run_id=RUN_ID, expected_policy_digest=POLICY_DIGEST, now=150
        )


def rewrite_hostile_store(path: Path, payload: dict[str, object]) -> None:
    body = dict(payload)
    body.pop("digest", None)
    payload["digest"] = hashlib.sha256(
        (
            json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\n"
        ).encode()
    ).hexdigest()
    path.write_text(json.dumps(payload), encoding="utf-8")
    os.chmod(path, 0o600)


@pytest.mark.parametrize("field", ("status", "requirement", "origin"))
@pytest.mark.parametrize("value", ([], {}, True, None))
def test_context_readback_rejects_non_string_ci_states(tmp_path, field, value) -> None:
    target = tmp_path / "context.json"
    commit(target, records=[ci_pending()])
    document = json.loads(target.read_text())
    document["records"][0]["projections"]["model"]["ci_outcome"][field] = value
    rewrite_hostile_store(target, document)
    with pytest.raises(ContextStoreError, match="CI outcome state"):
        ContextStore.read(
            target, expected_run_id=RUN_ID, expected_policy_digest=POLICY_DIGEST, now=150
        )


@pytest.mark.parametrize("field", ["descriptor", "source", "completeness"])
def test_listing_metadata_is_admitted_even_without_a_model_descriptor(tmp_path, field):
    path = tmp_path / "context.json"
    commit(path)
    document = json.loads(path.read_text())
    record = document["records"][0]
    for projection in record["projections"].values():
        projection.pop("descriptor", None)
    if field == "completeness":
        document[field] = {"member&#64;example.invalid": "complete"}
    else:
        record[field] = "member&#64;example.invalid"
    rewrite_hostile_store(path, document)
    with pytest.raises(ContextStoreError):
        ContextStore.read(
            path, expected_run_id=RUN_ID, expected_policy_digest=POLICY_DIGEST, now=150
        )


@pytest.mark.parametrize("source", [" forge", "forge\n", " " * 513 + "forge"])
def test_listing_rejects_noncanonical_source_names(tmp_path, source):
    path = tmp_path / "context.json"
    commit(path)
    document = json.loads(path.read_text())
    document["completeness"] = {source: "complete"}
    rewrite_hostile_store(path, document)
    with pytest.raises(ContextStoreError, match="completeness"):
        ContextStore.read(
            path, expected_run_id=RUN_ID, expected_policy_digest=POLICY_DIGEST, now=150
        )


def test_context_store_commits_owner_only_and_resolves_only_minted_handle(tmp_path: Path) -> None:
    path = tmp_path / "context-store.json"
    store = commit(path)
    handle = store.records[0].handle

    assert handle == "ctx1_eHh4eHh4eHh4eHh4eHh4eHh4eHh4eHh4eHh4eHh4eHg"
    assert path.stat().st_mode & 0o777 == 0o600
    assert store.get(handle, run_id=RUN_ID, policy_digest=POLICY_DIGEST, now=150).descriptor == (
        "issue"
    )
    for wrong in ("DEMO-1", "https://example.invalid/1", "ctx1_short"):
        with pytest.raises(ContextStoreError, match="unavailable"):
            store.get(wrong, run_id=RUN_ID, policy_digest=POLICY_DIGEST, now=150)

    assert json.loads(path.read_text(encoding="utf-8"))["schema_version"] == (
        "ocr.context-store/v2"
    )


def test_context_store_admits_only_fixed_remediation_projection(tmp_path: Path) -> None:
    path = tmp_path / "context-store.json"
    store = commit(
        path,
        completeness={"forge_remediation": "complete"},
        records=[remediation_pending()],
    )
    record = store.records[0]
    model = record.projections["model"]

    assert record.resource_class == "remediation_thread"
    assert set(model) == {"descriptor", "remediation_thread"}
    assert model["remediation_thread"]["replies"][0]["order"] == 0  # type: ignore[index]
    serialized = path.read_text(encoding="utf-8")
    assert "current_project" in serialized
    assert "@" not in serialized


@pytest.mark.parametrize(
    "mutation",
    [
        lambda thread: thread.update({"provider_id": "raw-7"}),
        lambda thread: thread["counts"].update({"replies": 0}),
        lambda thread: thread["replies"][0].update({"order": 1}),
        lambda thread: thread["replies"][0].update({"author_class": "toolkit_bot"}),
        lambda thread: thread["root"].update({"text": "person@example.invalid"}),
        lambda thread: thread.update({"anchor_state": "outdated"}),
        lambda thread: thread["counts"].update({"resolved": 3}),
        lambda thread: thread["counts"].update({"outdated": 3}),
    ],
)
def test_context_store_rejects_hostile_remediation_projection(
    tmp_path: Path, mutation: object
) -> None:
    path = tmp_path / "context-store.json"
    candidate = remediation_pending()
    thread = candidate.projections["model"]["remediation_thread"]
    assert callable(mutation) and isinstance(thread, dict)
    mutation(thread)

    with pytest.raises(ContextStoreError, match="remediation"):
        commit(
            path,
            completeness={"forge_remediation": "complete"},
            records=[candidate],
        )
    assert not path.exists()


def test_context_store_keeps_remediation_projection_model_only(tmp_path: Path) -> None:
    path = tmp_path / "context-store.json"
    remediation = remediation_pending()
    remediation.projections["publish"]["remediation_thread"] = remediation.projections["model"][
        "remediation_thread"
    ]
    with pytest.raises(ContextStoreError, match="placement"):
        commit(path, records=[remediation])

    generic = pending()
    generic.projections["model"]["remediation_thread"] = remediation_pending().projections["model"][
        "remediation_thread"
    ]
    with pytest.raises(ContextStoreError, match="placement"):
        commit(path, records=[generic])


def test_context_store_admits_only_closed_immutable_ci_outcome(tmp_path: Path) -> None:
    """Persist scoped status without provider IDs, URLs, users, logs, or artifacts."""

    path = tmp_path / "context-store.json"
    store = commit(
        path,
        completeness={"forge:ci_outcomes": "complete"},
        records=[ci_pending()],
    )
    record = store.records[0]
    serialized = path.read_text(encoding="utf-8")

    assert record.resource_class == "ci_outcome"
    assert record.mutable is False
    assert record.projections["model"]["ci_outcome"]["revision"] == "reviewed_head"  # type: ignore[index]
    for forbidden in ("web_url", "runner", "user", "trace", "pipeline_id", "job_id"):
        assert forbidden not in serialized


@pytest.mark.parametrize(
    "mutation",
    [
        lambda outcome: outcome.update({"provider_url": "https://private.invalid"}),
        lambda outcome: outcome.update({"check": "x" * 129}),
        lambda outcome: outcome.update({"revision": "a" * 40}),
        lambda outcome: outcome.update({"status": "green"}),
        lambda outcome: outcome.update({"requirement": "optional"}),
        lambda outcome: outcome.update({"origin": "pipeline-7"}),
        lambda outcome: outcome["scope"].update({"path_prefixes": ["tests/", "src/"]}),
        lambda outcome: outcome["scope"].update({"path_prefixes": ["/src/"]}),
        lambda outcome: outcome["scope"].update({"path_prefixes": ["src/../tests/"]}),
        lambda outcome: outcome["scope"].update({"path_prefixes": ["src//tests/"]}),
        lambda outcome: outcome["scope"].update({"path_prefixes": ["src\\tests/"]}),
        lambda outcome: outcome.update({"completed_at": 201}),
    ],
)
def test_context_store_rejects_hostile_ci_outcome_projection(
    tmp_path: Path, mutation: object
) -> None:
    """Fail closed when persisted CI context widens or loses its revision binding."""

    candidate = ci_pending()
    outcome = candidate.projections["model"]["ci_outcome"]
    assert callable(mutation) and isinstance(outcome, dict)
    mutation(outcome)

    with pytest.raises(ContextStoreError):
        commit(
            tmp_path / "context-store.json",
            completeness={"forge:ci_outcomes": "complete"},
            records=[candidate],
        )


def test_context_store_rejects_wrong_run_policy_expiry_and_replay(tmp_path: Path) -> None:
    path = tmp_path / "context-store.json"
    store = commit(path)
    handle = store.records[0].handle

    with pytest.raises(ContextStoreError, match="unavailable"):
        store.get(handle, run_id="different_run_001", policy_digest=POLICY_DIGEST, now=150)
    with pytest.raises(ContextStoreError, match="unavailable"):
        store.get(handle, run_id=RUN_ID, policy_digest="b" * 64, now=150)
    with pytest.raises(ContextStoreError, match="unavailable"):
        store.get(handle, run_id=RUN_ID, policy_digest=POLICY_DIGEST, now=200)
    with pytest.raises(ContextStoreError, match="expired"):
        ContextStore.read(
            path,
            expected_run_id=RUN_ID,
            expected_policy_digest=POLICY_DIGEST,
            now=200,
        )
    with pytest.raises(ContextStoreError, match="identity"):
        ContextStore.read(
            path,
            expected_run_id="different_run_001",
            expected_policy_digest=POLICY_DIGEST,
            now=150,
        )

    with pytest.raises(ContextStoreError, match="lifetime"):
        commit(path, expiry=100 + 86_401, records=[pending(expiry=100 + 86_401)])


def test_context_store_rejects_collisions_before_replacing_existing_store(tmp_path: Path) -> None:
    path = tmp_path / "context-store.json"
    original = commit(path)
    original_bytes = path.read_bytes()

    with pytest.raises(ContextStoreError, match="records collide"):
        commit(path, records=[pending(), pending()])
    assert path.read_bytes() == original_bytes
    assert original.records[0].handle

    invalid_projection = pending(canonical_object="private-object-3")
    assert isinstance(invalid_projection.projections["model"], dict)
    invalid_projection.projections["model"]["upstream_id"] = "must-not-survive"
    with pytest.raises(ContextStoreError, match="projection fields"):
        commit(path, records=[invalid_projection])
    assert path.read_bytes() == original_bytes

    with pytest.raises(ContextStoreError, match="record lifetime"):
        commit(path, records=[pending(expiry=100)])
    assert path.read_bytes() == original_bytes

    with pytest.raises(ContextStoreError, match="record lifetime"):
        commit(path, records=[pending(expiry=201)])
    assert path.read_bytes() == original_bytes

    with pytest.raises(ContextStoreError, match="entropy collided"):
        commit(
            path,
            records=[pending(), pending(canonical_object="private-object-2")],
            token_bytes=lambda size: b"z" * size,
        )
    assert path.read_bytes() == original_bytes


def test_context_store_rejects_symlink_hardlink_and_hostile_replace(tmp_path: Path) -> None:
    path = tmp_path / "context-store.json"
    commit(path)

    link = tmp_path / "store-link.json"
    link.symlink_to(path)
    with pytest.raises(ContextStoreError, match="metadata"):
        ContextStore.read(
            link,
            expected_run_id=RUN_ID,
            expected_policy_digest=POLICY_DIGEST,
            now=150,
        )

    hardlink = tmp_path / "store-hardlink.json"
    os.link(path, hardlink)
    with pytest.raises(ContextStoreError, match="metadata"):
        ContextStore.read(
            path,
            expected_run_id=RUN_ID,
            expected_policy_digest=POLICY_DIGEST,
            now=150,
        )
    hardlink.unlink()

    path.write_text('{"schema_version":"ocr.context-store/v1"}', encoding="utf-8")
    os.chmod(path, 0o600)
    with pytest.raises(ContextStoreError):
        ContextStore.read(
            path,
            expected_run_id=RUN_ID,
            expected_policy_digest=POLICY_DIGEST,
            now=150,
        )


def test_context_store_rejects_digest_mismatch_duplicate_keys_and_unsafe_mode(
    tmp_path: Path,
) -> None:
    path = tmp_path / "context-store.json"
    commit(path)
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["records"][0]["descriptor"] = "changed"
    path.write_text(json.dumps(payload), encoding="utf-8")
    os.chmod(path, 0o600)
    with pytest.raises(ContextStoreError, match="digest"):
        ContextStore.read(
            path,
            expected_run_id=RUN_ID,
            expected_policy_digest=POLICY_DIGEST,
            now=150,
        )

    path.write_text('{"run_id":"one","run_id":"two"}', encoding="utf-8")
    os.chmod(path, 0o600)
    with pytest.raises(ContextStoreError, match="duplicate"):
        ContextStore.read(
            path,
            expected_run_id=RUN_ID,
            expected_policy_digest=POLICY_DIGEST,
            now=150,
        )

    commit(path)
    os.chmod(path, 0o644)
    with pytest.raises(ContextStoreError, match="metadata"):
        ContextStore.read(
            path,
            expected_run_id=RUN_ID,
            expected_policy_digest=POLICY_DIGEST,
            now=150,
        )


def test_context_store_rejects_recursive_json_as_closed_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "context-store.json"
    path.write_text("[" * 2_000 + "0" + "]" * 2_000, encoding="utf-8")
    os.chmod(path, 0o600)

    with pytest.raises(ContextStoreError):
        ContextStore.read(
            path,
            expected_run_id=RUN_ID,
            expected_policy_digest=POLICY_DIGEST,
            now=150,
        )

    commit(path)
    monkeypatch.setattr(
        context_store.json,
        "loads",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(RecursionError()),
    )
    with pytest.raises(ContextStoreError, match="malformed"):
        ContextStore.read(
            path,
            expected_run_id=RUN_ID,
            expected_policy_digest=POLICY_DIGEST,
            now=150,
        )


def test_context_store_atomic_setup_failure_closes_descriptor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    descriptors: list[int] = []

    def fail_fchmod(descriptor: int, _mode: int) -> None:
        descriptors.append(descriptor)
        raise OSError("synthetic fchmod failure")

    monkeypatch.setattr(context_store.os, "fchmod", fail_fchmod)
    with pytest.raises(OSError, match="synthetic fchmod"):
        context_store._atomic_write(tmp_path / "context-store.json", b"{}\n")

    assert len(descriptors) == 1
    with pytest.raises(OSError):
        os.fstat(descriptors[0])


def test_context_store_hostile_read_revalidates_projection_semantics(tmp_path: Path) -> None:
    path = tmp_path / "context-store.json"
    mutations = (
        lambda record: record["projections"]["model"].update(  # type: ignore[index,union-attr]
            {"text": {"nested": "must-not-reach-model"}}
        ),
        lambda record: record["projections"]["model"].update(  # type: ignore[index,union-attr]
            {"text": "synthetic@example.invalid"}
        ),
        lambda record: record["projections"]["model"].update(  # type: ignore[index,union-attr]
            {"text": "synthetic&#64;example.invalid"}
        ),
        lambda record: record["projections"]["retain"].update(  # type: ignore[index,union-attr]
            {"expiry": 199}
        ),
        lambda record: record.update({"descriptor": "issue\u200b"}),
    )
    for mutate in mutations:
        commit(path)
        payload = json.loads(path.read_text(encoding="utf-8"))
        record = payload["records"][0]
        mutate(record)
        rewrite_hostile_store(path, payload)
        with pytest.raises(ContextStoreError, match=r"projection|identity"):
            ContextStore.read(
                path,
                expected_run_id=RUN_ID,
                expected_policy_digest=POLICY_DIGEST,
                now=150,
            )


@pytest.mark.parametrize("anchor", ({"path": "docs/guide.md", "line": 8}, {"line": 1}))
def test_context_readback_keeps_admitted_anchor_in_model_projection(tmp_path, anchor):
    path = tmp_path / "context.json"
    commit(path)
    document = json.loads(path.read_text())
    document["records"][0]["projections"]["model"]["anchor"] = anchor
    rewrite_hostile_store(path, document)

    store = ContextStore.read(
        path, expected_run_id=RUN_ID, expected_policy_digest=POLICY_DIGEST, now=150
    )
    record = store.get(store.records[0].handle, run_id=RUN_ID, policy_digest=POLICY_DIGEST, now=150)
    assert record.projections["model"]["anchor"] == anchor
    assert "anchor" not in record.projections["publish"]


@pytest.mark.parametrize(
    ("field", "value", "error"),
    (
        ("anchor", {"path": "docs/guide.md", "url": "unknown"}, "anchor"),
        ("anchor", {"path": ""}, "anchor path"),
        ("anchor", {"line": True}, "anchor line"),
        ("anchor", {"line": 10_000_001}, "anchor line"),
        ("resolved", 1, "boolean"),
        ("count", True, "integer"),
        ("count", 1_000_000_001, "integer"),
        ("author_class", "maintainer", "author class"),
        ("author_pseudonym", "raw-author", "author pseudonym"),
        ("digest", "unknown", "digest"),
    ),
)
def test_context_readback_revalidates_projection_metadata(tmp_path, field, value, error):
    path = tmp_path / "context.json"
    commit(path)
    document = json.loads(path.read_text())
    document["records"][0]["projections"]["model"][field] = value
    rewrite_hostile_store(path, document)

    with pytest.raises(ContextStoreError, match=error):
        ContextStore.read(
            path, expected_run_id=RUN_ID, expected_policy_digest=POLICY_DIGEST, now=150
        )
