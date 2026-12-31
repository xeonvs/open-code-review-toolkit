#!/bin/sh
set -eu

mode=${1:-check}
run_logged_command() {
  if [ "$mode" = hosted-coverage ]; then
    uv run --no-sync sh -c "$1"
    return
  fi
  quality_command=$1
  if uv run --no-sync sh -c "$quality_command" >>"$log_file" 2>&1; then
    return 0
  else
    quality_status=$?
    echo "quality check failed: $quality_command" >&2
    tail -n 80 "$log_file" | cut -c 1-240 >&2
    exit "$quality_status"
  fi
}

verify_coverage_inputs() {
  current_inputs=$(uv run --no-sync python -I scripts/quality_inputs.py)
  if [ -z "$current_inputs" ] || [ "$current_inputs" != "$coverage_inputs" ]; then
    echo "Coverage inputs changed during validation. Repeat on stable sources." >&2
    exit 1
  fi
}

run_coverage_gate() {
  coverage_inputs=$(uv run --no-sync python -I scripts/quality_inputs.py)
  run_logged_command "pytest -q --cov=ocr_toolkit --cov-report=term --cov-fail-under=88 -n 4 --dist=loadfile --max-worker-restart=0 --durations=20 -m 'not reuse_extended'"
  verify_coverage_inputs
  run_boundary_reports
  verify_coverage_inputs
}

run_boundary_reports() {
  run_logged_command "coverage report --include=src/ocr_toolkit/ocr_result.py,src/ocr_toolkit/preflight.py --fail-under=85"
  run_logged_command "coverage report --include=src/ocr_toolkit/posting/workflow.py,src/ocr_toolkit/posting/gitlab.py,src/ocr_toolkit/posting/snapshot.py,src/ocr_toolkit/posting/gitlab_approval.py --fail-under=85"
  run_logged_command "coverage report --include=src/ocr_toolkit/review_runner.py,src/ocr_toolkit/context/broker.py,src/ocr_toolkit/context/store.py,src/ocr_toolkit/context/dlp/admission.py,src/ocr_toolkit/posting/approval.py --fail-under=85"
  run_logged_command "coverage report --include=src/ocr_toolkit/mcp_config.py,src/ocr_toolkit/providers/gitlab.py,src/ocr_toolkit/providers/gitlab_context.py,src/ocr_toolkit/providers/gitlab_discussions.py,src/ocr_toolkit/providers/gitlab_remediation.py,src/ocr_toolkit/context/policy.py,src/ocr_toolkit/result_contract.py --fail-under=85"
  run_logged_command "coverage report --include=src/ocr_toolkit/result_contract.py --fail-under=90"
  for coverage_module in providers/gitlab_ci evidence/policy/schema common/filesystem reporting/usage; do
    run_logged_command "coverage report --include=src/ocr_toolkit/$coverage_module.py --fail-under=85"
  done
  for budget_module in budgets store/serialization store/target container_paths ecosystems/dotnet/limits ecosystems/dotnet/xml ecosystems/dotnet/json ecosystems/dotnet/linking frameworks/providers/dotnet; do
    run_logged_command "coverage report --include=src/ocr_toolkit/evidence/$budget_module.py --fail-under=90"
  done
  for audit_module in arguments cli corpus scanner state limits worker_process report proof; do
    run_logged_command "coverage report --include=src/ocr_toolkit/dlp_audit/$audit_module.py --fail-under=90"
  done
  for source_module in local_arguments native_capabilities common/redaction common/value_boundaries common/literal_context context/code_text evidence/source_syntax context/dlp/admission context/dlp/contact_labels context/dlp/credentials context/dlp/decoding context/dlp/datetimes context/dlp/email context/dlp/markup context/dlp/numeric context/dlp/presentation context/dlp/projection context/dlp/result_prose diagrams/sources evidence/collectors/admission evidence/text_metadata evidence/text_contracts evidence/text_excerpts evidence/source_reader evidence/opaque_code posting/source_suggestions reporting/diagram_layout reporting/warnings; do
    run_logged_command "coverage report --include=src/ocr_toolkit/$source_module.py --fail-under=90"
  done
}

