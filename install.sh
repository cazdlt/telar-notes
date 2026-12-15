#!/bin/sh
set -eu

REPO="${TELAR_REPO:-cazdlt/telar-notes}"
INSTALL_DIR="${TELAR_INSTALL_DIR:-${XDG_DATA_HOME:-$HOME/.local/share}/telar-notes}"
BIN_DIR="${TELAR_BIN_DIR:-$HOME/.local/bin}"
CONFIG_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/telar"
VERSION="${TELAR_VERSION:-latest}"
TARBALL=""
UNINSTALL=0
PURGE=0

usage() {
  cat <<'EOF'
Usage: install.sh [options]

Install, upgrade, or uninstall Telar Notes from prebuilt GitHub Releases.

Options:
  --version <tag|latest>  Release tag to install (default: latest)
  --dir <path>            Installation directory (default: ~/.local/share/telar-notes)
  --bin-dir <path>        Directory for the `telar` executable (default: ~/.local/bin)
  --tarball <path>        Install from a local release tarball instead of GitHub
  --uninstall             Remove the `telar` binary and installation directory
  --purge                 With --uninstall, also remove ~/.config/telar
  -h, --help              Show this help message
EOF
}

say() {
  printf '%s\n' "$*"
}

err() {
  printf 'Error: %s\n' "$*" >&2
  exit 1
}

need_cmd() {
  command -v "$1" >/dev/null 2>&1 || err "Required command not found: $1"
}

sha256_file() {
  if command -v sha256sum >/dev/null 2>&1; then
    sha256sum "$1" | awk '{print $1}'
  elif command -v shasum >/dev/null 2>&1; then
    shasum -a 256 "$1" | awk '{print $1}'
  else
    err "Neither sha256sum nor shasum is available to verify downloads."
  fi
}

while [ $# -gt 0 ]; do
  case "$1" in
    --version)
      [ $# -ge 2 ] || err "--version requires a value"
      VERSION="$2"
      shift 2
      ;;
    --dir)
      [ $# -ge 2 ] || err "--dir requires a value"
      INSTALL_DIR="$2"
      shift 2
      ;;
    --bin-dir)
      [ $# -ge 2 ] || err "--bin-dir requires a value"
      BIN_DIR="$2"
      shift 2
      ;;
    --tarball)
      [ $# -ge 2 ] || err "--tarball requires a path"
      TARBALL="$2"
      shift 2
      ;;
    --uninstall)
      UNINSTALL=1
      shift
      ;;
    --purge)
      PURGE=1
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      err "Unknown option: $1 (run with --help for usage)"
      ;;
  esac
done

if [ "$UNINSTALL" -eq 1 ]; then
  if [ -e "$BIN_DIR/telar" ] || [ -L "$BIN_DIR/telar" ]; then
    rm -f "$BIN_DIR/telar"
    say "Removed $BIN_DIR/telar"
  fi
  if [ -d "$INSTALL_DIR" ]; then
    rm -rf "$INSTALL_DIR"
    say "Removed $INSTALL_DIR"
  fi
  if [ "$PURGE" -eq 1 ]; then
    if [ -d "$CONFIG_DIR" ]; then
      rm -rf "$CONFIG_DIR"
      say "Removed $CONFIG_DIR"
    fi
  else
    say "Preserved configuration in $CONFIG_DIR (use --purge to remove it)."
  fi
  say "Telar Notes uninstalled."
  exit 0
fi

need_cmd tar
if ! command -v uv >/dev/null 2>&1; then
  err "uv is required (https://docs.astral.sh/uv/). Install it first with:
  curl -LsSf https://astral.sh/uv/install.sh | sh"
fi

TMP_DIR="$(mktemp -d)"
STAGING_DIR=""
cleanup() {
  rm -rf "$TMP_DIR"
  if [ -n "$STAGING_DIR" ] && [ -d "$STAGING_DIR" ]; then
    rm -rf "$STAGING_DIR"
  fi
}
trap cleanup EXIT INT TERM

if [ -n "$TARBALL" ]; then
  [ -f "$TARBALL" ] || err "Tarball not found: $TARBALL"
  ARCHIVE_PATH="$TARBALL"
  say "Installing Telar Notes from local archive $ARCHIVE_PATH..."
