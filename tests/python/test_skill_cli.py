"""Tests for the `telar skill` CLI subcommand."""

from __future__ import annotations

import pathlib

import pytest

import telar.__main__ as cli
from telar.skill import SKILL_NAME, run_skill_cli


def _make_fake_repo(tmp_path: pathlib.Path) -> tuple[pathlib.Path, pathlib.Path]:
    base = tmp_path / "repo"
    skill_dir = base / "skills" / SKILL_NAME
    (skill_dir / "scripts" / "__pycache__").mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text("# telar-vault\n", encoding="utf-8")
    (skill_dir / "scripts" / "telar_cli.py").write_text(
        "print('ok')\n", encoding="utf-8"
    )
    (skill_dir / "scripts" / "__pycache__" / "telar_cli.cpython-314.pyc").write_bytes(
        b"\x00"
    )
    home = tmp_path / "home"
    home.mkdir()
    return base, home


def test_skill_install_explicit_targets_creates_symlinks(
    tmp_path: pathlib.Path, capsys: pytest.CaptureFixture[str]
) -> None:
    base, home = _make_fake_repo(tmp_path)

    code = run_skill_cli(
        ["install", "--target", "claude,codex"],
        base_dir=base,
        home=home,
        is_tty=False,
    )
    assert code == 0
    out = capsys.readouterr().out
    assert "claude: installed (symlink)" in out
    assert "codex: installed (symlink)" in out

    claude_dest = home / ".claude" / "skills" / SKILL_NAME
    codex_dest = home / ".codex" / "skills" / SKILL_NAME
    agents_dest = home / ".agents" / "skills" / SKILL_NAME

    assert claude_dest.is_symlink()
    assert claude_dest.resolve() == (base / "skills" / SKILL_NAME).resolve()
    assert codex_dest.is_symlink()
    assert not agents_dest.exists()

    # Re-running on matching symlink is idempotent without --force.
    assert (
        run_skill_cli(
            ["install", "--target", "claude"],
            base_dir=base,
            home=home,
            is_tty=False,
        )
        == 0
    )


def test_skill_install_all_and_status(
    tmp_path: pathlib.Path, capsys: pytest.CaptureFixture[str]
) -> None:
    base, home = _make_fake_repo(tmp_path)

    assert run_skill_cli(["install", "--all"], base_dir=base, home=home) == 0
    capsys.readouterr()

    assert run_skill_cli(["status"], base_dir=base, home=home) == 0
    status_out = capsys.readouterr().out
    for key in ("agents", "claude", "codex"):
        assert key in status_out
        assert "installed (symlink)" in status_out


def test_skill_install_copy_custom_dir_and_force(
    tmp_path: pathlib.Path, capsys: pytest.CaptureFixture[str]
) -> None:
    base, home = _make_fake_repo(tmp_path)
    custom_root = tmp_path / "project" / ".claude" / "skills"

    assert (
        run_skill_cli(
            ["install", "--dir", str(custom_root), "--copy"],
            base_dir=base,
            home=home,
        )
        == 0
    )
    dest = custom_root / SKILL_NAME
    assert dest.is_dir() and not dest.is_symlink()
    assert (dest / "SKILL.md").is_file()
    assert not (dest / "scripts" / "__pycache__").exists()

    # Without --force, existing directory fails.
    assert (
        run_skill_cli(
            ["install", "--dir", str(custom_root)],
            base_dir=base,
            home=home,
        )
        == 1
    )
    capsys.readouterr()

    # With --force, replaces copy with symlink.
    assert (
        run_skill_cli(
            ["install", "--dir", str(custom_root), "--force"],
            base_dir=base,
            home=home,
        )
        == 0
    )
    assert dest.is_symlink()


def test_skill_install_interactive_selector_and_cancel(
    tmp_path: pathlib.Path, capsys: pytest.CaptureFixture[str]
) -> None:
    base, home = _make_fake_repo(tmp_path)

    # Empty Enter cancels cleanly (not mandatory).
    assert (
        run_skill_cli(
            ["install"],
            base_dir=base,
            home=home,
            is_tty=True,
            input_fn=lambda _prompt: "",
        )
        == 0
    )
    assert "Cancelled." in capsys.readouterr().out
    assert not (home / ".agents" / "skills" / SKILL_NAME).exists()

    # Numeric selection picks agents (1) and codex (3).
    assert (
        run_skill_cli(
            ["install"],
            base_dir=base,
            home=home,
            is_tty=True,
            input_fn=lambda _prompt: "1, 3",
        )
        == 0
    )
    assert (home / ".agents" / "skills" / SKILL_NAME).is_symlink()
    assert not (home / ".claude" / "skills" / SKILL_NAME).exists()
    assert (home / ".codex" / "skills" / SKILL_NAME).is_symlink()


def test_skill_install_non_tty_without_targets_errors(tmp_path: pathlib.Path) -> None:
    base, home = _make_fake_repo(tmp_path)
    assert run_skill_cli(["install"], base_dir=base, home=home, is_tty=False) == 2


def test_skill_uninstall(tmp_path: pathlib.Path) -> None:
    base, home = _make_fake_repo(tmp_path)
    assert run_skill_cli(["install", "--all"], base_dir=base, home=home) == 0
    assert (
        run_skill_cli(["uninstall", "--target", "claude"], base_dir=base, home=home)
        == 0
    )
    assert not (home / ".claude" / "skills" / SKILL_NAME).exists()
    assert (home / ".agents" / "skills" / SKILL_NAME).is_symlink()
    assert (home / ".codex" / "skills" / SKILL_NAME).is_symlink()


def test_main_wires_skill_subcommand(
    tmp_path: pathlib.Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    base, _ = _make_fake_repo(tmp_path)
    monkeypatch.setattr("telar.skill.BASE_DIR", base)

    with pytest.raises(SystemExit) as exc:
        cli.main(["skill", "status"])
    assert exc.value.code == 0
    assert f"Skill '{SKILL_NAME}': ok" in capsys.readouterr().out
