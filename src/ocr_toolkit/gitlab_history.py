"""Authenticated review history for trusted detached GitLab MR jobs."""

from __future__ import annotations

import hashlib
import hmac
import os
import sys
from collections import ChainMap, Counter
from dataclasses import dataclass, field, replace
from enum import StrEnum
from pathlib import Path
from subprocess import TimeoutExpired
from tempfile import NamedTemporaryFile
from time import monotonic
from typing import TYPE_CHECKING, Any

from ocr_toolkit import __version__, addition_inputs, gitlab_history_impact
from ocr_toolkit import local_reuse_session as local
from ocr_toolkit.config_writer import ocr_config_path, read_ocr_config
from ocr_toolkit.context.dlp import ForbiddenMatcher, ForbiddenValue
from ocr_toolkit.diagrams.persistence import parse_diagram_payload
from ocr_toolkit.evidence.artifacts import EvidenceArtifacts
from ocr_toolkit.evidence.project import file_review_prefix
from ocr_toolkit.evidence.repository import (
    GitRepositoryReader,
    RepositoryEvidenceBudgetError,
    RepositoryEvidenceError,
    RepositoryReadBudget,
    RepositoryReadTimeout,
)
from ocr_toolkit.evidence.store import EvidenceStore
from ocr_toolkit.evidence.text_contracts import MAX_SOURCE_BYTES
from ocr_toolkit.federation.history import completed_calls, private_settings
from ocr_toolkit.local_reuse_dependencies import NativeDependencies, dependency_path
from ocr_toolkit.local_reuse_files import ExclusionError, exclusion_patterns
from ocr_toolkit.local_reuse_state import DependencyReason, DependencyRefusal, canonical_json
from ocr_toolkit.providers.gitlab import _api_root, _numeric_identifier
from ocr_toolkit.providers.gitlab_ci import (
    MAX_PAGE_BYTES,
    HistoryPages,
    InvalidHistoryArtifact,
    NoParentJob,
    previous_inventory,
)
from ocr_toolkit.result_contract import has_refiled_comment
from ocr_toolkit.review_limits import MAX_FINDINGS, MAX_STATE_BYTES
from ocr_toolkit.review_range import ReviewRange

if TYPE_CHECKING:
    from ocr_toolkit.evidence.gitlink_projection import GitlinkProjection
    from ocr_toolkit.gitlab_history_groups import GroupHistory
    from ocr_toolkit.mcp_config import MCPComposition
    from ocr_toolkit.review_runner import EnrichmentReceipt, ReviewIdentity

KEY = "_ocr_gitlab_history"
ARTIFACT = Path(".ocr-ci-history.json")
LOOKUP_SECONDS = 15
UNAVAILABLE = (
    ValueError,
    TypeError,
    KeyError,
    OSError,
    SyntaxError,
    TimeoutExpired,
    RecursionError,
)


class FullReason(StrEnum):
    """Public job codes. Keep provider messages and paths out of CI logs."""

    PROFILE = "profile"
    ANALYSIS = "analysis"
    DIAGRAM = "diagram"
    NO_PARENT_JOB = "no_parent_job"
    PARENT_UNAVAILABLE = "parent_unavailable"
    INVALID_PROOF = "invalid_proof"
    SETTINGS_CHANGED = "settings_changed"
    CONTEXT_CHANGED = "context_changed"
    HISTORY_LIMIT = "history_limit"
    FILE_SET_CHANGED = "file_set_changed"
    EXCLUDED_FILES = "excluded_files"
    NO_CHANGES = "no_changes"
    NO_INDEPENDENT_FILES = "no_independent_files"
    NO_CLEAN_MATCH = "no_clean_match"
    PREVIEW_INVALID = "preview_invalid"
    PREVIEW_MISMATCH = "preview_mismatch"
    OTHER = "other"


class Fallback(ValueError):
    def __init__(self, reason: FullReason) -> None:
        super().__init__(reason)
        self.reason = reason


def report_selection(run: History | None, unavailable: FullReason = FullReason.PROFILE) -> None:
    """Report only the final selection at dispatch, after all preflight gates."""
    if run and run.skipped and run.repeat:
        print("GitLab history: reusing the published review on this SHA.", file=sys.stderr)
        return
    if run and run.skipped:
        kind = "previously reviewed" if run.groups is not None else "clean"
        print(f"GitLab history: reusing {len(run.skipped)} {kind} files.", file=sys.stderr)
        return
    reason = run.fallback if run else unavailable
    print(f"GitLab history: full review, reason={reason.value}", file=sys.stderr)


def _mac(domain: str, data: object) -> str:
    """Separate private handoffs, settings and public inventory authentication."""
    token = os.environ["GITLAB_API_TOKEN"]
    if not token.strip():
        raise ValueError("missing bot identity")
    key = hmac.digest(token.encode(), b"ocr-ci/gitlab-history/v1/" + domain.encode(), "sha256")
    return hmac.digest(key, canonical_json(data), "sha256").hex()


def _job() -> dict[str, object]:
    """Bind the handoff to a single same-project detached MR job."""
    env = os.environ
    project = _numeric_identifier(env, "CI_PROJECT_ID")
    if (
        env["CI_PIPELINE_SOURCE"] != "merge_request_event"
        or env["CI_MERGE_REQUEST_EVENT_TYPE"] != "detached"
        or env["CI_MERGE_REQUEST_SOURCE_PROJECT_ID"] != project
        or env["CI_MERGE_REQUEST_PROJECT_ID"] != project
    ):
        raise Fallback(FullReason.PROFILE)
    return dict(
        api=_api_root(env),
        project=project,
        mr=_numeric_identifier(env, "CI_MERGE_REQUEST_IID"),
        pipeline=int(_numeric_identifier(env, "CI_PIPELINE_ID")),
        job=int(_numeric_identifier(env, "CI_JOB_ID")),
        name=env["CI_JOB_NAME"],
        head=env["CI_COMMIT_SHA"],
        base=env["CI_MERGE_REQUEST_DIFF_BASE_SHA"],
    )


