# Telar Notes

A local-first web editor for Markdown vaults, built with a Python backend and a Svelte 5 + TypeScript frontend.

> **Local and private self-hosted use only:** Telar Notes is designed for single-user use, either locally on `127.0.0.1` or self-hosted behind a private VPN/reverse proxy (e.g. Tailscale + Caddy, ideally inside Docker with `TELAR_ALLOWED_HOSTS`). It has no built-in authentication or multi-user isolation and reads/writes directly to the filesystem. **Do not** expose it to the public internet.

## Features

- Markdown editing with CodeMirror 6 and Live Preview
- Fenced code blocks with syntax highlighting, language autocomplete, and header language selector
- Debounced autosave (500 ms) with optimistic concurrency
- Wikilinks, backlinks, tags, frontmatter, and local graph view
- Title, content, link, and tag search
- File/folder creation, rename, move, and recoverable deletion (`.trash/`)
- Pasted images and local embeds
- Markdown tasks and task queries
- Mermaid diagrams and `.excalidraw` / `.excalidraw.md` editing
- Themes, font-size controls, reading mode, and multi-vault switching
- Deep links to notes, lines (`file:line` / `file:line:col`), headings, and block IDs
- macOS Finder reveal for files and folders
- Built-in Streamable HTTP MCP server (`/mcp`) and optional CLI skill (`skills/telar-vault/`) for AI clients

## Requirements

