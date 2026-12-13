"""Shared composition checks for governed federation registry v3."""

from types import SimpleNamespace
from urllib.parse import quote

import pytest

from ocr_toolkit import mcp_config

REGISTRY = """{
  "version": 3,
  "servers": {
    "docs": {
      "transport": {"type": "https", "url": "https://docs.example.invalid/mcp"},
      "tools": {"read": {
        "assurance": "review_read",
        "description": "Read operator-authorized documentation by exact identifier.",
        "input_schema": {
          "type": "object",
          "properties": {"id": {"type": "string", "maxLength": 128}},
          "required": ["id"],
          "additionalProperties": false
        }
      }}
    }
  }
}"""


def test_empty_registry_keeps_mandatory_evidence_mcp(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(mcp_config, "read_ocr_config", lambda: {"mcp_servers": {}})
    composition = mcp_config.compose_mcp_servers([])

    assert set(composition.payload) == {mcp_config.BUILTIN_EVIDENCE_SERVER}
    assert composition.capabilities[0].builtin is True
    assert composition.capabilities[0].tools == (
        "ocr_toolkit_evidence",
        "ocr_toolkit_evidence_search",
        "ocr_toolkit_evidence_coverage",
    )


def test_external_registry_requires_ready_gateway_and_preserves_builtin(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    servers = mcp_config.parse_mcp_servers(REGISTRY, profile="gitlab_mr")
    monkeypatch.setattr(mcp_config, "read_ocr_config", lambda: {"mcp_servers": {}})
    with pytest.raises(mcp_config.MCPConfigError, match="prepared gateway"):
        mcp_config.compose_mcp_servers(servers, profile="gitlab_mr")

    gateway = SimpleNamespace(
        aliases=("docs__read",),
        ocr_server={"command": "/private/python", "args": ["relay"], "tools": ["docs__read"]},
        secret_values=(),
    )
    composition = mcp_config.compose_mcp_servers(servers, profile="gitlab_mr", gateway=gateway)
    assert set(composition.payload) == {
        mcp_config.BUILTIN_EVIDENCE_SERVER,
        mcp_config.FEDERATION_SERVER,
    }
    assert [cap.server for cap in composition.capabilities] == [
        mcp_config.BUILTIN_EVIDENCE_SERVER,
        "docs",
    ]
    assert composition.capabilities[1].tools == ("docs__read",)


def test_old_direct_inputs_are_rejected_without_echoing_payload(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("OCR_MCP_REPLACE", "secret-old-value")
    with pytest.raises(mcp_config.MCPConfigError, match="was removed") as caught:
        mcp_config.parse_mcp_servers(REGISTRY)
    assert "secret-old-value" not in str(caught.value)


def test_inherited_direct_server_cannot_bypass_gateway(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        mcp_config,
        "read_ocr_config",
        lambda: {"mcp_servers": {"unowned": {"type": "remote"}}},
    )
    with pytest.raises(mcp_config.MCPConfigError, match="Inherited direct MCP"):
        mcp_config.compose_mcp_servers([])


@pytest.mark.parametrize("name", ["ocr_toolkit_evidence", "ocr_toolkit_federation"])
def test_registry_rejects_reserved_internal_server_names(name: str) -> None:
    raw = REGISTRY.replace('"docs":', f'"{name}":')
    with pytest.raises(mcp_config.MCPConfigError, match="Invalid governed MCP registry"):
        mcp_config.parse_mcp_servers(raw, profile="gitlab_mr")


def test_apply_and_verify_round_trip_exact_composition(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(mcp_config, "read_ocr_config", lambda: {"mcp_servers": {}})
    composition = mcp_config.compose_mcp_servers([])
    written: list[dict[str, object]] = []
    monkeypatch.setattr(mcp_config, "update_ocr_config", lambda update: written.append(update))

    mcp_config.apply_mcp_composition(composition)
    assert written == [{"mcp_servers": composition.payload}]

    monkeypatch.setattr(mcp_config, "read_ocr_config", lambda: {"mcp_servers": composition.payload})
    mcp_config.verify_mcp_composition(composition)
    monkeypatch.setattr(mcp_config, "read_ocr_config", lambda: {"mcp_servers": {}})
    with pytest.raises(mcp_config.MCPConfigError, match="does not match"):
        mcp_config.verify_mcp_composition(composition)


def test_apply_failure_redacts_raw_and_encoded_gateway_secret(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    secret = "token/value"
    composition = mcp_config.MCPComposition({}, (), (), (secret,))

    def fail(_update: object) -> None:
        raise mcp_config.OCRConfigError(f"write failed: {secret} {quote(secret, safe='')}")

    monkeypatch.setattr(mcp_config, "update_ocr_config", fail)
    with pytest.raises(mcp_config.MCPConfigError) as caught:
        mcp_config.apply_mcp_composition(composition)
    assert secret not in str(caught.value)
    assert quote(secret, safe="") not in str(caught.value)
    assert "***" in str(caught.value)


def test_configure_validates_registry_but_persists_only_mandatory_server(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("OCR_MCP_SERVERS_JSON", REGISTRY)
    monkeypatch.setattr(mcp_config, "read_ocr_config", lambda: {"mcp_servers": {}})
    written: list[dict[str, object]] = []
    monkeypatch.setattr(mcp_config, "update_ocr_config", lambda update: written.append(update))

    assert mcp_config.configure_mcp_servers() == 0
    output = capsys.readouterr().out
    assert "server=docs tool=docs__read assurance=review_read" in output
    assert "external sessions start at review" in output
    persisted = written[0]["mcp_servers"]
    assert isinstance(persisted, dict)
    assert set(persisted) == {mcp_config.BUILTIN_EVIDENCE_SERVER}


def test_composition_rejects_invalid_profile_and_relative_context_store(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(mcp_config, "read_ocr_config", lambda: {"mcp_servers": {}})
    with pytest.raises(mcp_config.MCPConfigError, match="profile"):
        mcp_config.compose_mcp_servers([], profile="unknown")
    with pytest.raises(mcp_config.MCPConfigError, match="absolute"):
        mcp_config.compose_mcp_servers(
            [],
            context=mcp_config.MCPContextConfig("relative.json", "a" * 32, "b" * 64),
        )


@pytest.mark.parametrize("detached", [False, True])
def test_builtin_command_keeps_evidence_receipts_with_original_review(
    monkeypatch, tmp_path, detached
):
    """Invoke the built-in argument parser from the actual composed server command."""
    import sys

    from ocr_toolkit.evidence import __main__ as server
    from tests.test_gitlinks import _git

    monkeypatch.setattr(mcp_config, "read_ocr_config", lambda: {})
    monkeypatch.delenv("OCR_MCP_SERVERS_JSON", raising=False)
    original = tmp_path / "source checkout"
    original.mkdir()
    _git(original, "init", "--template=")
    monkeypatch.chdir(tmp_path if detached else original)
    diagram = "a" * 32 if detached else ""
    expected = server.repository_artifacts(original)
    composition = mcp_config.build_mcp_composition(
        artifact_root=str(original) if detached else "",
        diagram_run_id=diagram,
        context=mcp_config.MCPContextConfig(str(expected.context_store), "b" * 32, "c" * 64),
    )
    args = composition.payload[mcp_config.BUILTIN_EVIDENCE_SERVER]["args"]
    assert args[:3] == ["-I", "-m", "ocr_toolkit.evidence"]
    monkeypatch.setattr(sys, "argv", args[2:])

    def serve(store, **kwargs):
        assert store == expected.store
        assert kwargs["action_receipt_path"] == expected.action_receipt
        assert kwargs["context_path"] == expected.context_store
        assert kwargs["context_run_id"] == "b" * 32
        assert kwargs["diagram_path"] == (expected.diagram if detached else None)
        return 0

    monkeypatch.setattr(server, "serve", serve)
    assert server.main() == 0


def test_builtin_rejects_unbound_or_missing_artifact_root(monkeypatch, tmp_path, capsys):
    import sys

    from ocr_toolkit.evidence import __main__ as server

    monkeypatch.setattr(mcp_config, "read_ocr_config", lambda: {})
    with pytest.raises(mcp_config.MCPConfigError, match="artifact root must be absolute"):
        mcp_config.compose_mcp_servers([], artifact_root="relative")
    for name, message in [
        ("relative", "artifact root must be absolute"),
        (str(tmp_path / "missing"), "private review paths are unavailable"),
    ]:
        monkeypatch.setattr(sys, "argv", ["evidence", "--artifact-root", name])
        with pytest.raises(SystemExit) as failure:
            server.main()
        assert failure.value.code == 2
        diagnostic = capsys.readouterr().err
        assert message in diagnostic and name not in diagnostic


def test_artifact_binding_cannot_bypass_gateway_ownership(monkeypatch, tmp_path):
    from dataclasses import replace

    monkeypatch.setattr(mcp_config, "read_ocr_config", lambda: {})
    servers = mcp_config.parse_mcp_servers(REGISTRY, profile="gitlab_mr")
    root = str(tmp_path)
    with pytest.raises(mcp_config.MCPConfigError, match="unprotected-target"):
        mcp_config.compose_mcp_servers(servers, artifact_root=root, allow_external=False)
    with pytest.raises(mcp_config.MCPConfigError, match="require HTTPS"):
        mcp_config.compose_mcp_servers(
            [replace(servers[0], transport="stdio")], artifact_root=root, profile="gitlab_mr"
        )
    with pytest.raises(mcp_config.MCPConfigError, match="inventory differs"):
        mcp_config.compose_mcp_servers(
            servers, artifact_root=root, gateway=SimpleNamespace(aliases=())
        )


def test_builtin_rejects_untrusted_command_and_failed_config_readback(monkeypatch, tmp_path):
    def unavailable():
        raise mcp_config.OCRConfigError("private detail")

    monkeypatch.setattr(mcp_config, "read_ocr_config", lambda: {})
    composition = mcp_config.compose_mcp_servers([], artifact_root=str(tmp_path))
    with monkeypatch.context() as child:
        child.setattr(mcp_config.sys, "executable", "python")
        with pytest.raises(mcp_config.MCPConfigError, match="must be absolute"):
            mcp_config.compose_mcp_servers([], artifact_root=str(tmp_path))
    monkeypatch.setattr(mcp_config, "read_ocr_config", lambda: {"mcp_servers": []})
    with pytest.raises(mcp_config.MCPConfigError, match="not an object"):
        mcp_config.verify_mcp_composition(composition)
    monkeypatch.setattr(mcp_config, "read_ocr_config", unavailable)
    with pytest.raises(mcp_config.MCPConfigError, match="cannot be read"):
        mcp_config.compose_mcp_servers([], artifact_root=str(tmp_path))
    with pytest.raises(mcp_config.MCPConfigError, match="Failed to read back"):
        mcp_config.verify_mcp_composition(composition)


def test_diagram_failure_keeps_original_evidence_binding(tmp_path, monkeypatch):
    monkeypatch.setattr(mcp_config, "read_ocr_config", lambda: {})
    warnings = []
    monkeypatch.setattr(mcp_config, "diagram_warning", lambda: warnings.append(True))
    args = {"artifact_root": str(tmp_path)}
    ordinary = mcp_config.compose_mcp_servers([], **args)
    assert mcp_config.compose_mcp_servers([], diagram_run_id="invalid", **args) == ordinary
    assert warnings == [True]
    with_diagram = mcp_config.with_diagram_output(ordinary, "a" * 32)
    with pytest.raises(mcp_config.MCPConfigError, match="already declared"):
        mcp_config.with_diagram_output(with_diagram, "b" * 32)


def test_builtin_rejects_an_external_alias_collision(tmp_path, monkeypatch):
    from dataclasses import replace

    monkeypatch.setattr(mcp_config, "read_ocr_config", lambda: {})
    (server,) = mcp_config.parse_mcp_servers(REGISTRY, profile="gitlab_mr")
    tool = replace(server.tools[0], alias=mcp_config.TOOL_NAME)
    gateway = SimpleNamespace(aliases=(tool.alias,), ocr_server={}, secret_values=())
    with pytest.raises(mcp_config.MCPConfigError, match="declared by both"):
        mcp_config.compose_mcp_servers(
            [replace(server, tools=(tool,))], gateway=gateway, artifact_root=str(tmp_path)
        )
