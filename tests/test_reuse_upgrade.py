"""Compare full and partial reviews across upgrades and long signed histories."""

import json
import os
import sys
from contextlib import nullcontext
from urllib.parse import urlsplit

import pytest

from ocr_toolkit import (
    cli,
    gitlab_history,
    gitlab_history_groups,
    native_capabilities,
    preflight,
    provider_config,
)
from ocr_toolkit.review_range import ReviewRange
from tests.federation.test_history_gitlab import _TOKEN
from tests.federation.test_https import registry, tls_peer
from tests.gitlab_history_jobs import fixture_diffs, start_runner
from tests.gitlab_history_peer import history_peer
from tests.test_gitlab_history_profiles import (
    _CALENDAR,
    _CALLER,
    _CONSUMER,
    _EARLY,
    _FINDING,
    _INDEPENDENT,
    _INVOICE,
    _MEMBERS,
    _NOTE,
    _PRICE,
    _PRODUCER,
    _STOCK,
    _ZERO,
    _ProfilePeer,
    _rotating_series,
    upgrade_sequence,
)
from tests.test_gitlab_history_traces import _prepare_native, _prompt_blocks, _run_review
from tests.test_local_reuse_session import _edit
from tests.test_posting_timing import _git

_LATE_FILE = "src/standalone.py"


def test_fixture_diffs_match_individual_git_patches(tmp_path):
    _git(tmp_path, "init", "-q", "--template=")
    edited = tmp_path / "source file"
    edited.write_text("before\n" + "middle\n" * 20 + "tail\n")
    _git(tmp_path, "add", ".")
    base = _git(tmp_path, "write-tree")
    edited.write_text("after\n" + "middle\n" * 20 + "end  \n")
    (tmp_path / "added").write_text("diff --git a/example b/example\n@@ content")
    (tmp_path / "empty").touch()
    _git(tmp_path, "add", ".")
    head = _git(tmp_path, "write-tree")
    paths = {edited.name, "added", "empty"}
    rows = fixture_diffs(tmp_path, base, head, paths, added={"added", "empty"})
    assert [row["new_path"] for row in rows] == sorted(paths)
    for row in rows:
        path = row["new_path"]
        patch = _git(tmp_path, "diff", base, head, "--", path)
        assert row["diff"] == ("" if path == "empty" else patch[patch.index("@@") :] + "\n")
        assert row.get("new_file", False) == (path != edited.name)


@pytest.mark.parametrize("client", ["gitlab", "local"])
@pytest.mark.parametrize(
    "diagram,external", [(False, True), (True, True), (False, False), (True, False)]
)
def test_plain_upgrade_between_pushes(
    tmp_path,
    monkeypatch,
    capsys,
    qualified_native_ocr,
    native_candidate_inventory,
    fresh_auto_approve,
    set_post_mode,
    client,
    diagram,
    external,
):
    binaries, versions = upgrade_sequence(monkeypatch, native_candidate_inventory)
    _compare_pushes(
        tmp_path,
        monkeypatch,
        capsys,
        qualified_native_ocr,
        set_post_mode,
        client,
        diagram,
        external,
        binaries,
        versions,
    )


@pytest.mark.reuse_extended
@pytest.mark.parametrize("client", ["local", "gitlab", "metadata", "enriched"])
@pytest.mark.parametrize("independent", [False, True], ids=["affected", "independent"])
def test_diagram_assignment(
    tmp_path,
    monkeypatch,
    capsys,
    qualified_native_ocr,
    native_candidate_inventory,
    fresh_auto_approve,
    set_post_mode,
    client,
    independent,
):
    """Compare diagram owners and follow a restored assignment after an upgrade."""
    if not independent and os.environ.get("OCR_UPGRADE_BINARIES"):
        binaries, versions = upgrade_sequence(monkeypatch, native_candidate_inventory)
        binaries.extend([binaries[-1]] * 4)
        versions.extend([versions[-1]] * 4)
    else:
        binary, version = qualified_native_ocr("OCR_FEDERATION_QUALIFY_BINARY")
        binaries, versions = [binary] * 4, [version] * 4
    _compare_pushes(
        tmp_path,
        monkeypatch,
        capsys,
        qualified_native_ocr,
        set_post_mode,
        client,
        True,
        True,
        binaries,
        versions,
        diagram_assignment=independent,
    )