def _paths(names: set[str]) -> list[str]:
    """Omit raw filenames from the project-readable artifact."""
    return sorted(dependency_path(name) for name in names)


@dataclass
class HistoryLookup:
    """One review or post walk. Never share mutable forge state across phases."""

    deadline: float
    listings: HistoryPages = field(default_factory=HistoryPages, repr=False)
    remaining: int = MAX_STATE_BYTES
    copies: dict[str, Any] = field(default_factory=dict, repr=False)
    export: dict[str, Any] | None = field(default=None, repr=False)
    pointer: str | None = None
    origins: set[int] = field(default_factory=set)
    carried: set[str] | None = None

    def observe(self, body: dict[str, Any]) -> None:
        """Track the jobs that supplied results still used by the direct parent."""
        if body.get("version") == 2:
            if self.pointer is None:
                self.origins = {g["job"] for g in body["groups"] if g["eligible"]}
        elif "carried" in body:
            if self.carried is None:
                self.carried = set(body["carried"])
            else:
                self.carried.intersection_update(body["carried"])
        self.pointer = body.get("parent")

    @staticmethod
    def can_copy(body: dict[str, Any]) -> bool:
        return bool(body.get("parent")) and not (
            body.get("unlinked") or any(g["findings"] for g in body.get("groups", []))
        )

    def transfer_only(self, body: dict[str, Any]) -> bool:
        if not self.can_copy(body):
            return False
        if body.get("version") == 2:
            return body["job"]["job"] not in self.origins
        return self.carried is not None and self.carried.issubset(body["carried"])

    def parent(self, child: dict[str, object], scope: str, domain: str) -> dict[str, Any]:
        body = read_parent_inventory(
            child, scope, domain=domain, deadline=self.deadline, lookup=self
        )
        self.remaining -= len(canonical_json(body))
        if self.remaining < 0:
            raise Fallback(FullReason.HISTORY_LIMIT)
        if self.export is not None and self.can_copy(body):
            self.export[self.pointer or _mac(domain, body)] = body
        return body


def _previous(
    scope: str, *, export: dict[str, Any] | None = None, deadline: float | None = None
) -> dict[str, Any]:
    """Verify the live producer and every partial link back to its full inventory."""
    if deadline is None:
        deadline = monotonic() + LOOKUP_SECONDS
    lookup = HistoryLookup(deadline, export=export)
    first = lookup.parent(_job(), scope, "inventory")
    if "parent" not in first:
        return first
    child = first
    reader = GitRepositoryReader(Path.cwd(), local_only=True, deadline=deadline, command_timeout=5)
    while "parent" in child:
        lookup.observe(child)
        parent = lookup.parent(child["job"], scope, "inventory")
        if child["paths"] != parent["paths"]:
            previous = {e.path for e in reader.list_objects(parent["job"]["head"])}
            current = {e.path for e in reader.list_objects(child["job"]["head"])}
            if not previous < current or child["paths"] != sorted(
                parent["paths"] + _paths(current - previous)
            ):
                raise Fallback(FullReason.INVALID_PROOF)
        if (
            _mac("inventory", parent) != child["parent"]
            or not set(child["carried"]) <= set(child["clean"])
            or not set(child["carried"]) <= set(parent["clean"])
            or not set(child["clean"]) <= set(parent["clean"]).union(parent.get("unchanged", ()))
            or not reader.is_sole_parent(parent["job"]["head"], child["job"]["head"])
        ):
            raise Fallback(FullReason.INVALID_PROOF)
        if monotonic() >= deadline:
            raise TimeoutError
        child = parent
    return first


def read_parent_inventory(
    job: dict[str, object],
    scope: str,
    *,
    domain: str,
    deadline: float | None = None,
    lookup: HistoryLookup | None = None,
) -> dict[str, Any]:
    """Authenticate one edge relative to the child, including its pipeline ceiling.

    Start at the current detached job. Only a previously authenticated job
    may be used for a further lookup. Keep different inventory formats in
    separate MAC domains. This proves provenance, not eligibility to skip.
    """
    environment = ChainMap({"CI_PIPELINE_ID": str(job["pipeline"])}, os.environ)
    relay = None
    if lookup is not None and lookup.pointer is not None and lookup.pointer in lookup.copies:
        candidate = lookup.copies[lookup.pointer]
        if not isinstance(candidate, dict) or not hmac.compare_digest(
            _mac(domain, candidate), lookup.pointer
        ):
            raise Fallback(FullReason.INVALID_PROOF)
        if lookup.transfer_only(candidate):
            relay = candidate
    try:
        parent, pipeline, jid, raw = previous_inventory(
            str(job["head"]),
            environment,
            deadline=deadline,
            listings=lookup.listings if lookup else None,
            relay_job_id=relay["job"]["job"] if relay is not None else None,
            prefer_current=lookup is not None and lookup.pointer is None,
            relay_pipeline=relay["job"]["pipeline"] if relay is not None else None,
        )
    except NoParentJob as exc:
        raise Fallback(FullReason.NO_PARENT_JOB) from exc
    except InvalidHistoryArtifact as exc:
        raise Fallback(FullReason.INVALID_PROOF) from exc
    except UNAVAILABLE as exc:
        raise Fallback(FullReason.PARENT_UNAVAILABLE) from exc
    expected = {**job, "head": parent, "pipeline": pipeline, "job": jid}
    if isinstance(raw, dict) and "repeat" in raw:
        # A read-only rerun is never a review origin. Follow its single signed
        # pointer straight to the live producer, even after many reruns.
        pointer = raw["repeat"]
        if (
            not isinstance(pointer, dict)
            or pointer.get("job") != expected
            or raw.get("mac") != _mac("repeat-pointer", pointer)
            or not 0 < pointer["origin"] < pipeline
        ):
            raise Fallback(FullReason.INVALID_PROOF)
        parent, pipeline, jid, raw = previous_inventory(
            parent,
            environment,
            deadline=deadline,
            listings=lookup.listings if lookup else None,
            origin=pointer["origin"],
        )
        expected.update(pipeline=pipeline, job=jid)
        if not isinstance(raw, dict) or raw.get("mac") != pointer["producer"]:
            raise Fallback(FullReason.INVALID_PROOF)
    if relay is not None:
        if relay["job"] != expected or relay["scope"] != scope:
            raise Fallback(FullReason.INVALID_PROOF)
        return relay
    if (
        not isinstance(raw, dict)
        or raw.keys() - {"relays"} != {"body", "mac"}
        or not isinstance(raw.get("relays", {}), dict)
        or not isinstance(raw["mac"], str)
    ):
        raise Fallback(FullReason.INVALID_PROOF)
    body = raw.get("body")
    if not isinstance(body, dict) or not raw["mac"].isascii():
        raise Fallback(FullReason.INVALID_PROOF)
    try:
        expected_mac = _mac(domain, body)
    except (ValueError, RecursionError) as exc:
        # A decoded number can still be outside canonical JSON, e.g. 1e9999.
        raise Fallback(FullReason.INVALID_PROOF) from exc
    if (
        not hmac.compare_digest(raw["mac"], expected_mac)
        or body.get("job") != expected
        or not isinstance(body.get("scope"), str)
    ):
        raise Fallback(FullReason.INVALID_PROOF)
    if body.get("scope") != scope:
        raise Fallback(FullReason.SETTINGS_CHANGED)
    if lookup is not None and lookup.pointer is None:
        # Entries are untrusted until reached through a verified parent MAC.
        lookup.copies = raw.get("relays", {})
    return body


