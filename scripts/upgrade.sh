#!/usr/bin/env bash
set -euo pipefail

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
project_dir="$(cd -- "${script_dir}/.." && pwd)"

CHECK_ONLY=false
AUTO_YES=false

usage() {
  cat <<USAGE
Usage: $0 [--check|--dry-run] [--yes|-y]

Options:
  --check, --dry-run  Fetch remote and preview pending commits and config changes without upgrading.
  --yes, -y           Skip confirmation prompt before pulling and deploying.
  -h, --help          Show this help message.
USAGE
}

for arg in "$@"; do
  case "$arg" in
    --check|--dry-run) CHECK_ONLY=true ;;
    --yes|-y) AUTO_YES=true ;;
    -h|--help) usage; exit 0 ;;
    *)
      printf 'Unknown argument: %s\n' "$arg" >&2
      usage >&2
      exit 2
      ;;
  esac
done

cd "${project_dir}"

BRANCH=$(git rev-parse --abbrev-ref HEAD)
UPSTREAM=$(git rev-parse --abbrev-ref --symbolic-full-name '@{u}' 2>/dev/null || printf 'origin/%s' "${BRANCH}")
REMOTE="${UPSTREAM%%/*}"
REMOTE_BRANCH="${UPSTREAM#*/}"

printf '=== Telar Notes: checking updates (%s) ===\n' "${UPSTREAM}"
git fetch --quiet "${REMOTE}" "${REMOTE_BRANCH}"

LOCAL_SHA=$(git rev-parse --short HEAD)
REMOTE_SHA=$(git rev-parse --short "${UPSTREAM}")
BEHIND=$(git rev-list --count "HEAD..${UPSTREAM}")
AHEAD=$(git rev-list --count "${UPSTREAM}..HEAD")
DIRTY=$(git status --porcelain)

printf '  local : %s\n' "${LOCAL_SHA}"
printf '  remote: %s\n' "${REMOTE_SHA}"

if [[ -n "${DIRTY}" ]]; then
  printf 'WARNING: working tree has uncommitted changes:\n'
  git status -sb
fi

if [[ "${AHEAD}" -gt 0 ]]; then
  printf 'WARNING: local branch is %s commit(s) ahead of %s.\n' "${AHEAD}" "${UPSTREAM}"
fi

if [[ "${BEHIND}" -eq 0 ]]; then
  printf 'Status: already up to date with %s.\n' "${UPSTREAM}"
else
  printf 'Pending commits (%s):\n' "${BEHIND}"
  git log --oneline "HEAD..${UPSTREAM}"

  CHANGED_FILES=$(git diff --name-only "HEAD..${UPSTREAM}")
  if printf '%s\n' "${CHANGED_FILES}" | grep -qE '^\.env\.example$'; then
    printf 'NOTE: .env.example changed — review your .env before restarting.\n'
  fi
  if printf '%s\n' "${CHANGED_FILES}" | grep -qE '^(docker-compose\.yml|Dockerfile)$'; then
    printf 'NOTE: Docker configuration changed (docker-compose.yml or Dockerfile).\n'
  fi
fi

if [[ "${CHECK_ONLY}" == "true" ]]; then
  exit 0
fi

if [[ -n "${DIRTY}" ]]; then
  printf 'ERROR: refusing to pull/upgrade with a dirty working tree. Clean or commit local changes first.\n' >&2
  exit 1
fi

if [[ "${AUTO_YES}" != "true" ]]; then
  if [[ "${BEHIND}" -eq 0 ]]; then
    read -r -p "Already up to date. Rebuild and redeploy Telar Notes anyway? [y/N] " reply
  else
    read -r -p "Pull ${BEHIND} commit(s) and redeploy Telar Notes? [y/N] " reply
  fi
  if [[ ! "${reply}" =~ ^[Yy]$ ]]; then
    printf 'Aborted.\n'
    exit 0
  fi
fi

if [[ "${BEHIND}" -gt 0 ]]; then
  git pull --ff-only
fi

"${script_dir}/deploy.sh"
docker image prune -f