@pytest.mark.reuse_extended
def test_metadata_history(
    tmp_path, monkeypatch, capsys, qualified_native_ocr, fresh_auto_approve, set_post_mode
):
    """Compare four metadata pushes on clean runners with diagrams and HTTPS tools."""
    binary, version = qualified_native_ocr("OCR_FEDERATION_QUALIFY_BINARY")
    _compare_pushes(
        tmp_path,
        monkeypatch,
        capsys,
        qualified_native_ocr,
        set_post_mode,
        "metadata",
        True,
        True,
        [binary] * 4,
        [version] * 4,
    )


@pytest.mark.parametrize("client", ["gitlab", "enriched"])
def test_long_history(
    tmp_path, monkeypatch, capsys, qualified_native_ocr, fresh_auto_approve, set_post_mode, client
):
    """Move both defects beyond the original four-edge limit."""
    binary, version = qualified_native_ocr("OCR_FEDERATION_QUALIFY_BINARY")
    _compare_pushes(
        tmp_path,
        monkeypatch,
        capsys,
        qualified_native_ocr,
        set_post_mode,
        client,
        True,
        True,
        [binary] * 10,
        [version] * 10,
    )


@pytest.mark.reuse_extended
@pytest.mark.parametrize("client", ["local", "metadata", "enriched", "gitlab"])
@pytest.mark.parametrize("tools", [True, False])
def test_addition_history(
    tmp_path,
    monkeypatch,
    capsys,
    qualified_native_ocr,
    fresh_auto_approve,
    set_post_mode,
    client,
    tools,
):
    """Compare a mixed addition and a later pure addition after partial reviews."""
    binary, version = qualified_native_ocr("OCR_FEDERATION_QUALIFY_BINARY")
    _compare_pushes(
        tmp_path,
        monkeypatch,
        capsys,
        qualified_native_ocr,
        set_post_mode,
        client,
        tools,
        tools,
        [binary] * 9,
        [version] * 9,
        addition=True,
    )


