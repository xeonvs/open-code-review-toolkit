#!/bin/sh
set -eu

usage() {
  echo "usage: scripts/gitleaks.sh [--version | --staged | --tree | <base-ref> [<head-ref>]]" >&2
  exit 2
}

[ "$#" -le 2 ] || usage

GITLEAKS_VERSION=8.30.1
readonly GITLEAKS_VERSION

if [ "${1:-}" = --version ]; then
  [ "$#" -eq 1 ] || usage
  printf '%s\n' "$GITLEAKS_VERSION"
  exit 0
fi

if [ "${1:-}" = --staged ] || [ "${1:-}" = --tree ]; then
  [ "$#" -eq 1 ] || usage
  installed_version=$(gitleaks version)
  [ "$installed_version" = "$GITLEAKS_VERSION" ] || {
    echo "pinned gitleaks version is required" >&2
    exit 2
  }
  script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
  if [ "$1" = --staged ]; then
    exec python3 "$script_dir/public_content.py" --staged
  fi
  exec python3 "$script_dir/public_content.py"
fi

export GIT_NO_REPLACE_OBJECTS=1
git_dir=$(git rev-parse --absolute-git-dir)
if [ "$(git rev-parse --is-shallow-repository)" != false ]; then
  echo "gitleaks history scan requires a complete Git history" >&2
  exit 2
fi
head_ref=${2:-HEAD}

if [ "$#" -ge 1 ]; then
  base_ref=$1
else
  base_ref=
  for candidate in origin/main main; do
    if git rev-parse --verify --quiet --end-of-options "${candidate}^{commit}" >/dev/null; then
      base_ref=$candidate
      break
    fi
  done
  if [ -z "$base_ref" ]; then
    echo "gitleaks base ref not found; fetch origin/main or pass an explicit base ref" >&2
    exit 2
  fi
fi

base_commit=$(git rev-parse --verify --end-of-options "${base_ref}^{commit}")
head_commit=$(git rev-parse --verify --end-of-options "${head_ref}^{commit}")

if ! git merge-base --is-ancestor "$base_commit" "$head_commit"; then
  echo "gitleaks base ref must be an ancestor of the head ref" >&2
  exit 2
fi

if ! command -v gitleaks >/dev/null 2>&1; then
  echo "gitleaks ${GITLEAKS_VERSION} is required; install it before validation" >&2
  exit 2
fi

installed_version=$(gitleaks version | sed -n '1s/^[vV]ersion: *//; s/^v//; p')
if [ "$installed_version" != "$GITLEAKS_VERSION" ]; then
  echo "gitleaks ${GITLEAKS_VERSION} is required; found ${installed_version:-unknown}" >&2
  exit 2
fi

# Gitleaks reads both config and ignore files from its source directory.
# Present only the base's policy while reading candidate history as Git objects.
policy_dir=$(mktemp -d "${TMPDIR:-/tmp}/ocr-gitleaks.XXXXXXXX")
trap 'rm -r -- "$policy_dir"' EXIT
trap 'exit 1' HUP INT TERM
for policy_file in .gitleaks.toml .gitleaksignore; do
  policy_entry=$(git ls-tree "$base_commit" -- "$policy_file")
  case "$policy_entry" in
    '') ;;
    '100644 blob '*|'100755 blob '*)
      git cat-file blob "${base_commit}:${policy_file}" >"$policy_dir/$policy_file"
      ;;
    *) echo "gitleaks base policy must be a regular file: $policy_file" >&2; exit 2 ;;
  esac
done

unset GITLEAKS_CONFIG GITLEAKS_CONFIG_TOML
log_opts="--no-ext-diff --no-textconv --diff-merges=first-parent ${base_commit}..${head_commit}"
cd "$policy_dir"
GIT_DIR="$git_dir" GIT_WORK_TREE="$policy_dir" \
  gitleaks git --redact=100 --exit-code=1 --log-level=warn --ignore-gitleaks-allow \
  --log-opts="$log_opts" .
