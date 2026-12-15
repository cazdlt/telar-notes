#!/usr/bin/env bash
set -euo pipefail

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
project_dir="$(cd -- "${script_dir}/.." && pwd)"

version=""
out_dir="${project_dir}/dist-release"
skip_build=0

usage() {
  cat <<'EOF'
Usage: scripts/build-release.sh [--version <vX.Y.Z>] [--out <dir>] [--skip-build]

Builds a precompiled Telar Notes release tarball (Python package + built frontend +
help vault + installer) and writes SHA256SUMS alongside it.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --version)
      version="${2:-}"
      shift 2
      ;;
    --out)
      out_dir="${2:-}"
      shift 2
      ;;
    --skip-build)
      skip_build=1
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      printf 'Unknown argument: %s\n' "$1" >&2
      usage >&2
      exit 2
      ;;
  esac
done

if [[ -z "${version}" ]]; then
  version="$(sed -n 's/^version = "\(.*\)"/\1/p' "${project_dir}/pyproject.toml" | head -n 1)"
fi
version="${version#v}"

if [[ -z "${version}" ]]; then
  printf 'Could not determine version. Pass --version <X.Y.Z>.\n' >&2
  exit 2
fi

cd "${project_dir}"

if [[ "${skip_build}" -eq 0 ]]; then
  if [[ ! -d "${project_dir}/node_modules" ]]; then
    npm ci
  fi
  npm run build
fi

if [[ ! -f "${project_dir}/web/dist/index.html" ]]; then
  printf 'Missing web/dist/index.html. Run npm run build first.\n' >&2
  exit 1
fi

mkdir -p "${out_dir}"
out_dir="$(cd -- "${out_dir}" && pwd)"

stage_parent="$(mktemp -d)"
trap 'rm -rf "${stage_parent}"' EXIT

package_name="telar-notes-${version}"
stage_dir="${stage_parent}/${package_name}"
mkdir -p "${stage_dir}/web"

cp -R "${project_dir}/telar" "${stage_dir}/telar"
find "${stage_dir}/telar" -type d -name '__pycache__' -exec rm -rf {} +
find "${stage_dir}/telar" -type f -name '*.pyc' -delete

cp -R "${project_dir}/web/dist" "${stage_dir}/web/dist"
cp -R "${project_dir}/help" "${stage_dir}/help"
if [[ -d "${project_dir}/skills" ]]; then
  cp -R "${project_dir}/skills" "${stage_dir}/skills"
  find "${stage_dir}/skills" -type d -name '__pycache__' -exec rm -rf {} +
  find "${stage_dir}/skills" -type f -name '*.pyc' -delete
fi
cp "${project_dir}/server.py" "${stage_dir}/server.py"
cp "${project_dir}/pyproject.toml" "${stage_dir}/pyproject.toml"
cp "${project_dir}/uv.lock" "${stage_dir}/uv.lock"
cp "${project_dir}/LICENSE" "${stage_dir}/LICENSE"
if [[ -f "${project_dir}/install.sh" ]]; then
  cp "${project_dir}/install.sh" "${stage_dir}/install.sh"
  chmod +x "${stage_dir}/install.sh"
fi
printf '%s\n' "${version}" > "${stage_dir}/VERSION"

tarball_name="${package_name}.tar.gz"
tarball_path="${out_dir}/${tarball_name}"
tar -czf "${tarball_path}" -C "${stage_parent}" "${package_name}"

checksum_file="${out_dir}/SHA256SUMS"
if command -v sha256sum >/dev/null 2>&1; then
  (cd "${out_dir}" && sha256sum "${tarball_name}" > "${checksum_file}")
elif command -v shasum >/dev/null 2>&1; then
  (cd "${out_dir}" && shasum -a 256 "${tarball_name}" > "${checksum_file}")
else
  printf 'Neither sha256sum nor shasum found.\n' >&2
  exit 1
fi

printf 'Built %s\n' "${tarball_path}"
cat "${checksum_file}"