@dataclass
class History:
    """Hold only this invocation's qualified preview, proposal and verified selection."""

    refs: ReviewRange
    scope: str
    matcher: ForbiddenMatcher
    full: dict[str, local.PreviewFile] = field(default_factory=dict)
    previous: dict[str, Any] | None = None
    skipped: set[str] = field(default_factory=set)
    clean: set[str] = field(default_factory=set)
    verified_paths: set[str] = field(default_factory=set)
    observed: bool = False
    filtered_clean: set[str] = field(default_factory=set)
    fallback: FullReason | DependencyReason = FullReason.OTHER
    groups: GroupHistory | None = None
    diagram: bool = False
    federation_key: str | None = field(default=None, repr=False)
    metadata_live: dict[str, str] = field(default_factory=dict, repr=False)
    relocation_checked: bool = False
    analysis: bool = False
    diff_version: int | None = None
    repeat: bool = False
    selection_rule: tuple[str, str] | None = field(default=None, repr=False)

    @classmethod
    def prepare(
        cls,
        identity: ReviewIdentity,
        refs: ReviewRange,
        args: list[str],
        artifacts: EvidenceArtifacts,
        bootstrap: str,
        store: EvidenceStore,
        summary: dict[str, object],
        secrets: tuple[str, ...],
        *,
        enrichment: EnrichmentReceipt | None = None,
        projection: GitlinkProjection | None = None,
        composition: MCPComposition | None = None,
        diagram_run_id: str | None = None,
    ) -> History:
        """Normalize only invocation-specific paths and head markers in reviewed inputs."""
        job = _job()
        if (
            job["head"] != refs.head
            or job["base"] != refs.base
            or job["project"] != identity.project_id
            or job["mr"] != identity.merge_request_iid
            or str(job["job"]) != identity.ci_job_id
            or identity.target_protection != "protected"
            or not identity.has_protected_policy
            or identity.context_mode not in {"off", "metadata", "enriched"}
            or (identity.context_mode == "enriched") != (enrichment is not None)
            or os.path.lexists(ARTIFACT)
        ):
            raise Fallback(FullReason.PROFILE)
        options, _ = local._option(args, "--to")
        options, _ = local._option(options, "--background-file")
        options, rule = local._option(options, "--rule")
        layers = [Path(".opencodereview/rule.json"), ocr_config_path().with_name("rule.json")]
        if rule is not None:
            if rule != str(artifacts.policy_rules):
                raise Fallback(FullReason.PROFILE)
            layers.append(artifacts.policy_rules)
        marker = f"- head: `{refs.head}`\n"
        if marker not in bootstrap or summary.get("head") != refs.head:
            raise ValueError("unbound evidence")
        runtime = read_ocr_config()
        # Invocation-specific sockets never serve as a stable tool identity.
        servers = runtime.pop("mcp_servers", None)
        if composition is not None and servers != composition.payload:
            raise Fallback(FullReason.PROFILE)
        diagram = diagram_run_id is not None
        if diagram_run_id is not None:
            from ocr_toolkit.mcp_config import BUILTIN_EVIDENCE_SERVER

            if composition is None or artifacts.bootstrap.read_text(encoding="utf-8") != bootstrap:
                raise Fallback(FullReason.DIAGRAM)
            builtin = {BUILTIN_EVIDENCE_SERVER: composition.payload[BUILTIN_EVIDENCE_SERVER]}
            if local._file_review_runtime({"mcp_servers": builtin}, diagram_run_id) is None:
                raise Fallback(FullReason.DIAGRAM)
        rule_layers = [local._rule_layer(path) for path in layers]
        inputs: dict[str, Any] = dict(
            toolkit=__version__,
            options=options,
            runtime=runtime,
            rules=rule_layers,
            target=[
                identity.target_sha,
                identity.target_branch,
                identity.policy_sha,
                identity.policy_branch,
                identity.policy_project_id,
            ],
            bootstrap=bootstrap.replace(marker, "- head: <head>\n", 1),
            summary={**summary, "head": "<head>"},
            evidence=local._shared_evidence(
                store,
                bound_invocations=frozenset(
                    {"gitlab.environment:CI_PIPELINE_ID", "gitlab.environment:CI_JOB_ID"}
                ),
            ),
            routing={
                key: value
                for key, value in os.environ.items()
                if key.lower() in local._HTTP_ROUTING_SETTINGS
            },
        )
        matcher = ForbiddenMatcher.compile(
            tuple(ForbiddenValue(v, "operator_secret") for v in secrets)
        )
        bound = None
        if composition is not None and composition.external_servers:
            bound = _mac(
                "mcp-settings-v1", private_settings(profile="gitlab_mr", composition=composition)
            )
            inputs.update(federation=bound)
        groups = None
        metadata_live = {}
        # Executable verification belongs to each job. Across pushes we
        # compare signed review inputs and confirm exclusions with current OCR.
        if identity.context_mode == "off":
            inputs["bootstrap"], inputs["summary"] = addition_inputs.comparison(
                store, inputs["bootstrap"], inputs["summary"]
            )
        else:
            from ocr_toolkit.gitlab_history_context import capture

            admitted = capture(identity, enrichment, artifacts, store, bootstrap, summary)
            inputs.update(
                bootstrap=admitted.bootstrap,
                summary=admitted.summary,
                evidence=admitted.evidence,
                author=identity.mr_author_id,
            )
            inputs[identity.context_mode] = admitted.scope
            if enrichment is None:
                if not admitted.eligible or identity.context is None:
                    raise Fallback(FullReason.CONTEXT_CHANGED)
                metadata_live["metadata"] = _mac(
                    "post-metadata", [identity.context.evidence_value(), identity.mr_author_id]
                )
            else:
                from ocr_toolkit.gitlab_history_groups import GroupHistory

                if projection is None or enrichment.legacy_policy or projection.binary_paths:
                    raise Fallback(FullReason.PROFILE)
                groups = GroupHistory.prepare(refs, projection, admitted, identity, enrichment)
                if bound is not None:
                    groups.live["federation"] = bound
        if diagram:
            # Only strip the fixed suffix after capture has verified the real
            # instructions. An ordinary review with a longer overview won't match.
            inputs["bootstrap"] = file_review_prefix(inputs["bootstrap"])
        selection_rule = None
        if groups is not None and rule is not None and identity.repository_rule and rule_layers[-1]:
            selection_rule = (identity.repository_rule, rule_layers[-1])
            inputs["repository_rule"] = identity.repository_rule
        domain = "group-settings-v2" if groups is not None else "settings"
        return cls(
            refs,
            _mac(domain, inputs),
            matcher,
            groups=groups,
            diagram=diagram,
            diff_version=identity.diff_version_id,
            federation_key=bound,
            metadata_live=metadata_live,
            selection_rule=selection_rule,
        )

    def inventory_scope(self) -> str:
        """Bind native exclusions separately from the skips proposed by Toolkit."""
        # A header-only path stays in the inventory and loses clean credit
        # through active selection. It is not a change to the exclusion policy.
        excluded = {
            p: row for p, row in self.full.items() if not row.selected and row.reason != "unchanged"
        }
        if self.groups is not None or not excluded:
            return self.scope
        return _mac("inventory-exclusions", [self.scope, local._preview_digest(excluded)])

    def exclusions(self) -> dict[str, str]:
        return {
            p: "user_exclude" if p in self.skipped else row.reason
            for p, row in self.full.items()
            if not row.selected or p in self.skipped
        }

    def propose(self, raw: bytes) -> set[str]:
        """Verify the selection or its additive extension before testing dependencies."""
        try:
            preview = local._preview(raw)
        except local.PreviewLimit:
            raise
        except UNAVAILABLE as exc:
            raise Fallback(FullReason.PREVIEW_INVALID) from exc
        active = {p for p, row in preview.items() if row.selected}
        if preview and not active:
            raise Fallback(FullReason.EXCLUDED_FILES)
        if not preview or any(
            row.status not in {"added", "modified"} or not local._path_admitted(path, self.matcher)
            for path, row in preview.items()
        ):
            raise Fallback(FullReason.PREVIEW_INVALID)
        self.full = preview
        if self.analysis:
            raise Fallback(FullReason.ANALYSIS)
        deadline = monotonic() + 24
        prior = (
            self.groups.parent(self)
            if self.groups is not None
            else _previous(self.inventory_scope())
        )
        selected = set(preview)
        parent = prior["job"]["head"]
        if parent == self.refs.head:
            from ocr_toolkit.posting.gitlab import load_gitlab_config
            from ocr_toolkit.posting.history import readback

            if not prior.get("published") or prior["published"]["inputs"] != self.repeat_inputs():
                raise Fallback(FullReason.SETTINGS_CHANGED)
            if self.groups is not None:
                # The enriched snapshot was acquired with the review context.
                if prior["published"]["discussion"] != self.groups.discussion:
                    raise Fallback(FullReason.CONTEXT_CHANGED)
            else:
                config = load_gitlab_config()
                if (
                    config is None
                    or readback(config, head=parent, base=self.refs.base, deadline=deadline).digest
                    != prior["published"]["discussion"]
                ):
                    raise Fallback(FullReason.CONTEXT_CHANGED)
            self.previous = prior
            self.repeat = True
            return active
        reader = GitRepositoryReader(
            Path.cwd(),
            local_only=True,
            max_file_bytes=MAX_SOURCE_BYTES,
            command_timeout=5,
            deadline=deadline,
        )
        try:
            # The group chain checks this edge against local Git during acquisition.
            direct = self.groups is not None or reader.is_sole_parent(parent, self.refs.head)
        except (RepositoryReadTimeout, RepositoryEvidenceBudgetError):
            raise
        except RepositoryEvidenceError as exc:
            raise Fallback(FullReason.PARENT_UNAVAILABLE) from exc
        if not direct:
            raise Fallback(FullReason.PARENT_UNAVAILABLE)
        old = {entry.path: entry for entry in reader.list_objects(parent)}
        new = {entry.path: entry for entry in reader.list_objects(self.refs.head)}
        changed = local._changed_paths(old, new)
        added = new.keys() - old.keys()
        if self.groups is None and prior["paths"] != _paths(selected - added):
            raise Fallback(FullReason.FILE_SET_CHANGED)
        if (
            not changed <= active
            or not selected <= new.keys()
            or any(not local._regular(new[p]) or preview[p].status != "added" for p in added)
            or any(
                not local._regular(old[p])
                or not local._regular(new[p])
                or old[p].mode != new[p].mode
                for p in selected - added
            )
        ):
            raise Fallback(FullReason.FILE_SET_CHANGED)
        if not changed:
            raise Fallback(FullReason.NO_CHANGES)
        # OCR owns reviewability. Match the signed producer's clean entries to
        # unchanged native selections before doing any dependency analysis.
        selection_rule = self.selection_rule
        if selection_rule and selection_rule[0] in selected:
            selection_rule = None
        mentions = None
        impact_seeds = changed
        renewed: set[str] = set()
        recent: set[str] = set()
        isolated = None
        if self.groups is not None:
            allowed = self.groups.previous_members(prior, preview, added, changed)
            candidates = self.groups.candidates(prior, allowed)
            if self.diagram:
                if not candidates:
                    raise Fallback(FullReason.NO_INDEPENDENT_FILES)
                witnesses = None
                companions: set[str] = set()
                owner = min(active)
                edits = changed - added
                # Only standalone suppliers can stop a reverse traversal.
                # Establish this from every signed edge before following reads.
                if edits and prior["unlinked"]:
                    from ocr_toolkit.gitlab_history_groups import _tag

                    if any(_tag(p) in prior["unlinked"] for p in edits):
                        isolated = self.groups.isolated_candidates(prior, candidates)
                # Older groups can mention paths now retained only as context.
                observed = (
                    self.groups.previous_readers(
                        prior, changed, selected, isolated=isolated if len(changed) > 1 else None
                    )
                    & active
                )
                verify_callers = bool(edits) and (not observed or len(changed) > 1)
                if not verify_callers:
                    isolated = None
                elif isolated is None and (
                    owner in edits
                    or any(b["unlinked"] for b in (prior, *self.groups.older))
                    or self.groups.restored_tags()
                ):
                    # An edited owner or unmatched thread rules out a common
                    # caller proof. Check standalone candidates instead.
                    isolated = self.groups.isolated_candidates(prior, candidates)
                if isolated is not None and not added:
                    # Check direct completions from their actual origin. Older
                    # carried groups still require the full signed chain.
                    renewed = self.groups.renewed_candidates(prior, candidates - observed, changed)
                    isolated -= renewed
                if isolated == set() and not renewed:
                    raise Fallback(FullReason.NO_INDEPENDENT_FILES)
                versions, removals = (
                    self.groups.impact_versions(
                        prior,
                        reader,
                        old,
                        edits,
                        active,
                        observed=bool(observed),
                        isolated=isolated is not None,
                    )
                    if verify_callers and (isolated is None or isolated)
                    else ((), ())
                )
                if isolated is not None:
                    # A carried result must survive every intervening edit.
                    isolated.difference_update(*versions, *removals)
                    if not isolated and not renewed:
                        raise Fallback(FullReason.NO_INDEPENDENT_FILES)
                    candidates = isolated
                    impact_seeds = active - isolated
                mentions = local.repository_links(
                    reader,
                    new,
                    old,
                    changed,
                    selection_rule=selection_rule,
                    versions=versions,
                    selected=active,
                )
                ignored = (
                    selection_rule[0]
                    if selection_rule and selection_rule[0] not in mentions
                    else None
                )
                if verify_callers and isolated is None:
                    impact_seeds = edits.union(*versions)
                    witnesses = gitlab_history_impact.component_callers(
                        local.linked_components(mentions, impact_seeds, deadline),
                        mentions,
                        impact_seeds,
                        active,
                        selected,
                        owner,
                    )
                    if not witnesses:
                        # A link can add a consumer without proving a common
                        # caller. Replay every non-isolated file as a seed.
                        isolated = self.groups.isolated_candidates(prior, candidates)
                        isolated.difference_update(*versions, *removals)
                        if not isolated:
                            raise Fallback(FullReason.NO_INDEPENDENT_FILES)
                        candidates = isolated
                        impact_seeds = active - isolated
                        witnesses = None
                    else:
                        companions = (
                            self.groups.consumer_groups(
                                prior, {target for _, target, _ in witnesses}, selected
                            )
                            & active
                        )
                affected = gitlab_history_impact.affected_paths(
                    reader,
                    new,
                    old,
                    changed,
                    active,
                    witnesses=witnesses,
                    companions=companions,
                    ignored=ignored,
                    versions=versions,
                    removals=removals,
                    isolated=isolated,
                    prose=mentions.prose,
                    parent_impact=recent if renewed else None,
                )
                if renewed:
                    # Dispatching a reader again does not change its inputs.
                    # Only actual changes and their neighbours seed this edge.
                    renewed -= local.linked_component(
                        mentions, changed | recent | observed, deadline
                    )
                if not observed <= affected or (witnesses and not candidates - affected):
                    raise Fallback(FullReason.NO_INDEPENDENT_FILES)
                if witnesses or isolated is not None:
                    # Follow path links from indirectly affected consumers too.
                    impact_seeds = impact_seeds | affected | added
                candidates = self.groups.candidates(prior, (candidates - affected) | renewed)
        else:
            clean = set(prior["clean"])
            candidates = {
                p for p in active - changed if hashlib.sha256(p.encode()).hexdigest() in clean
            }
            if self.diagram:
                mentions = local.repository_links(
                    reader, new, old, changed, selection_rule=selection_rule, selected=active
                )
                affected = gitlab_history_impact.affected_paths(
                    reader, new, old, changed, active, prose=mentions.prose
                )
                candidates -= affected
                impact_seeds = changed | affected
        if not candidates:
            raise Fallback(FullReason.NO_CLEAN_MATCH)

        def portable_impact() -> set[str]:
            # Diagram jobs have already checked both snapshots and the signed
            # chain. Without a diagram, require the same outside-file scan
            # before relying on lexical evidence for a source edit.
            nonlocal mentions
            if self.diagram:
                return affected
            mentions = local.repository_links(
                reader, new, old, changed, selection_rule=selection_rule, selected=active
            )
            # Only repository_links can prove that the configured inventory
            # has no second role in either snapshot. Reuse its decision.
            ignored_rule = (
                selection_rule[0] if selection_rule and selection_rule[0] not in mentions else None
            )
            return gitlab_history_impact.affected_paths(
                reader, new, old, changed, active, ignored=ignored_rule, prose=mentions.prose
            )

        try:
            independent = local._independent_paths(
                reader,
                parent,
                self.refs.head,
                active,
                changed,
                current_tree=new,
                previous_tree=old,
                candidates=candidates,
                portable_impact=portable_impact,
                renewed_impact=(renewed, recent) if renewed else None,
                mentions=mentions,
            )
            if self.groups is not None and independent:
                independent -= self.groups.search_veto(self, reader, old, new, changed)
            # Direct completions have already passed the path check for their edge.
            direct = independent & renewed
            independent -= direct
            # An unchanged driver outside the MR can connect two groups even
            # when the previous review never read it and no gateway is configured.
            if independent:
                if mentions is None:
                    mentions = local.repository_links(
                        reader, new, old, changed, selection_rule=selection_rule
                    )
                independent -= local.linked_component(mentions, impact_seeds, deadline)
                if (added or isolated is not None) and independent:
                    # A stable standalone file with no path links has no
                    # external association to prove. New files still need one.
                    detached: set[str] = set()
                    if not added:
                        detached = {p for p in independent if not mentions[p] - {p}}
                        for source, targets in mentions.items():
                            detached.difference_update(targets - {source})
                    if independent != detached:
                        independent = detached | local.addition_candidates(
                            reader,
                            self.refs.base,
                            new,
                            independent - detached,
                            {p: refs for p, refs in mentions.items() if p not in mentions.prose},
                            selected=active,
                        )
            independent.update(direct)
        except SyntaxError as exc:
            raise DependencyRefusal(
                DependencyReason.UNVERIFIED, "dependency input could not be parsed"
            ) from exc
        if monotonic() >= deadline:
            raise TimeoutError
        if self.groups is not None:
            independent = self.groups.candidates(prior, independent)
        if not independent:
            raise Fallback(FullReason.NO_INDEPENDENT_FILES)
        self.previous = prior
        return independent

    def narrow(self, raw: bytes, args: list[str]) -> tuple[list[str], set[str]] | None:
        """A missing or incompatible baseline must leave the original dispatch intact."""
        try:
            candidates = self.propose(raw)
            args, user_exclude = local._option(args, "--exclude")
            return [
                *args,
                "--exclude",
                exclusion_patterns(self.full, candidates, user_exclude),
            ], candidates
        except (Fallback, DependencyRefusal) as exc:
            self.fallback = exc.reason
        except RepositoryReadBudget:
            self.fallback = DependencyReason.FILE_TOO_LARGE
        except (
            local.PreviewLimit,
            RepositoryEvidenceBudgetError,
            RepositoryReadTimeout,
            TimeoutExpired,
            TimeoutError,
        ):
            self.fallback = DependencyReason.BUDGET
        except ExclusionError as exc:
            self.fallback = (
                DependencyReason.BUDGET
                if exc.code == "reuse_exclusion_limit"
                else FullReason.PREVIEW_INVALID
            )
        except UNAVAILABLE:
            self.fallback = FullReason.OTHER
        return None

    def confirm(self, raw: bytes, candidates: set[str]) -> bool:
        """Verify the exact native exclusion partition before sending model requests."""
        expected = {
            p: replace(row, selected=False, reason="user_exclude") if p in candidates else row
            for p, row in self.full.items()
        }
        if tuple(local._preview(raw).items()) != tuple(expected.items()):
            self.fallback = FullReason.PREVIEW_MISMATCH
            return False
        self.skipped = candidates
        return True

    def observe(
        self,
        home: Path,
        payload: dict[str, Any],
        actions: object,
        store: EvidenceStore,
        summary: dict[str, object],
        *,
        native_root: Path | None = None,
    ) -> None:
        """Qualify original completions while their private trace still exists."""
        if not self.full:
            return
        deps, _ = NativeDependencies.inspect(
            home, native_root or Path.cwd(), self.refs, diagram=self.diagram
        )
        coverage = payload["manifest"]["coverage"]
        if any(coverage.get(key) for key in ("waived", "failed", "reused")):
            return
        done = local._manifest_paths(coverage, "completed")
        fresh = {p for p, row in self.full.items() if row.selected} - self.skipped
        if (
            not deps
            or (
                self.groups is None
                and sorted(
                    (row["path"], row["exclude_reason"]) for row in coverage.get("excluded", [])
                )
                != sorted(self.exclusions().items())
            )
            or done.keys() != fresh
            or not deps.verifies_terminal_items(done, {})
        ):
            return
        checked = deps.scopes(
            Path.cwd(),
            payload,
            set(done),
            actions,
            path_admitted=lambda s: local._path_admitted(s, self.matcher),
            argument_admitted=lambda s: local._replay_text_admitted(s, self.matcher),
            store=store,
            file_summary=summary,
            diagram_owner=min(fresh, default=None) if self.diagram else None,
            retain_diagram_reads=self.groups is not None and self.diagram,
        )
        self.verified_paths = set(checked.scopes)
        self.observed = True
        if self.groups is not None:
            self.groups.observe(
                self, payload, done, checked.scopes, diagram_reads=checked.diagram_reads
            )
            return
        # Every signed edge requires changes to stay inside the selection.
        # A verified read of an existing outside blob therefore stays valid.
        # The file inventory cannot track reads of another selected file.
        inventory = {dependency_path(p) for p in self.full}
        self.clean = {
            name
            for name, scope in checked.scopes.items()
            if scope.members == (name,)
            and not scope.replays
            and all(
                key not in inventory or key == dependency_path(name) for key in scope.head_paths
            )
        }

    def qualify_filtered_files(self, payload: dict[str, object], indices: set[int]) -> None:
        """Exclude all original findings before projection removes their paths."""
        self.filtered_clean.clear()
        comments = payload.get("comments")
        if (
            self.skipped
            or not self.clean
            or not indices
            or not isinstance(comments, list)
            or len(comments) > MAX_FINDINGS
            or not indices <= set(range(len(comments)))
            or payload.get("warnings")
        ):
            return
        candidates = self.clean.copy()
        for item in comments:
            if not isinstance(item, dict) or not isinstance(path := item.get("path"), str):
                return
            if path not in self.verified_paths:
                return
            candidates.discard(path)
        # Clean singletons have no reads of other groups or tool replays.
        self.filtered_clean = candidates

    def diagram_targets(self, metadata: dict[str, Any]) -> set[str]:
        """Reject newly exposed targets before signing any narrowed result."""
        if not self.diagram:
            return set()
        cited = parse_diagram_payload(metadata["diagram"], review_range=self.refs).referenced_paths
        if not cited.isdisjoint(self.skipped):
            raise Fallback(FullReason.INVALID_PROOF)
        return cited

    def repeat_inputs(self) -> str:
        """Scope already binds normalized CI outcomes. Raw job times are post-only."""
        return _mac(
            "repeat-inputs",
            [
                self.diff_version,
                os.getenv("OCR_REVIEW_DIAGRAM_MODE", "on"),
                local._preview_digest(self.full),
            ],
        )

    def seal(self, result: dict[str, Any], *, exit_code: int = 0) -> None:
        """Bind the finalized DLP result and omissions to the current job before cleanup."""
        # A partial review still owes post proof of every prior exclusion.
        if exit_code != 0 and not (exit_code == 1 and self.skipped):
            return
        if self.repeat and self.skipped:
            prior = self.previous
            if (
                not prior
                or exit_code
                or result.get("comments")
                or result.get("warnings")
                or result["_ocr_toolkit"]["review_coverage"]["excluded"] != len(self.full)
                or self.skipped != {p for p, r in self.full.items() if r.selected}
            ):
                raise Fallback(FullReason.INVALID_PROOF)
            from ocr_toolkit.gitlab_history_groups import DOMAIN

            live = self.groups.live if self.groups else self.metadata_live.copy()
            if self.federation_key:
                live["federation"] = self.federation_key
            proof = dict(
                body=dict(job=_job(), scope=self.inventory_scope()),
                live=live,
                skipped=_paths(self.skipped),
                repeat=prior["published"]["discussion"],
                origin=prior["job"]["pipeline"],
                enriched=self.groups is not None,
                producer=_mac(DOMAIN if self.groups else "inventory", prior),
            )
            result[KEY] = self.handoff(result, proof)
            return
        if self.groups is not None:
            self.groups.seal(self, result, exit_code=exit_code)
            return
        metadata = result["_ocr_toolkit"]
        coverage = metadata["review_coverage"]
        clean = self.clean.copy()
        cited = self.diagram_targets(metadata)
        if (
            self.federation_key is not None
            and not self.skipped
            and (
                metadata["publication"]["state"] != "passed"
                or not completed_calls(metadata["mcp"].get("federation"))
            )
        ):
            print("GitLab history: no inventory, reason=unverified_completion", file=sys.stderr)
            return
        expected = Counter(self.exclusions().values())
        if (
            coverage["excluded"] != expected.total()
            or Counter(coverage.get("exclusion_reasons", {})) != expected
        ):
            if self.skipped:
                raise ValueError("invalid reuse coverage")
            print("GitLab history: no inventory, reason=excluded_files", file=sys.stderr)
            return
        if not self.skipped:
            if result.get("warnings"):
                print("GitLab history: no inventory, reason=warnings", file=sys.stderr)
                return
            elif not clean and not self.can_repeat(result):
                if self.full:
                    reason = "no_eligible_groups" if self.verified_paths else "unverified_trace"
                    print(f"GitLab history: no inventory, reason={reason}", file=sys.stderr)
                return
            publication = metadata["publication"]["state"]
            if publication == "publication-filtered":
                clean.intersection_update(self.filtered_clean)
            elif publication != "passed":
                print("GitLab history: no inventory, reason=publication", file=sys.stderr)
                return
            clean.difference_update(item["path"] for item in result["comments"])
            clean.difference_update(cited)
            if not clean and not self.can_repeat(result):
                if publication == "publication-filtered":
                    reason = "filtering"
                else:
                    reason = "diagram" if cited else "findings"
                print(f"GitLab history: no inventory, reason={reason}", file=sys.stderr)
                return
        body = dict(
            job=_job(),
            scope=self.inventory_scope(),
            paths=_paths(set(self.full)),
            clean=_paths(clean),
        )
        if unchanged := {p for p, row in self.full.items() if row.reason == "unchanged"}:
            body["unchanged"] = _paths(unchanged)
        proof = dict(
            body=body,
            skipped=_paths(self.skipped),
            producer=_mac("inventory", self.previous) if self.skipped else None,
        )
        if (
            self.skipped
            and self.previous
            and self.observed
            and not exit_code
            and not result.get("warnings")
            and metadata["publication"]["state"] == "passed"
            and (self.federation_key is None or completed_calls(metadata["mcp"].get("federation")))
        ):
            # A header-only input can earn its first completion, never a skip.
            eligible = set(self.previous["clean"]).union(self.previous.get("unchanged", ()))
            clean.update(self.skipped)
            clean.difference_update(cited)
            clean.difference_update(item["path"] for item in result["comments"])
            body.update(
                parent=proof["producer"],
                carried=_paths(self.skipped),
                clean=sorted(set(_paths(clean)) & eligible),
            )
        live = self.metadata_live.copy()
        if self.federation_key is not None:
            live["federation"] = self.federation_key
        if live:
            proof["live"] = live
        result[KEY] = self.handoff(result, proof)

    def handoff(self, result: dict[str, Any], proof: dict[str, Any]) -> dict[str, Any]:
        """Bind the pre-filter check to this job without exporting warning text."""
        if self.skipped and self.relocation_checked:
            proof["relocation_checked"] = True
        if self.can_repeat(result):
            proof["repeat_inputs"] = self.repeat_inputs()
        return dict(proof=proof, mac=_mac("handoff", [result, proof]))

    def can_repeat(self, result: dict[str, Any]) -> bool:
        if (
            not self.diff_version
            or not self.observed
            or self.analysis
            or (self.repeat and self.skipped)
            or self.verified_paths != {p for p, r in self.full.items() if r.selected} - self.skipped
            or result.get("warnings")
        ):
            return False
        metadata = result["_ocr_toolkit"]
        if self.federation_key:
            gateway = metadata["mcp"].get("federation")
            if not completed_calls(gateway) or any(gateway["ocr_attempts"].values()):
                return False
        return bool(
            metadata["publication"]["state"] == "passed"
            and (not self.diagram or metadata["diagram"]["state"] == "generated")
        )


