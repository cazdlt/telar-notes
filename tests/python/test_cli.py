"""Tests for the Telar Notes CLI entrypoint."""

from __future__ import annotations

import pathlib

import pytest

import telar.__main__ as cli
from telar.config import TelarConfig


def test_get_version_reads_version_file_over_pyproject(
    tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "pyproject.toml").write_text('version = "0.1.0"\n', encoding="utf-8")
    monkeypatch.setattr(cli, "BASE_DIR", tmp_path)
    assert cli.get_version() == "0.1.0"

    (tmp_path / "VERSION").write_text("0.2.5\n", encoding="utf-8")
    assert cli.get_version() == "0.2.5"


def test_version_subcommand_prints_version(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(cli, "get_version", lambda: "1.2.3")
    cli.main(["version"])
    assert capsys.readouterr().out.strip() == "Telar Notes 1.2.3"


def test_doctor_reports_health_and_exit_code(
    tmp_path: pathlib.Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    dist_dir = tmp_path / "web" / "dist"
    dist_dir.mkdir(parents=True)
    (dist_dir / "index.html").write_text("<html></html>", encoding="utf-8")
    monkeypatch.setattr(cli, "BASE_DIR", tmp_path)
    monkeypatch.setattr(cli, "DIST_DIR", dist_dir)
    monkeypatch.setattr(cli, "_port_available", lambda _host, _port: True)

    with pytest.raises(SystemExit) as exc:
        cli.main(["doctor", "--port", "7799"])
    assert exc.value.code == 0
    out = capsys.readouterr().out
    assert "Frontend:    ok" in out
    assert "Port 7799:   available" in out

    (dist_dir / "index.html").unlink()
    with pytest.raises(SystemExit) as exc_missing:
        cli.main(["doctor", "--port", "7799"])
    assert exc_missing.value.code == 1


def test_resolve_vault_path_precedence(
    tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    explicit = tmp_path / "explicit"
    env_vault = tmp_path / "env"
    cfg_vault = tmp_path / "configured"
    for folder in (explicit, env_vault, cfg_vault):
        folder.mkdir()

    cfg = TelarConfig(tmp_path / "config.json")
    cfg.save(
        {
            "vaults": [{"name": "notes", "path": str(cfg_vault), "icon": "home"}],
            "default_vault": "notes",
        }
    )
    session = str(tmp_path / ".session")

    monkeypatch.delenv("TELAR_VAULT", raising=False)
    assert cli._resolve_vault_path(str(explicit), cfg, session) == str(
        explicit.resolve()
    )
    assert cli._resolve_vault_path(None, cfg, session) == str(cfg_vault.resolve())

    monkeypatch.setenv("TELAR_VAULT", str(env_vault))
    assert cli._resolve_vault_path(None, cfg, session) == str(env_vault.resolve())

    monkeypatch.delenv("TELAR_VAULT", raising=False)
    monkeypatch.chdir(tmp_path)
    empty_cfg = TelarConfig(tmp_path / "empty.json")
    assert cli._resolve_vault_path(None, empty_cfg, session) == str(tmp_path.resolve())