else
  need_cmd curl
  if [ "$VERSION" = "latest" ]; then
    say "Resolving latest release for $REPO..."
    RELEASE_JSON="$(curl -fsSL "https://api.github.com/repos/$REPO/releases/latest")" \
      || err "Failed to query GitHub Releases for $REPO."
    TAG="$(printf '%s\n' "$RELEASE_JSON" | sed -n 's/.*"tag_name"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' | head -n 1)"
    [ -n "$TAG" ] || err "Could not determine latest release tag from GitHub."
  else
    case "$VERSION" in
      v*) TAG="$VERSION" ;;
      *) TAG="v$VERSION" ;;
    esac
  fi

  CLEAN_VERSION="${TAG#v}"
  ARCHIVE_NAME="telar-notes-${CLEAN_VERSION}.tar.gz"
  BASE_URL="https://github.com/$REPO/releases/download/$TAG"
  ARCHIVE_PATH="$TMP_DIR/$ARCHIVE_NAME"
  SUMS_PATH="$TMP_DIR/SHA256SUMS"

  say "Downloading $ARCHIVE_NAME ($TAG)..."
  curl -fsSL "$BASE_URL/$ARCHIVE_NAME" -o "$ARCHIVE_PATH" \
    || err "Failed to download $BASE_URL/$ARCHIVE_NAME"
  curl -fsSL "$BASE_URL/SHA256SUMS" -o "$SUMS_PATH" \
    || err "Failed to download $BASE_URL/SHA256SUMS"

  EXPECTED_SHA="$(awk -v name="$ARCHIVE_NAME" '$2 == name || $2 == "*"name {print $1; exit}' "$SUMS_PATH")"
  [ -n "$EXPECTED_SHA" ] || err "Checksum entry for $ARCHIVE_NAME not found in SHA256SUMS."
  ACTUAL_SHA="$(sha256_file "$ARCHIVE_PATH")"
  [ "$ACTUAL_SHA" = "$EXPECTED_SHA" ] || err "Checksum mismatch for $ARCHIVE_NAME (expected $EXPECTED_SHA, got $ACTUAL_SHA)."
  say "Verified SHA-256 checksum."
fi

mkdir -p "$TMP_DIR/extract"
tar -xzf "$ARCHIVE_PATH" -C "$TMP_DIR/extract"

EXTRACTED_DIR=""
for entry in "$TMP_DIR/extract"/*; do
  if [ -d "$entry" ]; then
    EXTRACTED_DIR="$entry"
    break
  fi
done
[ -n "$EXTRACTED_DIR" ] || err "Archive did not contain an expected top-level directory."
[ -f "$EXTRACTED_DIR/pyproject.toml" ] || err "Archive is missing pyproject.toml."
[ -f "$EXTRACTED_DIR/web/dist/index.html" ] || err "Archive is missing built frontend (web/dist/index.html)."

INSTALL_PARENT="$(dirname "$INSTALL_DIR")"
mkdir -p "$INSTALL_PARENT" "$BIN_DIR"

STAGING_DIR="${INSTALL_DIR}.staging.$$"
rm -rf "$STAGING_DIR"
cp -R "$EXTRACTED_DIR" "$STAGING_DIR"

say "Setting up Python environment with uv..."
(cd "$STAGING_DIR" && uv sync --frozen --no-dev)

BACKUP_DIR=""
if [ -e "$INSTALL_DIR" ]; then
  BACKUP_DIR="${INSTALL_DIR}.prev.$$"
  rm -rf "$BACKUP_DIR"
  mv "$INSTALL_DIR" "$BACKUP_DIR"
fi

if mv "$STAGING_DIR" "$INSTALL_DIR"; then
  STAGING_DIR=""
  if [ -n "$BACKUP_DIR" ] && [ -d "$BACKUP_DIR" ]; then
    rm -rf "$BACKUP_DIR"
  fi
else
  if [ -n "$BACKUP_DIR" ] && [ -d "$BACKUP_DIR" ]; then
    mv "$BACKUP_DIR" "$INSTALL_DIR"
  fi
  err "Failed to move staged installation into $INSTALL_DIR."
fi

cat > "$BIN_DIR/telar" <<EOF
#!/bin/sh
set -eu

TELAR_INSTALL_DIR="\${TELAR_INSTALL_DIR:-$INSTALL_DIR}"
TELAR_BIN_DIR="\${TELAR_BIN_DIR:-$BIN_DIR}"
PYTHON_BIN="\$TELAR_INSTALL_DIR/.venv/bin/python"

case "\${1:-}" in
  upgrade)
    shift
    exec sh "\$TELAR_INSTALL_DIR/install.sh" --dir "\$TELAR_INSTALL_DIR" --bin-dir "\$TELAR_BIN_DIR" "\$@"
    ;;
  uninstall)
    shift
    exec sh "\$TELAR_INSTALL_DIR/install.sh" --dir "\$TELAR_INSTALL_DIR" --bin-dir "\$TELAR_BIN_DIR" --uninstall "\$@"
    ;;
  *)
    exec "\$PYTHON_BIN" "\$TELAR_INSTALL_DIR/server.py" "\$@"
    ;;
esac
EOF
chmod +x "$BIN_DIR/telar"

INSTALLED_VERSION="$(cat "$INSTALL_DIR/VERSION" 2>/dev/null || printf 'unknown')"
say ""
say "Telar Notes $INSTALLED_VERSION installed to $INSTALL_DIR"
say "Executable: $BIN_DIR/telar"

case ":$PATH:" in
  *":$BIN_DIR:"*) ;;
  *)
    say ""
    say "Add $BIN_DIR to your PATH to run 'telar' directly:"
    say "  export PATH=\"$BIN_DIR:\$PATH\""
    ;;
esac

say ""
say "Get started:"
say "  telar --vault /path/to/your-vault"
say "  telar doctor"
say "  telar upgrade"
say "  telar uninstall"
