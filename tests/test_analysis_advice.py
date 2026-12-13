"""Conservative local impact decisions grounded in immutable source evidence."""

from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from ocr_toolkit import analysis_advice
from ocr_toolkit.evidence.gitlinks import plan_review_input
from ocr_toolkit.evidence.repository import GitRepositoryReader
from tests.test_ocr_compat import load_script


def _change(tmp_path, source, before, after, context):
    compat = load_script()
    env = compat.execution._isolated_probe_environment(tmp_path / "home")
    root, base, head = compat.execution._synthetic_repo(
        tmp_path,
        env,
        source_path=source,
        baseline=before + "\n",
        changed=after + "\n",
        context_files=context,
    )
    reader = GitRepositoryReader(root, local_only=True)
    plan = plan_review_input(reader, base, head)
    # Live sources must not determine either side of the recommendation.
    (root / source).write_text("approve = True\n")
    for caller in context:
        (root / caller).unlink()
    return reader, plan


@pytest.mark.parametrize(
    "source,before,after,context,reason",
    [
        ("api.py", "def read(key): return key", "def read(key, tenant): return key", {}, "api"),
        ("api.py", "def read(n=1): return n", "def read(n=2): return n", {}, "default"),
        ("cli.py", "raise SystemExit(0)", "raise SystemExit(1)", {}, "exit"),
        ("policy.py", "approve = False", "approve = True", {}, "approval"),
        ("post.py", "publish = False", "publish = True", {}, "publication"),
        ("config.py", "DEFAULT_LIMIT = 1", "DEFAULT_LIMIT = 2", {}, "default"),
        (
            "api.py",
            "field = 'id'",
            "field = 'uid'",
            {"client.py": "from api import field\nread_field('id')\n"},
            "wire",
        ),
        ("cache.py", "ttl = 60", "ttl = 5", {"worker.py": "from cache import ttl\n"}, "consumer"),
        (
            ".gitlab-ci.yml",
            "release:\n  script: build\n  when: manual",
            "release:\n  script: build\n  when: always",
            {},
            "ci",
        ),
        (
            ".github/workflows/publish.yml",
            "permissions:\n  contents: read",
            "permissions:\n  contents: write",
            {},
            "ci",
        ),
    ],
)
def test_supported_evidence_names_an_affected_boundary(
    tmp_path, source, before, after, context, reason
):
    reader, plan = _change(tmp_path, source, before, after, context)
    assessment = analysis_advice.assess(reader, plan)
    assert assessment.decision == "recommend"
    assert reason in assessment.reasons
    assert len(assessment.reasons) == len(set(assessment.reasons))


