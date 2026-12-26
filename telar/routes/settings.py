"""Configuration, settings, Obsidian import, and vault registry routes."""

from __future__ import annotations

import itertools
import json
import pathlib
import shutil
import subprocess
from typing import Annotated, Any

from fastapi import APIRouter, Header, Response
from fastapi.responses import JSONResponse

from telar.config import (
    HELP_DIR,
    HELP_VAULT_NAME,
    atomic_write_text,
    import_obsidian_settings,
    settings_payload,
    validate_preferences,
    vault_settings,
)
from telar.deps import StateDep, VaultDep, api_error
from telar.schemas import (
    SettingsUpdateRequest,
    TokenCreateRequest,
    VaultAddRequest,
    VaultNameRequest,
)
from telar.tokens import create_token, list_tokens, revoke_token, rotate_token
from telar.vault import materialize_vaults, registered_vaults, vaults_payload

router = APIRouter()


@router.get("/api/config")
def get_config(state: StateDep) -> dict[str, Any]:
    """Return the effective configuration."""
    return state.config.load()


@router.get("/api/settings")
def get_settings(
    state: StateDep,
    vault: VaultDep,
) -> dict[str, Any]:
    """Return preferences and active vault settings."""
    return settings_payload(state.config.load(), vault)


@router.post("/api/settings")
def post_settings(
    body: SettingsUpdateRequest,
    state: StateDep,
    vault: VaultDep,
) -> Response:
    """Validate and persist preferences and active vault settings."""
    valid_preferences = validate_preferences(body.preferences)
    normalized = vault_settings(
        {"vault_settings": {str(vault.resolve()): body.vault_settings}},
        vault,
    )
    cfg = state.config.load()
    cfg["preferences"] = valid_preferences
    entries = cfg.setdefault("vault_settings", {})
    if not isinstance(entries, dict):
        entries = cfg["vault_settings"] = {}
    existing = entries.get(str(vault.resolve()), {})
    entries[str(vault.resolve())] = {
        **(existing if isinstance(existing, dict) else {}),
        **normalized,
    }
    state.config.save(cfg)
    return JSONResponse(settings_payload(cfg, vault))


@router.post("/api/settings/import-obsidian")
def post_import_obsidian(
    state: StateDep,
    vault: VaultDep,
) -> dict[str, Any]:
    """Import supported plugin and attachment settings from ``.obsidian/``."""
    cfg = import_obsidian_settings(state.config.load(), vault)
    state.config.save(cfg)
    return settings_payload(cfg, vault)


@router.get("/api/vaults")
def get_vaults(
    state: StateDep,
    x_vault: Annotated[str | None, Header(alias="X-Vault")] = None,
) -> dict[str, Any]:
    """List registered vaults along with active and default names."""
    return vaults_payload(
        state.fallback_vault,
        state.config,
        state.session_path,
        state.config.load(),
        x_vault,
    )


@router.post("/api/session/vault")
def post_session_vault(
    body: VaultNameRequest,
    state: StateDep,
) -> Response:
    """Switch the active session vault."""
    name = body.vault
    if name not in {
        v["name"] for v in registered_vaults(state.fallback_vault, state.config.load())
    }:
        return api_error(404, "unknown vault")
    session = pathlib.Path(state.session_path)
    atomic_write_text(session, json.dumps({"active_vault": name}))
    return JSONResponse({"ok": True, "active_vault": name})