# CI has already synchronized its locked environment. Stream failures to Actions.
if [ "$mode" = hosted-coverage ]; then
  test -f "$OCR_READ_MISS_QUALIFY_BINARY"
  test -x "$OCR_READ_MISS_QUALIFY_BINARY"
  test "$OCR_READ_MISS_QUALIFY_BINARY" = "$OCR_GITLINK_QUALIFY_BINARY"
  test "$OCR_READ_MISS_QUALIFY_BINARY" = "$OCR_FEDERATION_QUALIFY_BINARY"
  OCR_REQUIRE_NATIVE_RECOVERY=1 uv run --no-sync pytest -q -rs \
    -n 4 --maxschedchunk=1 --max-worker-restart=0 --durations=10 \
    tests/test_installed_policy_e2e.py::test_installed_reuse_capacity \
    tests/test_installed_policy_e2e.py::test_installed_filtered_history \
    tests/test_installed_policy_e2e.py::test_installed_local_sources_and_analysis \
    tests/test_installed_policy_e2e.py::test_installed_native_binary_gitlab
  uv run --no-sync pytest --ignore=tests/test_installed_policy_e2e.py --cov=ocr_toolkit --cov-report=term-missing --cov-fail-under=88 -n 4 --dist=load --maxschedchunk=1 --max-worker-restart=0 --durations=20 -m "not reuse_extended" --native-first
  run_boundary_reports
  exit 0
fi

log_dir=${OCR_TOOLKIT_LOG_DIR:-.quality-logs}
mkdir -p "$log_dir"
log_file="$log_dir/${mode}.log"
quality_environment=${OCR_TOOLKIT_QUALITY_ENVIRONMENT:-$log_dir/venv}
export UV_PROJECT_ENVIRONMENT="$quality_environment"
: >"$log_file"

# An interrupted editable install can leave dist-info without RECORD. uv then
# warns while trying an uninstall that cannot be complete. This environment is
# private to the quality wrapper, so rebuild only that disposable environment
# before uv attempts package synchronization.
for metadata in "$quality_environment"/lib/python*/site-packages/open_code_review_toolkit-*.dist-info; do
  [ -e "$metadata" ] || continue
  if [ ! -f "$metadata/RECORD" ]; then
    uv venv --clear "$quality_environment" >"$log_dir/environment-repair.log" 2>&1
    break
  fi
done

# Synchronize the disposable environment before `uv run`. Besides keeping the
# subsequent commands quiet, this prevents uv from inspecting or repairing the
# developer's active environment when the wrapper is launched from one.
environment_sync_log=$log_dir/environment-sync.log
if ! uv sync --locked --all-groups >"$environment_sync_log" 2>&1; then
  echo "quality environment sync failed; last 80 lines follow" >&2
  tail -n 80 "$environment_sync_log" >&2
  exit 1
fi

case "$mode" in
  format)
    set -- uv run --no-sync ruff format .
    ;;
  lint)
    set -- uv run --no-sync ruff check .
    ;;
  test)
    set -- uv run --no-sync pytest -q
    ;;
  coverage)
    run_coverage_gate
    printf '%s passed; full output: %s\n' "$mode" "$log_file"
    exit 0
    ;;
  types)
    set -- uv run --no-sync mypy src/ocr_toolkit
    ;;
  security)
    set -- uv run --no-sync bandit -r src/ocr_toolkit --severity-level medium --confidence-level medium
    ;;
  check)
    run_logged_command "python scripts/public_content.py --privacy-only"
    for command in "ruff format --check ." "ruff check ." "mypy src/ocr_toolkit" "bandit -r src/ocr_toolkit --severity-level medium --confidence-level medium"; do
      run_logged_command "$command"
    done
    run_coverage_gate
    printf 'quality checks passed; full output: %s\n' "$log_file"
    exit 0
    ;;
  *)
    echo "usage: scripts/quality.sh [check|format|lint|test|coverage|types|security]" >&2
    exit 2
    ;;
esac

if "$@" >"$log_file" 2>&1; then
  printf '%s passed; full output: %s\n' "$mode" "$log_file"
else
  status=$?
  echo "$mode failed; last 80 lines follow" >&2
  tail -n 80 "$log_file" | cut -c 1-240 >&2
  exit "$status"
fi
