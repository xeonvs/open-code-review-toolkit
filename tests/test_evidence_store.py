def test_snapshot_scopes_environment_to_one_evidence_operation(monkeypatch):
    from urllib.parse import quote, quote_plus

    from ocr_toolkit.evidence.store import values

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