@pytest.mark.parametrize(
    "source,before,after,context",
    [
        ("api.py", "field='id'", "field='uid'", {"other.py": "read_field('id')"}),
        ("policy.py", "approve=False", "approve=True\napprove: bool=False", {}),
        ("policy.py", "approve=False", "approve=True\nimport unrelated as approve", {}),
        ("policy.py", "approve=False", "approve=True\nother=approve=False", {}),
        (".gitlab-ci.yml", "variables:\n  when: manual", "variables:\n  when: always", {}),
        ("approval.md", "approve = False", "approve = True", {}),
        ("cli.py", "# raise SystemExit(0)", "# raise SystemExit(1)", {}),
        ("api.py", "def read(", "def write(", {}),
        ("cache.py", "ttl = 60", "ttl = 5", {"worker.py": "# from cache import ttl\n"}),
        ("cache.py", "ttl = 60", "ttl = 5", {"worker.py": "from different import ttl\n"}),
        ("cache.py", "ttl = 60", "ttl = 5", {"worker.py": "from cache import *\n"}),
        ("cache.py", "ttl = 60", "ttl = 5", {"worker.py": "import importlib\n"}),
        ("policy.py", "approve = False", "approve = True\napprove = False", {}),
        ("policy.py", "approve = False", "approve = True\x00", {}),
        pytest.param(
            "policy.py", "approve = False", "approve = True\n#" + "x" * 64001, {}, id="oversized"
        ),
        pytest.param(
            "policy.py", "approve = False", "approve = True\n" + "\n" * 2048, {}, id="lines"
        ),
        pytest.param(
            "policy.py", "approve = False", "approve = True\n" + "0;" * 2049, {}, id="syntax-nodes"
        ),
        ("api.py", "def read(): pass\nx = 2", "def read(): pass\nx = 3", {}),
        ("policy.py", "approve = False", "approve = False\npass", {}),
        ("cache.py", "ttl = 1", "ttl = 2", {"worker.py": "if:"}),
        ("cache.py", "ttl = 1", "ttl = 2", {"worker.js": "read();"}),
        (".gitlab-ci.yml", "job:\n  when: manual", "job:\n    when: always", {}),
        (".gitlab-ci.yml", "job:\n  when: manual", "# note\njob:\n  when: manual", {}),
        (
            ".gitlab-ci.yml",
            "job:\n  script: |\n    when: manual",
            "job:\n  script: |\n    when: always",
            {},
        ),
        (".gitlab-ci.yml", "job:\n  when: manual", "job:\n  when: always\n  when: manual", {}),
    ],
)
def test_incomplete_or_contradictory_evidence_preserves_ordinary_review(
    tmp_path, source, before, after, context
):
    reader, plan = _change(tmp_path, source, before, after, context)
    assessment = analysis_advice.assess(reader, plan)
    assert assessment.decision == "uncertain" and not assessment.reasons


def test_private_local_computation_with_complete_callers(tmp_path):
    reader, plan = _change(
        tmp_path,
        "counter.py",
        "def _limit(): return 3\nvalue = _limit()",
        "def _limit(): return 4\nvalue = _limit()",
        {},
    )
    assert analysis_advice.assess(reader, plan).decision == "ordinary"


def test_inaccessible_git_evidence_does_not_authorize_spending(tmp_path):
    reader, plan = _change(tmp_path, "policy.py", "approve = False", "approve = True", {})
    Path(reader.root, ".git").rename(reader.root / "offline")
    assert analysis_advice.assess(reader, plan).decision == "uncertain"


def test_unsupported_changes_and_expired_assessment_cannot_trigger_analysis(tmp_path, monkeypatch):
    reader, plan = _change(tmp_path, "policy.py", "approve = False", "approve = True", {})
    (delta,) = plan.ordinary
    for changes in (
        (),
        (delta,) * 25,
        (replace(delta, before=None),),
        (replace(delta, after=replace(delta.after, mode="120000")),),
    ):
        assert (
            analysis_advice.assess(reader, replace(plan, ordinary=changes)).decision == "uncertain"
        )
    now = analysis_advice.time.monotonic()
    ticks = iter([now, now + 6])
    monkeypatch.setattr(analysis_advice, "time", SimpleNamespace(monotonic=lambda: next(ticks)))
    assert analysis_advice.assess(reader, plan).decision == "uncertain"


@pytest.mark.parametrize("mode", ["advice", "auto"])
@pytest.mark.parametrize("reuse", [False, True])
@pytest.mark.parametrize("decision", ["recommend", "uncertain", "ordinary"])
@pytest.mark.parametrize("budget", [0, 100])
def test_decision_is_the_single_source_for_dispatch_and_both_reports(mode, reuse, decision, budget):
    evidence = analysis_advice.Advice(decision, ("api",) if decision == "recommend" else ())
    result = analysis_advice.Decision(evidence, mode, budget, reuse)
    proceed = mode == "auto" and not reuse and budget > 0 and decision == "recommend"
    assert result.run_analysis is proceed
    receipt = result.payload()
    assert receipt["analysis_requested"] is proceed
    assert receipt["estimated_cost"] is None
    assert receipt["explanation"] == result.describe()
    assert "cost is unknown" in result.describe()
    assert ("Keeping eligible reuse" in result.describe()) is reuse
    assert ("Starting Analysis" in result.describe()) is proceed
    if proceed:
        assert "100 tokens" in result.describe() and "exceed" in result.describe()
