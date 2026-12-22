# Historical OCR evidence

[Archived records](../ocr-archive.json) cover 64 versions through 1.13.13.
The recommendation and rolling support fields reconstruct the earlier policy for
offline validation only. Published Toolkit tags own the exact historical policies.
[Historical notes](../../docs/compatibility-archive.md) describe their original upgrades.

All evidence paths are repository-relative. Files remain at their original
[locations](../evidence/) to preserve links and SHA-256 digests. Run
`PYTHONPATH=src python scripts/ocr_compat.py --manifest compatibility/ocr-archive.json validate`
for offline readback. The contract test `test_archived_catalog_keeps_frozen_evidence_and_asset_digests`
checks the closed inventory. Frozen readers live in `scripts/ocr_compat_history.py`,
`scripts/ocr_qualification/frozen_113.py` and the schema-3 branch of
`scripts/ocr_qualification/contracts.py`. The [schema-4 index](../schema-4-archive.json)
preserves historical 1.14.x checks and their links to subsequent qualification
decisions. Runtime support is defined by the [current manifest](../ocr-support.json).
Toolkit 0.18.5 requires OCR 1.15.0. Do not execute archived binaries.
