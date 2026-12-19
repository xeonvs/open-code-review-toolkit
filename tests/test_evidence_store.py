import json
from urllib.parse import quote, quote_plus

import pytest

from ocr_toolkit.common import redaction
from ocr_toolkit.evidence.store import EvidenceStore, EvidenceStoreError, values


def test_snapshot_scopes_environment_to_one_evidence_operation(monkeypatch):
    original = values.environment_secret_values
    calls = []

    def snapshot():
        calls.append(None)
        return original()

    monkeypatch.setattr(values, "environment_secret_values", snapshot)
    for count, value in enumerate(("fictional first+/!", "fictional second+/!"), start=1):
        monkeypatch.setenv("OCR_LLM_TOKEN", value)
        with values.evidence_redaction_scope(), values.evidence_redaction_scope():
            assert values.redact_value({}) == {}
            assert len(calls) == count - 1
            assert values.redact_value([value, quote(value, safe=""), quote_plus(value)]) == [
                "***",
                "***",
                "***",
            ]
        assert len(calls) == count


def test_large_store_scans_the_environment_once(tmp_path, monkeypatch):
    for index in range(200):
        monkeypatch.setenv(f"FIXTURE_{index}", "synthetic")
    monkeypatch.setenv("OCR_LLM_TOKEN", "fictional first+/!")
    payload = EvidenceStore().to_dict()
    payload["limits"]["max_records_per_kind"] = 1000
    payload["records"] = [
        {
            "kind": "dependency.declared",
            "source_path": "requirements.txt",
            "ref": "head",
            "commit_sha": "a" * 40,
            "value": {"name": f"pkg{index}", "nested": ["fictional first+/!"]},
        }
        for index in range(1000)
    ]
    target = tmp_path / "evidence.json"
    target.write_text(json.dumps(payload), encoding="utf-8")
    original = values.environment_secret_values
    calls = 0

    def snapshot():
        nonlocal calls
        calls += 1
        return original()

    monkeypatch.setattr(values, "environment_secret_values", snapshot)
    monkeypatch.setattr(redaction, "environment_secret_values", snapshot)
    store = EvidenceStore.read(target)
    assert calls == 1
    assert len(store.records) == 1000
    results = [record.to_dict()["value"] for record in store.records]
    assert {item["name"] for item in results} == {f"pkg{i}" for i in range(1000)}
    assert all(item["nested"] == ["***"] for item in results)


def test_read_shares_one_snapshot_and_refreshes_after_rejection(tmp_path, monkeypatch):
    first = "fictional first+/!"
    second = "fictional second+/!"
    sha = "a" * 40
    envelope = EvidenceStore().to_dict()
    record = {
        "kind": "dependency.declared",
        "source_path": "requirements.txt",
        "ref": "head",
        "commit_sha": sha,
        "value": {quote(first, safe=""): [first, second]},
    }
    envelope.update(
        records=[record],
        diagnostics=[f"store {first}"],
        snapshots={
            "head": {
                "ref": "head",
                "commit_sha": sha,
                "record_ids": [],
                "coverage_ids": [],
                "diagnostics": [f"snapshot {quote_plus(first)}"],
            }
        },
        deltas=[
            {
                "kind": "dependency.declared",
                "component": "python",
                "identity": f"package {first}",
                "change": "changed",
                "before": first,
                "after": second,
            }
        ],
    )
    target = tmp_path / "evidence.json"
    target.write_text(json.dumps(envelope), encoding="utf-8")
    snapshots = []
    original = values.environment_secret_values

    def snapshot():
        result = original()
        snapshots.append(result)
        return result

    monkeypatch.setattr(values, "environment_secret_values", snapshot)
    monkeypatch.setattr(redaction, "environment_secret_values", snapshot)
    monkeypatch.setenv("OCR_LLM_TOKEN", first)
    store = EvidenceStore.read(target)
    assert len(snapshots) == 1
    assert store.records[0].to_dict()["value"] == {"***": ["***", second]}
    assert store.diagnostics == ["store ***"]
    assert store.head is not None and store.head.diagnostics == ("snapshot ***",)
    assert (store.deltas[0].identity, store.deltas[0].before) == ("package ***", "***")

    colliding = {**record, "value": {first: "before", quote_plus(first): "after"}}
    target.write_text(json.dumps({**envelope, "records": [record, colliding]}), encoding="utf-8")
    with pytest.raises(EvidenceStoreError, match="records exceed declared limits"):
        EvidenceStore.read(target)
    assert len(snapshots) == 2

    target.write_text(json.dumps(envelope), encoding="utf-8")
    monkeypatch.setenv("OCR_LLM_TOKEN", second)
    store = EvidenceStore.read(target)
    assert len(snapshots) == 3
    assert first not in snapshots[-1] and second in snapshots[-1]
    assert store.records[0].to_dict()["value"] == {quote(first, safe=""): [first, "***"]}
    assert store.deltas[0].after == "***"