def verify(result: dict[str, Any]) -> dict[str, Any]:
    """Authenticate current work independently of continued access to its parent."""
    envelope = result.pop(KEY)
    proof = envelope["proof"]
    if (
        not hmac.compare_digest(envelope["mac"], _mac("handoff", [result, proof]))
        or proof["body"]["job"] != _job()
    ):
        raise ValueError("invalid history handoff")
    if proof["skipped"]:
        # Older handoffs can hide the only evidence of a wrong file in a
        # filtered warning. The parent inventory cannot vouch for a new finding.
        metadata = result.get("_ocr_toolkit", {})
        publication = metadata.get("publication", {}) if isinstance(metadata, dict) else None
        omitted = publication.get("omitted", {}) if isinstance(publication, dict) else None
        if not isinstance(omitted, dict):
            raise ValueError("invalid publication metadata")
        if has_refiled_comment(result.get("warnings")) or (
            result.get("comments")
            and omitted.get("warnings")
            and proof.get("relocation_checked") is not True
        ):
            raise ValueError("unverified finding target")
    return proof


def producer_available(
    proof: dict[str, Any], *, deadline: float | None = None, export: dict[str, Any] | None = None
) -> bool:
    """Loss of history removes reuse credit without invalidating fresh findings."""
    try:
        if "repeat" in proof:
            from ocr_toolkit.gitlab_history_groups import DOMAIN, _chain

            scope = proof["body"]["scope"]
            prior = (
                _chain(scope, deadline=deadline)
                if proof["enriched"]
                else _previous(scope, deadline=deadline)
            )
            return bool(
                prior["job"]["head"] == proof["body"]["job"]["head"]
                and proof["producer"] == _mac(DOMAIN if proof["enriched"] else "inventory", prior)
            )
        if proof["body"].get("version") == 2:
            from ocr_toolkit.gitlab_history_groups import verify_producer

            return verify_producer(proof, deadline=deadline, export=export)
        parent = _previous(proof["body"]["scope"], export=export)
        return proof["producer"] == _mac("inventory", parent)
    except UNAVAILABLE:
        return False