- Python 3.13+ and [`uv`](https://docs.astral.sh/uv/)
- Node.js and npm (only required when building from source or running JS tests; not needed for prebuilt releases)
- A modern browser

The bundled [`help/`](./help/Home.md) vault (also accessible via **Settings > Open docs**) documents day-to-day editor features, shortcuts, tasks, and deep links.

### External network requests (Google Fonts)

The frontend loads interface fonts at runtime from Google Fonts (`fonts.googleapis.com` and `fonts.gstatic.com`). Everything else is bundled locally. If you run offline or block external font requests, the browser will fall back to local system fonts.

## Install (prebuilt release)

Install the latest prebuilt GitHub Release (requires `uv`, no Node.js or git clone needed):

```bash
curl -fsSL https://raw.githubusercontent.com/cazdlt/telar-notes/main/install.sh | sh
```

The installer verifies `SHA256SUMS`, sets up the isolated environment under `~/.local/share/telar-notes`, and places the `telar` executable in `~/.local/bin/telar`.

```bash
telar                        # uses configured vault, TELAR_VAULT, or current directory (.)
telar --vault /path/to/vault # explicit vault
telar version                # installed version
telar doctor                 # check Python, build, config, vaults, and port
telar skill install          # optionally install telar-vault skill (agents, claude, codex)
telar upgrade                # upgrade to latest release (or --version vX.Y.Z)
telar uninstall              # remove app & binary (add --purge to also remove ~/.config/telar)
```

## Running locally

Start the development server against a vault:

```bash
scripts/dev.sh /path/to/your-vault
```

Then open <http://127.0.0.1:7731>.

You can pass a custom port as the second argument or use environment variables:

```bash
TELAR_VAULT=/path/to/your-vault TELAR_PORT=8000 scripts/dev.sh
```

To run the production build directly:

```bash
npm install
npm run build
uv run python server.py --vault /path/to/your-vault --port 7731
```

### Docker

Run locally with Docker Compose (bound to `127.0.0.1` only):

```bash
VAULT_PATH=/path/to/your-vault TELAR_UID=$(id -u) TELAR_GID=$(id -g) docker compose up --build
```

Then open <http://127.0.0.1:7731>.

Environment variables:

- `VAULT_PATH`: Vault directory mounted at `/vault` (defaults to `./help`).
- `TELAR_CONFIG_PATH`: Host directory mounted at `/config` (`XDG_CONFIG_HOME`) for app config and link indexes (defaults to `./.telar-config`).
- `TELAR_UID` / `TELAR_GID`: Host user and group IDs the container runs as (defaults to `1000:1000`). Match your host or Syncthing user so atomic writes (`0600`) remain owned by the right user.
- `TELAR_ALLOWED_HOSTS`: Optional comma-separated hostnames allowed in `Host` / `Origin` headers (empty by default). Set this only when fronting Telar with a private reverse proxy/VPN (such as Tailscale + Caddy), as Telar has no built-in authentication and must never be exposed to the public internet.

For repeatable server deployments, copy `.env.example` to `.env`, set `VAULT_PATH` (and any other variables), then run:

```bash
./scripts/deploy.sh   # initial start / rebuild using .env
./scripts/upgrade.sh  # git pull --ff-only + deploy.sh
```

## Configuration

Configuration is stored at `~/.config/telar/config.json` (or `$XDG_CONFIG_HOME/telar/config.json` if `XDG_CONFIG_HOME` is set), and per-vault link indexes are stored under `$XDG_CONFIG_HOME/telar/indexes/` (not inside the vault). To configure multiple vaults:

```json
{
  "vaults": [
    {
      "name": "notes",
      "path": "/absolute/path/to/notes",
      "icon": "home"
    }
  ],
  "default_vault": "notes",
  "lang": "en",
  "theme_override": null,
  "font_size": 14
}
```

The `--vault` argument acts as a fallback when no vault is configured.

## MCP server

Telar Notes exposes a built-in stateless **Streamable HTTP MCP server** at `/mcp` on the same port as the web UI — no client-side installation or repo clone required. Add it to your MCP client config:

```json
{
  "mcpServers": {
    "telar": {
      "url": "http://127.0.0.1:7731/mcp"
    }
  }
}
```

For remote self-hosted setups (e.g. Tailscale + Caddy with `TELAR_ALLOWED_HOSTS`), multi-vault selection (`X-Vault` header or `vault` tool parameter), and the full tool reference, see [`docs/mcp.md`](./docs/mcp.md).

## Agent skill & remote CLI

Telar Notes bundles a generic agent skill in [`skills/telar-vault/`](./skills/telar-vault/SKILL.md) with a zero-dependency Python 3 CLI (`skills/telar-vault/scripts/telar_cli.py`) for coding agents (Claude Code, Codex, etc.) or terminal use:

```bash
# Interactive selector (agents, claude, codex) or explicit target flags
telar skill install
telar skill install --target claude,codex
telar skill install --all
telar skill install --dir ./.claude/skills --copy
telar skill status
telar skill uninstall --target claude

# Or install via the open skills CLI without installing Telar Notes locally
npx skills add cazdlt/telar-notes --skill telar-vault

# Point to a local or private self-hosted Telar instance
export TELAR_URL=https://telar.example.com
export TELAR_VAULT=personal   # optional, sets X-Vault header
```

See [`docs/http-api.md`](./docs/http-api.md) for the underlying note outline, section read, surgical patch, and task mutation endpoints.

## Project structure

- `telar/`: FastAPI application package (vault logic, indexers, search, routes, MCP server)
- `server.py`: Python CLI runner and backward-compatible entrypoint
- `src/`: Svelte 5 + TypeScript frontend
- `excalidraw-editor.html`, `src/excalidraw/`: isolated Excalidraw iframe
- `skills/telar-vault/`: bundled agent skill and zero-dependency `telar_cli.py` client
- `scripts/dev.sh`: development server launcher
- `scripts/build-release.sh`, `install.sh`: prebuilt release packager and standalone installer
- `scripts/deploy.sh`, `scripts/upgrade.sh`: Docker deployment and upgrade helpers
- `tests/python/`: HTTP API, MCP, and backend tests (frontend tests live beside source as `src/**/*.test.ts`)
- `help/`: bundled user guide Markdown vault
- `docs/`: HTTP API contract, MCP guide, and task reference documentation

## Quality checks

```bash
uv run ruff format --check telar server.py skills/telar-vault/scripts/telar_cli.py tests/python
uv run ruff check telar server.py skills/telar-vault/scripts/telar_cli.py tests/python
uv run ty check telar server.py skills/telar-vault/scripts/telar_cli.py tests/python
uv run pytest
npm install
npm run check
npm run test
```

## Future ideas

- **High priority:**
  - Periodic Notes defaults & behavior: English default folder (e.g. `daily`), allow empty folder for vault root, make daily template optional (fallback to blank note instead of `409`), hide "Today's note" ribbon button when disabled
  - Avoid overwriting `~/.config/telar/config.json` appearance preferences when opening Telar in a new browser/device without `localStorage` `telar-settings-migrated`
  - Wire or trim unwired Tasks plugin settings (`next_status_symbol`, `set_created_date`) and make disabling Tasks consistently disable task queries, references, and `/api/tasks*` routes
  - Update the link index and invalidate task cache on `POST /api/rename` and `POST /api/delete`
- **Polish:**
  - Excalidraw: match Dark/Light theme, only flush on `blur`/`visibilitychange`/`pagehide` when dirty, handle `409` conflicts on save
  - Cross-platform UI: platform-appropriate label for Reveal (instead of hardcoded Finder), `Ctrl` vs `⌘` shortcut hints, hide/label macOS-only folder picker on Linux/Docker
  - Graph view: re-read CSS theme colors on theme/aesthetic change, pause `requestAnimationFrame` loop once layout settles
  - UI & cleanup: accurate status bar mode (Reading, Excalidraw, non-Markdown), copy-link feedback, empty-state quick actions (*New note*, *Today's note*, *Open docs*), remove or consolidate unused `src/lib/plugins.ts`
- **Near-term:** LaTeX/KaTeX math rendering, split panes, explorer filtering & keyboard navigation, weekly/monthly periodic notes
- **Core & workflow:** Filesystem watcher & incremental indexing (replacing polling), built-in Git integration (status, diffs, commits)
- **Later:** Optional Vim mode, CSV-backed databases, Kanban task boards, extensible plugin API

## License

[MIT](./LICENSE)
