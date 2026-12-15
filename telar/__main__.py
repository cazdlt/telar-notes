"""CLI entrypoint for running and inspecting Telar Notes."""

from __future__ import annotations

import argparse
import os
import pathlib
import re
import socket
import sys
import threading
import time

import uvicorn

from telar.app import create_app
from telar.config import BASE_DIR, CONFIG_DIR, DIST_DIR, TelarConfig
from telar.skill import run_skill_cli


def get_version() -> str:
    """Return the installed Telar Notes version from VERSION or pyproject.toml."""
    version_file = BASE_DIR / "VERSION"
    if version_file.is_file():
        value = version_file.read_text(encoding="utf-8").strip()
        if value:
            return value
    pyproject = BASE_DIR / "pyproject.toml"
    if pyproject.is_file():
        match = re.search(
            r'^version\s*=\s*"([^"]+)"',
            pyproject.read_text(encoding="utf-8"),
            re.MULTILINE,
        )
        if match:
            return match.group(1)
    return "0.0.0"


def _port_available(host: str, port: int) -> bool:
    """Return True if a TCP bind to host:port succeeds."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind((host, port))
            return True
        except OSError:
            return False


def _run_doctor(host: str, port: int) -> int:
    """Print environment, build, config, and port diagnostics."""
    cfg = TelarConfig()
    data = cfg.load()
    vaults = data.get("vaults", [])
    frontend_ok = (DIST_DIR / "index.html").is_file()
    py_ver = (
        f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    )
    py_ok = sys.version_info >= (3, 13)
    port_ok = _port_available(host, port)

    print(f"Telar Notes {get_version()}")
    print(f"  Install dir: {BASE_DIR}")
    print(f"  Python:      {py_ver} ({'ok' if py_ok else 'requires >=3.13'})")
    print(
        f"  Frontend:    {'ok' if frontend_ok else 'missing'} ({DIST_DIR / 'index.html'})"
    )
    print(
        f"  Config:      {cfg.config_path} ({'exists' if cfg.config_path.exists() else 'not created yet'})"
    )
    if vaults:
        print(f"  Vaults ({len(vaults)}):")
        for entry in vaults:
            name = entry.get("name", "<unnamed>")
            vpath = pathlib.Path(entry.get("path", ""))
            status = "ok" if vpath.is_dir() else "missing"
            print(f"    - {name}: {vpath} ({status})")
    else:
        print(
            "  Vaults:      none configured (defaults to current directory or --vault)"
        )
    print(f"  Port {port}:   {'available' if port_ok else 'in use'} ({host})")

    return 0 if (frontend_ok and py_ok) else 1


def _resolve_vault_path(
    explicit: str | None, cfg: TelarConfig, session_path: str
) -> str:
    """Resolve vault path from CLI flag, TELAR_VAULT env, configured vaults, or '.'."""
    candidate = explicit or os.environ.get("TELAR_VAULT")
    if not candidate:
        active = cfg.get_active_vault(session_path)
        candidate = active.get("path")
    return str(pathlib.Path(candidate or ".").expanduser().resolve())


def _default_port() -> int:
    """Read TELAR_PORT from environment if valid, otherwise default to 7731."""
    raw = os.environ.get("TELAR_PORT", "")
    if raw.isdigit() and 1 <= int(raw) <= 65535:
        return int(raw)
    return 7731


def main(argv: list[str] | None = None) -> None:
    """Parse CLI arguments and run Telar Notes or a lifecycle subcommand."""
    args_list = list(sys.argv[1:] if argv is None else argv)

    if args_list and args_list[0] in {"version", "--version", "-V"}:
        print(f"Telar Notes {get_version()}")
        return

    if args_list and args_list[0] == "doctor":
        doc_parser = argparse.ArgumentParser(
            prog="telar doctor", description="Check Telar Notes installation health"
        )
        doc_parser.add_argument("--host", default="127.0.0.1")
        doc_parser.add_argument("--port", type=int, default=_default_port())
        doc_args = doc_parser.parse_args(args_list[1:])
        raise SystemExit(_run_doctor(doc_args.host, doc_args.port))

    if args_list and args_list[0] == "skill":
        raise SystemExit(run_skill_cli(args_list[1:]))

    if args_list and args_list[0] == "start":
        args_list = args_list[1:]

    parser = argparse.ArgumentParser(
        prog="telar",
        description="Telar Notes server (subcommands: start, version, doctor, skill; installed CLI also supports upgrade, uninstall)",
    )
    parser.add_argument(
        "--vault",
        default=None,
        help="Path to vault directory (defaults to TELAR_VAULT, configured vault, or '.')",
    )
    parser.add_argument(
        "--host", default="127.0.0.1", help="Bind address (default: 127.0.0.1)"
    )
    parser.add_argument("--port", type=int, default=_default_port())
    parser.add_argument(
        "--idle-timeout",
        type=int,
        default=900,
        help="Auto-shutdown after N seconds with no requests (0 = never)",
    )
    args = parser.parse_args(args_list)

    cfg = TelarConfig()
    session_path = str(CONFIG_DIR / ".session")
    vault_path = _resolve_vault_path(args.vault, cfg, session_path)

    activity = {"t": time.time()}
    app = create_app(
        vault_path=vault_path,
        config=cfg,
        session_path=session_path,
        activity=activity,
    )

    config = uvicorn.Config(
        app,
        host=args.host,
        port=args.port,
        access_log=False,
        log_level="warning",
    )
    server = uvicorn.Server(config)
    print(f"Telar Notes server running at http://{args.host}:{args.port}", flush=True)

    # Auto-shutdown after inactivity so forgotten background processes don't linger.
    if args.idle_timeout > 0:

        def _watchdog() -> None:
            while not server.should_exit:
                time.sleep(30)
                if time.time() - activity["t"] > args.idle_timeout:
                    server.should_exit = True
                    return

        threading.Thread(target=_watchdog, daemon=True).start()

    server.run()


if __name__ == "__main__":
    main()
