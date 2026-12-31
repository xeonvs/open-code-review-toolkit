"""Compare shared review inputs separately from Git-bound added file facts."""

from collections import Counter

from ocr_toolkit.evidence.model import CoverageRecord, EvidenceRecord
from ocr_toolkit.evidence.store import EvidenceStore


def additions(store: EvidenceStore) -> set[str]:
    """Use only the inventory deltas the evidence service actually exposes."""
    return {
        d.identity for d in store.safe_deltas if d.kind == "repository.file" and d.change == "added"
    }


def projected(record: EvidenceRecord | CoverageRecord, added: set[str]) -> bool:
    """Coverage, policy and other derived facts always remain shared inputs."""
    return (
        isinstance(record, EvidenceRecord)
        and record.source_path in added
        and record.ref.value == "head"
        and (record.kind, record.provenance)
        in {
            ("repository.file", "git.ls_tree"),
            ("repository.change_category", "evidence.categorize"),
        }
    )


def comparison(
    store: EvidenceStore | None, bootstrap: str, summary: dict[str, object] | None
) -> tuple[str, dict[str, object] | None]:
    """Adjust only comparison copies. OCR and receipts retain the complete inventory."""
    if store is None or summary is None or not (added := additions(store)):
        return bootstrap, summary
    records = [r for r in store.records if projected(r, added)]
    total = len(store.records)
    marker = f"\n## Evidence coverage\n\n- records: {total}; scoped coverage:"
    if summary.get("records") != total or bootstrap.count(marker) > 1:
        return bootstrap, summary
    view = dict(summary, records=total - len(records))
    for key, counts in (
        ("kinds", Counter(r.kind for r in records)),
        ("components", Counter(r.component for r in records)),
        ("deltas", {"added": len(added)}),
        ("delta_kinds", {"repository.file": len(added)}),
    ):
        bucket = summary.get(key)
        if not isinstance(bucket, dict) or any(bucket.get(k, 0) < v for k, v in counts.items()):
            return bootstrap, summary
        view[key] = dict(Counter(bucket) - Counter(counts))
    return bootstrap.replace(marker, marker.replace(str(total), str(view["records"])), 1), view