@router.post("/api/vaults/pick")
def post_vaults_pick() -> Response:
    """Open the native macOS folder picker dialog."""
    if not shutil.which("osascript"):
        return api_error(501, "folder picker requires macOS")
    script = [
        "activate",
        'POSIX path of (choose folder with prompt "Choose a vault folder")',
    ]
    result = subprocess.run(
        ["osascript", *itertools.chain(*(("-e", s) for s in script))],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        if "-128" in result.stderr:
            return JSONResponse({"cancelled": True})
        return api_error(500, "folder picker failed")
    picked = result.stdout.strip().rstrip("/") or "/"
    return JSONResponse({"path": picked})


@router.post("/api/vaults/add")
def post_vaults_add(
    body: VaultAddRequest,
    state: StateDep,
) -> Response:
    """Register an existing absolute folder as a vault."""
    target = pathlib.Path(body.path).expanduser()
    if not target.is_absolute():
        return api_error(400, "path must be absolute")
    target = target.resolve()
    if not target.is_dir():
        return api_error(404, "folder not found")
    if target == pathlib.Path(target.anchor):
        return api_error(400, "filesystem root cannot be a vault")
    cfg = state.config.load()
    vaults = materialize_vaults(state.fallback_vault, cfg)
    if any(pathlib.Path(v["path"]).resolve() == target for v in vaults):
        return api_error(409, "vault already registered")
    names = {v["name"] for v in vaults}
    if body.name is not None:
        name = body.name
        if name in names:
            return api_error(409, "vault name taken")
    else:
        name = target.name
        for counter in itertools.count(2):
            if name not in names:
                break
            name = f"{target.name} {counter}"
    vaults.append({"name": name, "path": str(target)})
    state.config.save(cfg)
    return JSONResponse(
        vaults_payload(state.fallback_vault, state.config, state.session_path, cfg)
    )


@router.post("/api/vaults/help")
def post_vaults_help(state: StateDep) -> Response:
    """Register the bundled ``help/`` folder as a vault if absent."""
    cfg = state.config.load()
    vaults = materialize_vaults(state.fallback_vault, cfg)
    help_path = HELP_DIR.resolve()
    if not help_path.is_dir():
        return api_error(404, "help folder not found")
    entry = next(
        (v for v in vaults if pathlib.Path(v["path"]).resolve() == help_path),
        None,
    )
    if entry is None:
        name = HELP_VAULT_NAME
        taken = {v["name"] for v in vaults}
        for counter in itertools.count(2):
            if name not in taken:
                break
            name = f"{HELP_VAULT_NAME} {counter}"
        entry = {"name": name, "path": str(help_path)}
        vaults.append(entry)
        state.config.save(cfg)
    payload = vaults_payload(
        state.fallback_vault, state.config, state.session_path, cfg
    )
    return JSONResponse({**payload, "help": entry["name"]})


@router.post("/api/vaults/remove")
def post_vaults_remove(
    body: VaultNameRequest,
    state: StateDep,
    vault: VaultDep,
) -> Response:
    """Unregister a vault without touching its files."""
    name = body.vault
    cfg = state.config.load()
    vaults = materialize_vaults(state.fallback_vault, cfg)
    entry = next((v for v in vaults if v["name"] == name), None)
    if entry is None:
        return api_error(404, "unknown vault")
    if len(vaults) == 1:
        return api_error(409, "cannot remove the last vault")
    if pathlib.Path(entry["path"]).resolve() == vault.resolve():
        return api_error(409, "switch to another vault before removing it")
    vaults.remove(entry)
    if cfg.get("default_vault") == name:
        cfg["default_vault"] = vaults[0]["name"]
    state.config.save(cfg)
    return JSONResponse(
        vaults_payload(state.fallback_vault, state.config, state.session_path, cfg)
    )


@router.post("/api/vaults/default")
def post_vaults_default(
    body: VaultNameRequest,
    state: StateDep,
) -> Response:
    """Set the default startup vault."""
    name = body.vault
    cfg = state.config.load()
    vaults = materialize_vaults(state.fallback_vault, cfg)
    if name not in {v["name"] for v in vaults}:
        return api_error(404, "unknown vault")
    cfg["default_vault"] = name
    state.config.save(cfg)
    return JSONResponse(
        vaults_payload(state.fallback_vault, state.config, state.session_path, cfg)
    )


@router.get("/api/tokens")
def get_tokens(state: StateDep) -> dict[str, Any]:
    """List bearer token metadata without exposing stored hashes."""
    return {"tokens": list_tokens(state.config.load())}


@router.post("/api/tokens")
def post_token(body: TokenCreateRequest, state: StateDep) -> Response:
    """Create a new bearer token and return its plaintext value once."""
    cfg = state.config.load()
    plaintext, entry = create_token(cfg, body.name)
    state.config.save(cfg)
    return JSONResponse({"token": plaintext, "entry": entry}, status_code=201)


@router.post("/api/tokens/{token_id}/rotate")
def post_rotate_token(token_id: str, state: StateDep) -> Response:
    """Rotate a bearer token, immediately invalidating its previous secret."""
    cfg = state.config.load()
    rotated = rotate_token(cfg, token_id)
    if rotated is None:
        return api_error(404, "unknown token")
    plaintext, entry = rotated
    state.config.save(cfg)
    return JSONResponse({"token": plaintext, "entry": entry})


@router.delete("/api/tokens/{token_id}")
def delete_token(token_id: str, state: StateDep) -> Response:
    """Revoke and delete a bearer token."""
    cfg = state.config.load()
    if not revoke_token(cfg, token_id):
        return api_error(404, "unknown token")
    state.config.save(cfg)
    return JSONResponse({"ok": True})
