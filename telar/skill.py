"""Install, uninstall, and inspect the bundled telar-vault agent skill."""

from __future__ import annotations

import argparse
import pathlib
import shutil
import sys
from collections.abc import Callable

from telar.config import BASE_DIR

SKILL_NAME = "telar-vault"

SKILL_TARGETS: dict[str, tuple[str, pathlib.Path]] = {
    "agents": ("Open skills (~/.agents/skills)", pathlib.Path("~/.agents/skills")),
    "claude": ("Claude Code (~/.claude/skills)", pathlib.Path("~/.claude/skills")),
    "codex": ("Codex (~/.codex/skills)", pathlib.Path("~/.codex/skills")),
}


def skill_source_dir(base_dir: pathlib.Path | None = None) -> pathlib.Path:
    """Return the path to the bundled telar-vault skill directory."""
    root = BASE_DIR if base_dir is None else base_dir
    return root / "skills" / SKILL_NAME


def _target_root(name: str, home: pathlib.Path | None = None) -> pathlib.Path:
    """Resolve the skills root directory for a named target."""
    _, template = SKILL_TARGETS[name]
    if home is None:
        return template.expanduser()
    rel = pathlib.Path(*template.parts[1:])
    return home / rel


def _inspect_dest(dest: pathlib.Path, source: pathlib.Path) -> str:
    """Describe the installation state of a single skill destination."""
    if dest.is_symlink():
        try:
            resolved = dest.resolve()
        except OSError:
            return "broken symlink"
        if resolved == source.resolve():
            return "installed (symlink)"
        return f"symlink -> {resolved}"
    if dest.is_dir():
        if (dest / "SKILL.md").is_file():
            return "installed (copy)"
        return "exists (directory)"
    if dest.exists():
        return "exists (file)"
    return "not installed"


def _parse_target_tokens(tokens: list[str]) -> list[str]:
    """Expand comma-separated target names and 'all' into ordered unique keys."""
    selected: list[str] = []
    valid = set(SKILL_TARGETS)
    for token in tokens:
        for raw_part in token.split(","):
            part = raw_part.strip().lower()
            if not part:
                continue
            if part == "all":
                for key in SKILL_TARGETS:
                    if key not in selected:
                        selected.append(key)
                continue
            if part not in valid:
                choices = ", ".join([*SKILL_TARGETS, "all"])
                raise ValueError(f"Unknown target '{part}'. Choose from: {choices}")
            if part not in selected:
                selected.append(part)
    return selected


def _prompt_targets(
    action: str,
    source: pathlib.Path,
    home: pathlib.Path | None = None,
    input_fn: Callable[[str], str] = input,
) -> list[str]:
    """Interactively prompt the user to select one or more skill targets."""
    keys = list(SKILL_TARGETS)
    print(f"Select target(s) to {action} '{SKILL_NAME}':")
    for idx, key in enumerate(keys, start=1):
        label, _ = SKILL_TARGETS[key]
        dest = _target_root(key, home) / SKILL_NAME
        state = _inspect_dest(dest, source)
        print(f"  [{idx}] {key:<6}  {label} [{state}]")

    try:
        raw = input_fn(
            "Enter numbers or names (comma-separated), 'all', or press Enter to cancel: "
        )
    except EOFError:
        return []

    raw = raw.strip()
    if not raw:
        return []

    selected: list[str] = []
    for raw_part in raw.split(","):
        part = raw_part.strip().lower()
        if not part:
            continue
        if part == "all":
            return keys
        if part.isdigit():
            idx = int(part)
            if 1 <= idx <= len(keys):
                key = keys[idx - 1]
                if key not in selected:
                    selected.append(key)
                continue
            raise ValueError(f"Selection out of range: {part}")
        if part in SKILL_TARGETS:
            if part not in selected:
                selected.append(part)
            continue
        raise ValueError(f"Unknown selection: '{part}'")
    return selected


def _resolve_destinations(
    *,
    action: str,
    targets: list[str],
    select_all: bool,
    custom_dirs: list[str],
    source: pathlib.Path,
    home: pathlib.Path | None = None,
    is_tty: bool | None = None,
    input_fn: Callable[[str], str] = input,
) -> list[tuple[str, pathlib.Path]]:
    """Resolve explicit or interactively selected (label, dest_path) pairs."""
    tokens = list(targets)
    if select_all:
        tokens.append("all")

    chosen_keys = _parse_target_tokens(tokens)

    if not chosen_keys and not custom_dirs:
        tty = sys.stdin.isatty() if is_tty is None else is_tty
        if not tty:
            raise ValueError(
                "No target specified. Pass --target <agents|claude|codex|all>, "
                "--all, or --dir <path>."
            )
        chosen_keys = _prompt_targets(action, source, home=home, input_fn=input_fn)

    destinations: list[tuple[str, pathlib.Path]] = []
    for key in chosen_keys:
        destinations.append((key, _target_root(key, home) / SKILL_NAME))
    for raw_dir in custom_dirs:
        root = pathlib.Path(raw_dir).expanduser().resolve()
        destinations.append((str(root), root / SKILL_NAME))
    return destinations


