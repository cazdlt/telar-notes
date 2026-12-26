"""Bearer token storage and verification helpers for external API and MCP access."""

from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timezone
from typing import Any

TOKEN_PREFIX = "tlr_"
_LAST_USED_DEBOUNCE_SECONDS = 60


def _now_iso() -> str:
    """Return the current UTC timestamp in ISO 8601 format."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def hash_token(plaintext: str) -> str:
    """Return the SHA-256 hex digest of a plaintext bearer token."""
    return hashlib.sha256(plaintext.encode("utf-8")).hexdigest()


def generate_token() -> tuple[str, str, str]:
    """Generate a new bearer token and return ``(plaintext, hash, display_prefix)``."""
    plaintext = f"{TOKEN_PREFIX}{secrets.token_urlsafe(32)}"
    return plaintext, hash_token(plaintext), plaintext[:10]


def public_token(entry: dict[str, Any]) -> dict[str, Any]:
    """Strip the secret hash before returning token metadata to clients."""
    return {
        "id": entry["id"],
        "name": entry["name"],
        "prefix": entry["prefix"],
        "created_at": entry["created_at"],
        "rotated_at": entry.get("rotated_at"),
        "last_used_at": entry.get("last_used_at"),
    }


def _tokens_list(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    """Return the normalized list of stored token entries from config."""
    raw = cfg.get("api_tokens")
    if not isinstance(raw, list):
        return []
    return [
        item
        for item in raw
        if isinstance(item, dict) and item.get("id") and item.get("hash")
    ]


def list_tokens(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    """Return public metadata for all stored bearer tokens."""
    return [public_token(entry) for entry in _tokens_list(cfg)]


def create_token(cfg: dict[str, Any], name: str) -> tuple[str, dict[str, Any]]:
    """Append a new bearer token to ``cfg`` and return ``(plaintext, public_entry)``."""
    plaintext, digest, prefix = generate_token()
    entry: dict[str, Any] = {
        "id": f"tok_{secrets.token_hex(6)}",
        "name": name,
        "hash": digest,
        "prefix": prefix,
        "created_at": _now_iso(),
        "rotated_at": None,
        "last_used_at": None,
    }
    tokens = _tokens_list(cfg)
    tokens.append(entry)
    cfg["api_tokens"] = tokens
    return plaintext, public_token(entry)


def rotate_token(
    cfg: dict[str, Any], token_id: str
) -> tuple[str, dict[str, Any]] | None:
    """Replace a token's secret in place, immediately invalidating the previous value."""
    tokens = _tokens_list(cfg)
    entry = next((item for item in tokens if item["id"] == token_id), None)
    if entry is None:
        return None
    plaintext, digest, prefix = generate_token()
    entry["hash"] = digest
    entry["prefix"] = prefix
    entry["rotated_at"] = _now_iso()
    cfg["api_tokens"] = tokens
    return plaintext, public_token(entry)


def revoke_token(cfg: dict[str, Any], token_id: str) -> bool:
    """Remove a token by ID; return True if a matching entry was deleted."""
    tokens = _tokens_list(cfg)
    remaining = [item for item in tokens if item["id"] != token_id]
    if len(remaining) == len(tokens):
        return False
    cfg["api_tokens"] = remaining
    return True


def verify_token(cfg: dict[str, Any], presented: str) -> tuple[bool, bool]:
    """Verify a presented bearer token against stored hashes.

    Returns ``(matched, updated_last_used)``. The caller should persist ``cfg``
    when ``updated_last_used`` is True.
    """
    if not presented:
        return False, False
    digest = hash_token(presented)
    tokens = _tokens_list(cfg)
    matched: dict[str, Any] | None = None
    for entry in tokens:
        stored = entry.get("hash")
        if isinstance(stored, str) and secrets.compare_digest(digest, stored):
            matched = entry
    if matched is None:
        return False, False

    now = datetime.now(timezone.utc)
    last_used = matched.get("last_used_at")
    should_update = True
    if isinstance(last_used, str):
        try:
            elapsed = (now - datetime.fromisoformat(last_used)).total_seconds()
            should_update = elapsed >= _LAST_USED_DEBOUNCE_SECONDS
        except ValueError:
            should_update = True
    if should_update:
        matched["last_used_at"] = now.isoformat(timespec="seconds")
        cfg["api_tokens"] = tokens
    return True, should_update