def _compare_pushes(
    tmp_path,
    monkeypatch,
    capsys,
    qualified_native_ocr,
    set_post_mode,
    client,
    diagram,
    external,
    binaries,
    versions,
    *,
    addition=False,
    diagram_assignment=None,
):
    compat, env = _prepare_native(tmp_path, monkeypatch, qualified_native_ocr)
    # Keep executable verification, but withhold optional native recovery.
    for version in set(versions):
        monkeypatch.delitem(
            native_capabilities._QUALIFIED_LOCAL_ASSETS.get(version, {}),
            "local_review_incremental",
            raising=False,
        )
        monkeypatch.setitem(
            native_capabilities._QUALIFIED_HANDOFFS,
            version,
            native_capabilities._QUALIFIED_HANDOFFS[version] - {"local_review_incremental"},
        )
    weeks = "src/week_supply.cpp"
    empty_file = "src/zero.py" if diagram_assignment is False else None
    root, base, heads = _rotating_series(
        tmp_path,
        compat.execution,
        env,
        {
            "notes.md": "The previous example used calendar.py with second_column before switching to warehouse.py.\n"
        }
        if addition
        else {},
        multiple=True,
        ambiguous=True,
        gap=True,
        mixed=True,
        weeks=weeks,
        rewrite=True,
        extra_pushes=0 if addition or empty_file else len(binaries) - 4,
        independent_owner=bool(diagram_assignment),
        duplicate=addition,
        addition=addition,
        empty_file=empty_file,
    )
    if addition:
        heads.append(_edit(root, env, {_LATE_FILE: "independent_signal = 7049\n"}))
    if empty_file:
        # Keep both findings open while editing helpers in both suppliers.
        for i, value in enumerate(range(202, 202 + len(binaries) - 4), start=4):
            edits = {
                p: (root / p).read_text().replace(f"return {value}\n", f"return {value + 1}\n")
                for p in (_PRODUCER, _PRICE)
            }
            if i == 6:
                edits[empty_file] = "def batch_size():\n    return 23\n"
            heads.append(_edit(root, env, edits))
    assert len(heads) == len(binaries)
    if diagram_assignment:
        # Two large stable files and a large supplier edited on every push.
        for path in (_EARLY, _INDEPENDENT, _PRICE):
            blobs = {_git(root, "rev-parse", f"{head}:{path}") for head in heads}
            assert len(blobs) == (len(heads) if path == _PRICE else 1)
            assert all(int(_git(root, "cat-file", "-s", blob)) > 64_000 for blob in blobs)
    if addition:
        # Run only this fixed synthetic producer and reader, independently of the scripted finding.
        prior = tmp_path / "reader.py"
        for rev, value in zip([base, *heads[3:]], ["5", "3", "3", "5", "3", "3", "3"], strict=True):
            prior.write_text(_git(root, "show", f"{rev}:{_CALENDAR}"))
            observed = compat.execution._run(
                ["/bin/sh", _CALLER, sys.executable, str(prior)], cwd=root, env=env
            )
            assert observed.strip() == value
    independent_paths = _STOCK | ({_EARLY} if diagram_assignment else set())
    baseline = {}
    header_excluded = set()
    discussions = {}
    totals = []
    set_post_mode("direct")
    monkeypatch.setenv("OCR_REVIEW_LANGUAGE", "English")
    monkeypatch.setenv("OCR_AUTO_APPROVE", "false")
    monkeypatch.setenv("OCR_EXIT_CODE", "0")
    peer = _ProfilePeer(
        investigate=True,
        probing=addition,
        external=external,
        weeks=weeks,
        mode=client if client in {"metadata", "enriched"} else "off",
    )
    with (
        tls_peer(tmp_path / "docs", "modern_only") if external else nullcontext((None, [])) as (
            url,
            calls,
        ),
        compat.peer._stub_gateway(
            grouping_pair=(_INVOICE, _INDEPENDENT), tool_script=peer.reply
        ) as model,
    ):
        if external:
            config = json.loads(registry(url))
            config["servers"]["docctx"] = config["servers"].pop("synthetic")
            monkeypatch.setenv("OCR_MCP_SERVERS_JSON", json.dumps(config))
            monkeypatch.setenv("SYNTHETIC_TOKEN", _TOKEN)
        requests = []
        if addition or diagram_assignment is not None:
            handler = compat.peer._StubHandler
            original = handler.do_POST

            def measure(server):
                requests.append(1)
                return original(server)

            monkeypatch.setattr(handler, "do_POST", measure)
        for reuse in (False, True):
            origins = {}
            runs = []
            directory = tmp_path / ("partial" if reuse else "full")
            directory.mkdir()
            with history_peer(directory, monkeypatch, base, heads[0]) as forge:
                forge.paginate_history = len(heads) > 4
                for i, head in enumerate(heads):
                    # Older previews select the empty file. There is no gap to follow.
                    if empty_file and i == 4 and 2 not in header_excluded:
                        break
                    if empty_file and reuse:
                        independent_paths = (
                            _STOCK if i in header_excluded or i in {3, 6} else _STOCK | {empty_file}
                        )
                    requests.clear()
                    paths = set(_git(root, "diff", "--name-only", base, head).splitlines())
                    link = tmp_path / "bin" / "ocr"
                    link.unlink()
                    link.symlink_to(binaries[i])
                    assert preflight.validate_ocr_binary(announce=False) == versions[i]
                    output = directory / f"output-{i}"
                    output.mkdir(mode=0o700)
                    peer.groups.clear()
                    peer.first.clear()
                    refs = ReviewRange(base, head)
                    peer.diagram = refs if diagram else None
                    if diagram_assignment is not None:
                        peer.diagram_inventory = paths
                        peer.price_diagram = not diagram_assignment or i > 0
                        peer.submitted_by = None
                    before = len(calls)
                    event_start = len(forge.events)
                    capsys.readouterr()
                    with monkeypatch.context() as invocation:
                        if client == "local":
                            _git(root, "checkout", "--detach", head)
                            invocation.chdir(root)
                            result = _local(invocation, model, refs, output, reuse, diagram, capsys)
                        else:
                            diffs = fixture_diffs(
                                root, base, head, paths, added={_CALLER, _LATE_FILE, empty_file}
                            )
                            forge.advance(head, _git(root, "rev-parse", f"{head}^"), 10 + i, diffs)
                            start_runner(invocation, compat, root, directory / f"runner-{i}", head)
                            mode = "on" if diagram else "off"
                            if diagram_assignment is not None and i >= 2:
                                mode = "spoiler"
                            result, *_ = _run_review(
                                output,
                                invocation,
                                compat,
                                refs,
                                peer,
                                job=10 + i,
                                forge=forge,
                                gateway=model,
                                reuse=reuse,
                                diagram_mode=mode,
                            )
                            assert cli.main(["post", "--result", str(output / "result.json")]) == 0
                            if addition or diagram_assignment is not None:
                                active = sorted(
                                    (
                                        n["position"]["new_path"],
                                        n["position"]["new_line"],
                                        n["resolved"],
                                        n["position"]["head_sha"] == head,
                                    )
                                    for n in forge.notes.values()
                                    if n.get("position")
                                )
                                assert len(active) == ((3 if addition else 2) if i >= 3 else 0)
                                if reuse:
                                    assert active == discussions[i]
                                else:
                                    discussions[i] = active
                            if not addition and (i == 3 if empty_file else head == heads[-1]):
                                expected_notes = {_CONSUMER: _FINDING, _INVOICE: _ZERO}
                                for note in forge.notes.values():
                                    if position := note.get("position"):
                                        assert position["new_line"] == 2 and not note["resolved"]
                                        assert position["head_sha"] == head
                                        assert (
                                            expected_notes.pop(position["new_path"]) in note["body"]
                                        )
                                assert not expected_notes
                            artifact = gitlab_history.ARTIFACT
                            if addition and reuse:
                                signed = json.loads(artifact.read_bytes())
                                body = signed["body"]
                                domain = (
                                    gitlab_history_groups.DOMAIN
                                    if client == "enriched"
                                    else "inventory"
                                )
                                assert signed["mac"] == gitlab_history._mac(domain, body)
                                if i:
                                    assert (
                                        body["parent"] == json.loads(forge.artifacts[9 + i])["mac"]
                                    )
                                    if client == "enriched" and i >= 3:
                                        tag = gitlab_history_groups._tag
                                        (caller,) = (
                                            g
                                            for g in body["groups"]
                                            if tag(_CALLER) in g["members"]
                                        )
                                        assert caller["reads"] == [tag("src/stock_feed.py")]
                                        assert caller["job"] == 10 + i
                                        if i == 5:
                                            assert {
                                                m
                                                for g in body["groups"]
                                                if g["job"] == 14
                                                for m in g["members"]
                                            } == {
                                                tag(p)
                                                for p in (
                                                    _MEMBERS,
                                                    _PRICE if diagram else _PRODUCER,
                                                    weeks,
                                                )
                                            }
                                            if not diagram:
                                                assert [
                                                    g["job"]
                                                    for g in body["groups"]
                                                    if tag(_PRICE) in g["members"]
                                                ] == [13]
                                        assert {
                                            m
                                            for g in body["groups"]
                                            if g["job"] == 10
                                            for m in g["members"]
                                        } == {tag(p) for p in _STOCK | {"src/detached.py"}}
                                    if i == 3:
                                        if client == "enriched":
                                            assert [
                                                g["job"] for g in body["groups"] if g["job"] != 13
                                            ] == [10] * 3
                                        else:
                                            assert body["carried"] == gitlab_history._paths(
                                                {*_STOCK, "src/detached.py"}
                                            )
                            elif reuse and client == "enriched":
                                signed = json.loads(artifact.read_bytes())
                                body = signed["body"]
                                assert signed["mac"] == gitlab_history._mac(
                                    gitlab_history_groups.DOMAIN, body
                                )
                                if i:
                                    assert (
                                        body["parent"] == json.loads(forge.artifacts[9 + i])["mac"]
                                    ), capsys.readouterr().err[-1700:]
                                    assert {
                                        tag: g["job"]
                                        for g in body["groups"]
                                        if g["job"] != 10 + i
                                        for tag in g["members"]
                                    } == {
                                        gitlab_history_groups._tag(p): 10 + origins[p]
                                        for p in independent_paths
                                    }
                            elif reuse:
                                signed = json.loads(artifact.read_bytes())
                                body = signed["body"]
                                assert signed["mac"] == gitlab_history._mac("inventory", body)
                                if i:
                                    assert (
                                        body["parent"] == json.loads(forge.artifacts[9 + i])["mac"]
                                    )
                                    assert body["carried"] == gitlab_history._paths(
                                        independent_paths
                                    )
                                else:
                                    assert "parent" not in body
                            forge.finish(artifact.read_bytes() if artifact.exists() else None)
                            if reuse and i and not addition and not (empty_file and i > 3):
                                if i == 2:
                                    # The third job now carries the second job's signed evidence.
                                    del forge.artifacts[11]
                                endpoints = [
                                    url
                                    for method, url in forge.events[event_start:]
                                    if method == "GET"
                                ]
                                live = {10, 9 + i}
                                artifacts = [
                                    int(url.split("/")[-3])
                                    for url in endpoints
                                    if url.endswith("/.ocr-ci-history.json")
                                ]
                                assert sorted(artifacts) == sorted(list(live) * 2)
                                # CI context may also read jobs on the current pipeline.
                                job_pages = [
                                    int(url.split("/")[-2]) + 1
                                    for url in endpoints
                                    if url.endswith("/jobs")
                                    and not url.endswith(f"/pipelines/{9 + i}/jobs")
                                ]
                                expected_pages = list(live) + (
                                    [10] if forge.paginate_history else []
                                )
                                assert sorted(job_pages) == sorted(expected_pages * 2)
                                assert sum(
                                    url.endswith("/merge_requests/9/pipelines") for url in endpoints
                                ) == (4 if forge.paginate_history else 2)
                                assert sum("/repository/commits" in url for url in endpoints) == (
                                    2 if i == 1 else 4
                                )
                                if head == heads[-1] or (
                                    empty_file and i == 3 and 2 not in header_excluded
                                ):
                                    proof = gitlab_history.verify(result.copy())
                                    assert "relays" not in proof
                                    if i > 2:
                                        key = 9 + i
                                        previous = json.loads(forge.artifacts[key])
                                        original = forge.artifacts[key]
                                        previous["relays"][previous["body"]["parent"]]["scope"] = (
                                            "altered"
                                        )
                                        forge.artifacts[key] = json.dumps(previous).encode()
                                        assert not gitlab_history.producer_available(proof)
                                        forge.artifacts[key] = original
                                    del forge.artifacts[10]
                                    assert not gitlab_history.producer_available(proof)
                                    assert forge.events[-1][1].endswith(
                                        "/jobs/10/artifacts/.ocr-ci-history.json"
                                    )

                    assert [row["method"] for row in calls[before:]].count("tools/call") == int(
                        external
                    )
                    dispatched = {path for group in peer.groups for path in group}
                    origins.update(dict.fromkeys(dispatched, i))
                    if empty_file:
                        coverage = result["manifest"]["coverage"]
                        exclusions = {
                            r["path"]: r["exclude_reason"] for r in coverage.get("excluded", [])
                        }
                        if not reuse and empty_file in exclusions:
                            header_excluded.add(i)
                        if i in {3, 6}:
                            assert empty_file in dispatched and empty_file not in exclusions
                            request = json.dumps(peer.first[(empty_file,)])
                            assert "batch_size" in request
                            assert ("return 17" if i == 3 else "return 23") in request
                        elif i in header_excluded:
                            assert exclusions[empty_file] == "unchanged"
                            assert empty_file not in dispatched
                            paths.remove(empty_file)
                        elif not reuse or not i:
                            assert empty_file in dispatched
                        else:
                            assert exclusions[empty_file] == "user_exclude"
                    skipped = paths - dispatched
                    expected = independent_paths if reuse and i else set()
                    if diagram and client == "local":
                        assert "```mermaid" in (output / "report.md").read_text()
                    elif diagram:
                        assert result["_ocr_toolkit"]["diagram"]["state"] == "generated"
                    if addition:
                        expected = set()
                        if reuse and i:
                            expected = {*_STOCK, "src/detached.py"}
                            if i < 3:
                                expected.add(_CALENDAR)
                            if not diagram and i in {4, 5, 7}:
                                expected.add(_PRICE)
                            if not diagram and i == 5:
                                expected.add(_PRODUCER)
                            if i == 5:
                                expected.update({_MEMBERS, _PRICE, weeks})
                        if reuse and i == 3:
                            assert skipped.isdisjoint({_CALLER, _CALENDAR})
                        findings = {_CONSUMER: _FINDING, _INVOICE: _ZERO} if i >= 3 else {}
                        if i >= 3 and i != 5:
                            findings[_CALENDAR] = _NOTE
                        assert {c["path"]: c["content"] for c in result["comments"]} == findings
                    drawing = None
                    if diagram_assignment is not None:
                        assert peer.submitted_by == min(paths - skipped)
                        if client == "local":
                            drawing = (
                                (output / "report.md")
                                .read_text()
                                .split("```mermaid")[1]
                                .split("```")[0]
                            )
                        else:
                            drawing = json.dumps(
                                result["_ocr_toolkit"]["diagram"]["submission"], sort_keys=True
                            )
                        if peer.price_diagram:
                            assert (
                                "unit price 10",
                                "amount price 20",
                                "unit price 25",
                                "unit price 0",
                            )[min(i, 3)] in drawing
                    if addition or diagram_assignment is not None:
                        positions = sorted(
                            (
                                c["path"],
                                c["start_line"],
                                c["end_line"],
                                c["existing_code"],
                                c["content"],
                            )
                            for c in result["comments"]
                        )
                        if reuse:
                            assert (drawing, positions) == baseline[i]
                        else:
                            baseline[i] = drawing, positions
                        totals.append(
                            (
                                reuse,
                                i + 1,
                                len(peer.groups),
                                len(requests),
                                len(positions),
                                sorted(skipped) if addition else peer.submitted_by,
                            )
                        )
                    assert skipped == expected, (i, skipped, capsys.readouterr().err[-900:])
                    if diagram and expected:
                        assert peer.first
                        for request in peer.first.values():
                            assert {
                                json.loads(row)[0]
                                for row in _prompt_blocks(request["messages"], "prior_work")
                            } == expected
                    assert len(peer.groups) == len(paths - expected) - 1
                    if client == "local" and reuse:
                        runs.append(result["manifest"]["run_id"])
                        history = result["toolkit_incremental"]
                        retained = history["reused"] + history.get("skipped_files", [])
                        if addition:
                            assert {r["path"] for r in retained} == skipped
                            assert all(r["source_head"] in heads[:i] for r in retained)
                            if i == 3:
                                assert all(r["source_run"] == runs[0] for r in retained)
                            if i == 5:
                                assert {r["path"]: r["source_head"] for r in retained} == {
                                    **dict.fromkeys(_STOCK | {"src/detached.py"}, heads[0]),
                                    **dict.fromkeys({_MEMBERS, weeks}, heads[4]),
                                    _PRICE: heads[4] if diagram else heads[3],
                                    **({} if diagram else {_PRODUCER: heads[4]}),
                                }
                            if i in (7, 8):
                                assert {r["path"]: r["source_head"] for r in retained} == {
                                    "src/detached.py": heads[0],
                                    **dict.fromkeys(_STOCK, heads[0]),
                                    **({_PRICE: heads[6]} if i == 7 and not diagram else {}),
                                }
                        else:
                            assert {
                                row["path"]: (row["source_head"], row["source_run"])
                                for row in retained
                            } == {p: (heads[origins[p]], runs[origins[p]]) for p in expected}
                    assert result["manifest"]["execution"]["ocr_version"] == "v" + versions[i]
                    if addition:
                        continue
                    has_findings = i >= 3 if empty_file else head == heads[-1]
                    assert len(result["comments"]) == (2 if has_findings else 0)
                    assert {c["path"]: c["content"] for c in result["comments"]} == (
                        {_CONSUMER: _FINDING, _INVOICE: _ZERO} if has_findings else {}
                    )
    for row in totals:
        print("TOTAL", client, *row)


def _local(invocation, model, refs, output, reuse, diagram, capsys):
    original = provider_config._parse_https_url
    invocation.setattr(
        provider_config,
        "_parse_https_url",
        lambda value, name: urlsplit(value) if value == model else original(value, name),
    )
    for key, value in {
        "OCR_LLM_URL": model,
        "OCR_LLM_MODEL": "synthetic-model",
        "OCR_LLM_TOKEN": "synthetic-token",
        "OCR_LLM_PROTOCOL": "openai",
        "OCR_TELEMETRY_ENABLED": "false",
        "OCR_REVIEW_EFFORT": "low",
        "OCR_REVIEW_DIAGRAM_MODE": "local" if diagram else "off",
    }.items():
        invocation.setenv(key, value)
    result = output / "result.json"
    code = cli.main(
        [
            "local",
            "range",
            refs.base,
            refs.head,
            *(["--reuse"] if reuse else []),
            "--report",
            str(output / "report.md"),
            "--result",
            str(result),
            "--stderr",
            str(output / "stderr"),
            "--",
            "--no-filter",
            "--concurrency",
            "1",
        ]
    )
    assert code == 0, capsys.readouterr().err[-1400:]
    return json.loads(result.read_text())