def _install_one(
    source: pathlib.Path, dest: pathlib.Path, *, copy: bool, force: bool
) -> str:
    """Install the skill to dest via symlink (default) or copy."""
    if dest.exists() or dest.is_symlink():
        if dest.is_symlink() and not copy:
            try:
                if dest.resolve() == source.resolve():
                    return "already installed (symlink)"
            except OSError:
                pass
        if not force:
            raise FileExistsError(
                f"Destination already exists: {dest} (pass --force to overwrite)"
            )
        if dest.is_symlink() or dest.is_file():
            dest.unlink()
        else:
            shutil.rmtree(dest)

    dest.parent.mkdir(parents=True, exist_ok=True)
    if copy:
        shutil.copytree(
            source,
            dest,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
        )
        return "installed (copy)"
    dest.symlink_to(source, target_is_directory=True)
    return "installed (symlink)"


def _uninstall_one(dest: pathlib.Path) -> str:
    """Remove an installed skill symlink or directory at dest."""
    if not dest.exists() and not dest.is_symlink():
        return "not installed"
    if dest.is_symlink() or dest.is_file():
        dest.unlink()
        return "removed"
    shutil.rmtree(dest)
    return "removed"


def _print_status(source: pathlib.Path, home: pathlib.Path | None = None) -> int:
    """Print bundled skill source and status across known agent targets."""
    source_ok = (source / "SKILL.md").is_file()
    print(f"Skill '{SKILL_NAME}': {'ok' if source_ok else 'missing'} ({source})")
    for key, (label, _) in SKILL_TARGETS.items():
        dest = _target_root(key, home) / SKILL_NAME
        state = _inspect_dest(dest, source)
        print(f"  {key:<6}  {state:<22}  {dest}  [{label}]")
    return 0 if source_ok else 1


def run_skill_cli(
    args_list: list[str],
    *,
    base_dir: pathlib.Path | None = None,
    home: pathlib.Path | None = None,
    is_tty: bool | None = None,
    input_fn: Callable[[str], str] = input,
) -> int:
    """Execute `telar skill <subcommand>` and return an exit code."""
    parser = argparse.ArgumentParser(
        prog="telar skill",
        description=f"Install, uninstall, or inspect the bundled '{SKILL_NAME}' agent skill",
    )
    subparsers = parser.add_subparsers(dest="subcommand")

    install_p = subparsers.add_parser(
        "install",
        help="Install the telar-vault skill for one or more coding agents",
    )
    install_p.add_argument(
        "--target",
        "-t",
        action="append",
        default=[],
        help="Target agent(s): agents, claude, codex, or all (repeatable or comma-separated)",
    )
    install_p.add_argument(
        "--all",
        action="store_true",
        dest="select_all",
        help="Install for all supported targets (agents, claude, codex)",
    )
    install_p.add_argument(
        "--dir",
        action="append",
        default=[],
        dest="custom_dirs",
        help="Custom skills root directory (e.g. ./.claude/skills)",
    )
    install_p.add_argument(
        "--copy",
        action="store_true",
        help="Copy files instead of creating a symlink (default: symlink)",
    )
    install_p.add_argument(
        "--force",
        action="store_true",
        help="Overwrite an existing installation at the destination",
    )

    uninstall_p = subparsers.add_parser(
        "uninstall",
        help="Remove the telar-vault skill from one or more coding agents",
    )
    uninstall_p.add_argument(
        "--target",
        "-t",
        action="append",
        default=[],
        help="Target agent(s): agents, claude, codex, or all (repeatable or comma-separated)",
    )
    uninstall_p.add_argument(
        "--all",
        action="store_true",
        dest="select_all",
        help="Uninstall from all supported targets (agents, claude, codex)",
    )
    uninstall_p.add_argument(
        "--dir",
        action="append",
        default=[],
        dest="custom_dirs",
        help="Custom skills root directory (e.g. ./.claude/skills)",
    )

    subparsers.add_parser(
        "status",
        help="Show bundled skill path and installation status for each target",
    )

    parsed = parser.parse_args(args_list)
    source = skill_source_dir(base_dir)

    if parsed.subcommand in (None, "status"):
        return _print_status(source, home=home)

    if parsed.subcommand == "install":
        if not (source / "SKILL.md").is_file():
            print(f"Error: bundled skill not found at {source}", file=sys.stderr)
            return 1
        try:
            destinations = _resolve_destinations(
                action="install",
                targets=parsed.target,
                select_all=parsed.select_all,
                custom_dirs=parsed.custom_dirs,
                source=source,
                home=home,
                is_tty=is_tty,
                input_fn=input_fn,
            )
        except ValueError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 2

        if not destinations:
            print("Cancelled.")
            return 0

        exit_code = 0
        for label, dest in destinations:
            try:
                outcome = _install_one(
                    source, dest, copy=parsed.copy, force=parsed.force
                )
                print(f"{label}: {outcome} -> {dest}")
            except FileExistsError as exc:
                print(f"{label}: {exc}", file=sys.stderr)
                exit_code = 1
        return exit_code

    if parsed.subcommand == "uninstall":
        try:
            destinations = _resolve_destinations(
                action="uninstall",
                targets=parsed.target,
                select_all=parsed.select_all,
                custom_dirs=parsed.custom_dirs,
                source=source,
                home=home,
                is_tty=is_tty,
                input_fn=input_fn,
            )
        except ValueError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 2

        if not destinations:
            print("Cancelled.")
            return 0

        for label, dest in destinations:
            outcome = _uninstall_one(dest)
            print(f"{label}: {outcome} ({dest})")
        return 0

    return 2
