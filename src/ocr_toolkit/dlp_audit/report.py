"""Pure source-free summaries of diagnostic observations, without inferred verdicts."""

from __future__ import annotations

from collections import Counter
from typing import Any

from ocr_toolkit.common.catalogs import report_labels


def render_report(identity: str, run: dict[str, Any]) -> str:
    """Group roles/proof and aggregate probes without treating hits as defects."""

    labels = report_labels()
    hits = run["hits"]
    groups = Counter((hit["reason"], hit["detector"], hit["role"], hit["proof"]) for hit in hits)
    units: dict[tuple[str, int], dict[str, dict[str, Any]]] = {}
    children: set[tuple[str, str, str]] = set()
    for hit in hits:
        units.setdefault((hit["slot"], hit["unit"]), {})[hit["role"]] = hit
        if hit["unit"]:
            children.add((hit["slot"], hit["role"], hit["reason"]))
    whole = [hit for hit in hits if hit["unit"] == 0]
    repeated = sum((hit["slot"], hit["role"], hit["reason"]) in children for hit in whole)
    single_role = sum(len(roles) == 1 for roles in units.values())
    different = sum(
        len(roles) == 2
        and any(
            roles["text"][key] != roles["existing_code"][key]
            for key in ("reason", "detector", "proof")
        )
        for roles in units.values()
    )
    summary = [
        labels["audit_run"].format(identity=identity),
        labels["audit_complete"].format(
            complete=labels["audit_yes" if run["complete"] else "audit_no"]
        ),
        labels["audit_units"].format(evaluated=run["units"], expected=run["expected_units"]),
        labels["audit_rejected"].format(count=len(hits)),
    ]
    if hits:
        summary.extend(
            (
                labels["audit_locations"].format(count=sum(unit != 0 for _slot, unit in units)),
                labels["audit_whole"].format(count=len(whole)),
                labels["audit_shared"].format(count=repeated),
                labels["audit_separate"].format(count=len(whole) - repeated),
                labels["audit_single"].format(count=single_role),
                labels["audit_differing"].format(count=different),
            )
        )
    lines = ["# " + labels["audit_title"], "", *("- " + item for item in summary)]
    if "schema_overlap" in run:
        lines.extend(("", "## " + labels["audit_overlap"], "", labels["audit_simulation"], ""))
        for key in ("plain", "reference", "unmatched", "limited"):
            lines.append("- " + labels[f"audit_{key}"].format(count=run["schema_overlap"][key]))
    if hits:
        lines.extend(("", "## " + labels["audit_groups"], ""))
    for (reason, detector, role, proof), count in sorted(
        groups.items(), key=lambda row: (-row[1], row[0])
    )[:10]:
        lines.append(f"- {reason} / {detector} / {role} / source-proof={proof}: {count}")
    if hits:
        lines.extend(("", "## " + labels["audit_proof"], ""))
    for (source, syntax), count in sorted(
        Counter(
            (
                hit.get("source_proof", "legacy-unavailable"),
                hit.get("syntax_proof", "legacy-unavailable"),
            )
            for hit in hits
        ).items()
    ):
        lines.append(f"- {source} / syntax={syntax}: {count}")
    if run["errors"]:
        lines.extend(("", "## " + labels["audit_incomplete"], ""))
        for reason, count in sorted(Counter(error["reason"] for error in run["errors"]).items()):
            lines.append(f"- {reason}: {count}")
    lines.extend(
        (
            "",
            labels["audit_records"],
            labels["audit_observations"],
            labels["audit_repeat"],
            labels["audit_privacy"],
        )
    )
    return "\n".join(lines) + "\n"
