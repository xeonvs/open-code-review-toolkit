"""Experimental, one-hop evidence for independent clean files in trusted MR jobs."""

from __future__ import annotations

import hashlib
import hmac
import os
import sys
from dataclasses import dataclass, field, replace
from pathlib import Path
from subprocess import TimeoutExpired
from time import monotonic
from typing import TYPE_CHECKING, Any

from ocr_toolkit import __version__
from ocr_toolkit import local_incremental as local
from ocr_toolkit.config_writer import ocr_config_path, read_ocr_config
from ocr_toolkit.context.dlp import ForbiddenMatcher, ForbiddenValue
from ocr_toolkit.evidence.artifacts import EvidenceArtifacts
from ocr_toolkit.evidence.repository import GitRepositoryReader
from ocr_toolkit.evidence.store import EvidenceStore
from ocr_toolkit.local_incremental_dependencies import NativeDependencies
from ocr_toolkit.local_incremental_state import canonical_json
from ocr_toolkit.local_reuse import exclusion_patterns
from ocr_toolkit.providers.gitlab import _api_root, _numeric_identifier
from ocr_toolkit.providers.gitlab_ci import previous_inventory
from ocr_toolkit.review_limits import MAX_FINDINGS
from ocr_toolkit.review_range import ReviewRange

if TYPE_CHECKING:
    from ocr_toolkit.review_runner import ReviewIdentity

KEY = "_ocr_gitlab_history"
ARTIFACT = Path(".ocr-ci-history.json")
UNAVAILABLE = (
    ValueError,
    TypeError,
    KeyError,
    OSError,
    SyntaxError,
    TimeoutExpired,
    RecursionError,
)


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
        raise ValueError("unsupported pipeline")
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
    return sorted(hashlib.sha256(name.encode()).hexdigest() for name in names)