def write_repeat(proof: dict[str, Any]) -> None:
    """Preserve the live review origin without issuing new completion credit."""
    pointer = dict(job=proof["body"]["job"], origin=proof["origin"], producer=proof["producer"])
    write_inventory(canonical_json(dict(repeat=pointer, mac=_mac("repeat-pointer", pointer))))


def write_inventory(data: bytes) -> None:
    """Expose a complete artifact once, without replacing an existing checkout entry."""
    with NamedTemporaryFile(dir=ARTIFACT.parent, prefix=".ocr-history-") as staged:
        staged.write(data)
        staged.flush()
        os.fsync(staged.fileno())
        os.link(staged.name, ARTIFACT)


def write_signed_inventory(
    domain: str, body: dict[str, Any], relays: dict[str, Any] | None
) -> None:
    """Optional flat copies have the same authentication as separately downloaded links."""
    envelope = dict(body=body, mac=_mac(domain, body))
    if relays and body.get("parent"):
        packed = canonical_json({**envelope, "relays": relays})
        if len(packed) <= MAX_PAGE_BYTES:
            write_inventory(packed)
            return
    raw = canonical_json(envelope)
    if len(raw) > MAX_PAGE_BYTES:
        raise Fallback(FullReason.HISTORY_LIMIT)
    write_inventory(raw)


def publish(
    body: dict[str, Any], *, open_paths: set[str] | None, relays: dict[str, Any] | None = None
) -> None:
    """Only subtract open findings from verified candidates before signing."""
    if open_paths is None:
        print("GitLab history: no inventory, reason=unmapped_findings", file=sys.stderr)
        return
    blocked = set(_paths(open_paths))
    clean = [digest for digest in body["clean"] if digest not in blocked]
    if not clean and "published" not in body:
        print("GitLab history: no inventory, reason=open_findings", file=sys.stderr)
        return
    body = {**body, "clean": clean}
    if "unchanged" in body:
        body["unchanged"] = sorted(set(body["unchanged"]) - blocked)
    if "carried" in body:
        body["carried"] = sorted(set(body["carried"]) & set(clean))
    write_signed_inventory("inventory", body, relays)