def _previous(scope: str) -> dict[str, Any]:
    """Accept only the signed inventory belonging to the live producer."""
    job = _job()
    parent, pipeline, jid, raw = previous_inventory(str(job["head"]), os.environ)
    expected = {**job, "head": parent, "pipeline": pipeline, "job": jid}
    if not isinstance(raw, dict) or not isinstance(raw.get("mac"), str):
        raise ValueError("invalid inventory")
    body = raw["body"]
    if (
        not hmac.compare_digest(raw["mac"], _mac("inventory", body))
        or body["job"] != expected
        or body["scope"] != scope
    ):
        raise ValueError("history binding changed")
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
    filtered_clean: set[str] = field(default_factory=set)

    @classmethod
    def prepare(
        cls,
        identity: ReviewIdentity,
        refs: ReviewRange,
        args: list[str],
        artifacts: EvidenceArtifacts,
        asset: object,
        bootstrap: str,
        store: EvidenceStore,
        summary: dict[str, object],
        secrets: tuple[str, ...],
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
            or identity.context_mode != "off"
            or os.path.lexists(ARTIFACT)
        ):
            raise ValueError("unsupported history profile")
        options, _ = local._option(args, "--to")
        options, _ = local._option(options, "--background-file")
        options, rule = local._option(options, "--rule")
        layers = [Path(".opencodereview/rule.json"), ocr_config_path().with_name("rule.json")]
        if rule is not None:
            if rule != str(artifacts.policy_rules):
                raise ValueError("external rules")
            layers.append(artifacts.policy_rules)
        marker = f"- head: `{refs.head}`\n"
        if marker not in bootstrap or summary.get("head") != refs.head:
            raise ValueError("unbound evidence")
        runtime = read_ocr_config()
        # The only MCP server in this profile is the verified built-in evidence server.
        runtime.pop("mcp_servers", None)
        inputs = dict(
            toolkit=__version__,
            native=asset,
            options=options,
            runtime=runtime,
            rules=[local._rule_layer(path) for path in layers],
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
        return cls(refs, _mac("settings", inputs), matcher)

    def propose(self, raw: bytes) -> set[str]:
        """Require a stable path set and remove direct and transitive dependants."""
        preview = local._preview(raw)
        if not preview or any(
            not row.selected
            or row.status not in {"added", "modified"}
            or not local._path_admitted(path, self.matcher)
            for path, row in preview.items()
        ):
            return set()
        self.full = preview
        prior = _previous(self.scope)
        selected = set(preview)
        parent = prior["job"]["head"]
        reader = GitRepositoryReader(
            Path.cwd(),
            local_only=True,
            max_file_bytes=local._MAX_DEPENDENCY_BYTES,
            command_timeout=5,
            deadline=monotonic() + 24,
        )
        if prior["paths"] != _paths(selected) or not reader.is_ancestor(parent, self.refs.head):
            return set()
        old = {entry.path: entry for entry in reader.list_objects(parent)}
        new = {entry.path: entry for entry in reader.list_objects(self.refs.head)}
        changed = local._changed_paths(old, new)
        if (
            not changed
            or not changed <= selected
            or any(
                not local._regular(old[p])
                or not local._regular(new[p])
                or old[p].mode != new[p].mode
                for p in selected
            )
        ):
            return set()
        independent = local._independent_paths(
            reader, parent, self.refs.head, selected, changed, current_tree=new
        )
        self.previous = prior
        clean = set(prior["clean"])
        return {p for p in independent - changed if hashlib.sha256(p.encode()).hexdigest() in clean}

    def narrow(self, raw: bytes, args: list[str]) -> tuple[list[str], set[str]] | None:
        """A missing or incompatible baseline must leave the original dispatch intact."""
        try:
            candidates = self.propose(raw)
            if candidates:
                return [
                    *args,
                    "--exclude",
                    exclusion_patterns(self.full, candidates, None),
                ], candidates
        except UNAVAILABLE:
            print(
                "GitLab history unavailable or incompatible. Running full review.", file=sys.stderr
            )
        return None

    def confirm(self, raw: bytes, candidates: set[str]) -> bool:
        """Verify the exact native exclusion partition before sending model requests."""
        expected = {
            p: replace(row, selected=False, reason="user_exclude") if p in candidates else row
            for p, row in self.full.items()
        }
        if local._preview(raw) != expected:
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
    ) -> None:
        """Qualify singletons while the private trace still exists. Never chain omissions."""
        if self.skipped or not self.full:
            return
        deps, _ = NativeDependencies.inspect(home, Path.cwd(), self.refs)
        coverage = payload["manifest"]["coverage"]
        if any(coverage.get(key) for key in ("waived", "failed", "excluded", "reused")):
            return
        done = local._manifest_paths(coverage, "completed")
        if (
            not deps
            or done.keys() != self.full.keys()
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
        )
        self.verified_paths = set(checked.scopes)
        self.clean = {
            name
            for name, scope in checked.scopes.items()
            if scope.members == (name,) and not scope.head_paths and not scope.replays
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
        # Only singletons without head reads or replays entered clean, so
        # no candidate can depend on a group with a withheld finding.
        self.filtered_clean = candidates

    def seal(self, result: dict[str, Any], *, exit_code: int = 0) -> None:
        """Bind the finalized DLP result and omissions to the current job before cleanup."""
        # A partial review still owes post proof of every prior exclusion.
        if exit_code != 0 and not (exit_code == 1 and self.skipped):
            return
        if not self.skipped and not self.clean:
            return
        metadata = result["_ocr_toolkit"]
        coverage = metadata["review_coverage"]
        clean = self.clean.copy()
        if self.skipped:
            if coverage["excluded"] != len(self.skipped) or coverage["exclusion_reasons"][
                "user_exclude"
            ] != len(self.skipped):
                raise ValueError("invalid reuse coverage")
        elif coverage["excluded"] or result.get("warnings"):
            return
        else:
            publication = metadata["publication"]["state"]
            if publication == "publication-filtered":
                clean.intersection_update(self.filtered_clean)
            elif publication != "passed":
                return
            clean.difference_update(item["path"] for item in result["comments"])
            if not clean:
                return
        body = dict(job=_job(), scope=self.scope, paths=_paths(set(self.full)), clean=_paths(clean))
        proof = dict(
            body=body,
            skipped=_paths(self.skipped),
            producer=_mac("inventory", self.previous) if self.skipped else None,
        )
        result[KEY] = dict(proof=proof, mac=_mac("handoff", [result, proof]))


def verify(result: dict[str, Any]) -> dict[str, Any]:
    """Authenticate current work independently of continued access to its parent."""
    envelope = result.pop(KEY)
    proof = envelope["proof"]
    if (
        not hmac.compare_digest(envelope["mac"], _mac("handoff", [result, proof]))
        or proof["body"]["job"] != _job()
    ):
        raise ValueError("invalid history handoff")
    return proof


def producer_available(proof: dict[str, Any]) -> bool:
    """Loss of history removes reuse credit without invalidating fresh findings."""
    try:
        return proof["producer"] == _mac("inventory", _previous(proof["body"]["scope"]))
    except UNAVAILABLE:
        return False


def publish(body: dict[str, Any], *, open_paths: set[str] | None) -> None:
    """Only subtract open findings from verified candidates before signing."""
    if open_paths is None:
        return
    blocked = set(_paths(open_paths))
    clean = [digest for digest in body["clean"] if digest not in blocked]
    if not clean:
        return
    body = {**body, "clean": clean}
    data = canonical_json(dict(body=body, mac=_mac("inventory", body)))
    with ARTIFACT.open("xb") as stream:
        stream.write(data)
