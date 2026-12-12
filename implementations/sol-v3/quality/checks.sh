#!/usr/bin/env bash
# Engineering checks that complement the conventional lint, type, format and test commands.
# Usage: bash quality/checks.sh signals|coverage|security|docs|all
#   signals   review signals (warnings only): complexity, function and file size, cycles, docstrings
#   coverage  line and branch coverage of new or changed lines against $BASELINE_DIR (default /baseline)
#   security  secrets, dependency lock consistency, known vulnerabilities and SBOM inventory
#   docs      validity of local links in Markdown documentation
# Review signals never fail the command. Secrets, lock or vulnerability findings return 1.
set -uo pipefail
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
cd "$root" || exit 2
baseline=${BASELINE_DIR:-/baseline}
reports=${REPORTS_DIR:-${TMPDIR:-/tmp}/quality-reports}
mkdir -p "$reports"
status=0

step() { printf '\n== %s\n' "$*"; }

python_files() {
  find "${1:-.}" \( -name .venv -o -name node_modules -o -name frontend -o -name data -o -name .quality \) -prune \
    -o -name '*.py' -type f -print
}

signals() {
  step "Python cyclomatic complexity > 10 (Ruff C901)"
  uv run --locked ruff check --select C901 --exit-zero --output-format concise .
  step "Python public API docstrings and format (Ruff D1/D2/D4, pep257)"
  uv run --locked ruff check --select D1,D2,D4 --ignore D100,D104 --exit-zero --output-format concise .
  step "Python functions longer than 60 physical lines (Radon line ranges)"
  uv run --locked radon cc -j -s -e '.venv/*,frontend/*,data/*' . > "$reports/radon-cc.json"
  uv run --locked python - "$reports/radon-cc.json" <<'PY'
import json
import sys

for path, blocks in sorted(json.load(open(sys.argv[1])).items()):
    for block in blocks if isinstance(blocks, list) else []:
        length = block["endline"] - block["lineno"] + 1
        if length > 60:
            print(f"{path}:{block['lineno']}: {block['type']} {block['name']} has {length} lines (>60)")
PY
  step "Python module size (Pylint too-many-lines > 800; 1,000 is the higher reference) and import cycles"
  mapfile -t files < <(python_files .)
  if ((${#files[@]})); then
    uv run --locked pylint --exit-zero --score=n "${files[@]}"
    for file in "${files[@]}"; do
      lines=$(wc -l < "$file")
      if ((lines >= 1000)); then echo "$file: $lines lines (>= 1,000: heightened review)"; fi
    done
  fi
  step "TypeScript complexity, function and file size (ESLint warnings; 300 lines is the higher reference)"
  (cd frontend && npx eslint --format stylish . | grep -E 'complexity|max-lines' || true)
  while IFS= read -r file; do
    lines=$(wc -l < "$file")
    if ((lines >= 300)); then echo "$file: $lines lines (>= 300: heightened review)"; fi
  done < <(find frontend/src frontend/e2e -type f \( -name '*.ts' -o -name '*.tsx' -o -name '*.mjs' \) 2>/dev/null)
  step "TypeScript circular dependencies and declared boundaries (dependency-cruiser)"
  (cd frontend && npx depcruise src $( [[ -d e2e ]] && echo e2e) --config .dependency-cruiser.cjs --output-type err || true)
  if grep -q '^\[tool.importlinter\]' pyproject.toml; then
    step "Python declared import boundaries (import-linter)"
    uv run --locked lint-imports || true
  fi
  if [[ -d $baseline ]] && [[ -n $(python_files "$baseline" | head -1) ]]; then
    step "Size and complexity compared with $baseline (Radon raw LOC and cyclomatic complexity)"
    for side in "$baseline" .; do
      printf '%s: ' "$side"
      uv run --locked radon raw -s -e '.venv/*,frontend/*,data/*' "$side" | tail -n 12 | tr -s ' \n' ' '
      echo
      uv run --locked radon cc -a -s -e '.venv/*,frontend/*,data/*,tests/*,*/tests/*' "$side" | tail -n 1
    done
  fi
  return 0
}

coverage() {
  local args=()
  for name in .venv node_modules dist coverage data __pycache__ .pytest_cache .mypy_cache .ruff_cache \
    playwright-report test-results; do
    args+=(-x "$name")
  done
  local base=$baseline
  if [[ ! -d $base ]]; then base=$(mktemp -d); fi
  step "New or changed lines relative to $baseline"
  # GNU diff output normalized to Git-style headers, which diff-cover expects.
  diff -ruN "${args[@]}" "${base%/}" . |
    sed -E "s#^diff -ruN .* \./(.*)\$#diff --git a/\1 b/\1#; s#^--- ${base%/}/([^\t]*).*#--- a/\1#; s#^\+\+\+ \./([^\t]*).*#+++ b/\1#" \
    > "$reports/changes.diff" || true
  grep -c '^+++ ' "$reports/changes.diff" | sed 's/^/changed files: /'
  step "Python tests with line and branch coverage"
  uv run --locked pytest -q --cov=. --cov-branch --cov-report=term --cov-report="xml:$reports/python-coverage.xml" || status=1
  step "Frontend tests with line and branch coverage"
  (cd frontend && npx vitest run --coverage --coverage.reporter=text-summary --coverage.reporter=lcov \
    --coverage.reportsDirectory="$reports/frontend-coverage") || status=1
  step "Changed-line coverage (target: ordinary >= 80%, critical >= 90%; warnings, not gates)"
  local reports_found=()
  [[ -f $reports/python-coverage.xml ]] && reports_found+=("$reports/python-coverage.xml")
  if [[ -f $reports/frontend-coverage/lcov.info ]]; then
    # Vitest records paths relative to frontend/; make them project-relative like the diff.
    sed -E 's#^SF:(\./)?#SF:frontend/#' "$reports/frontend-coverage/lcov.info" > "$reports/frontend-lcov.info"
    reports_found+=("$reports/frontend-lcov.info")
  fi
  # diff-cover resolves the project root through Git even with --diff-file. Point it at throwaway
  # metadata outside the project; the project itself needs no repository.
  local meta="$reports/diff-cover-meta.git"
  [[ -d $meta ]] || git init --quiet --bare "$meta"
  local report label
  for report in "${reports_found[@]}"; do
    label=$(basename "$(dirname "$report")")/$(basename "$report")
    printf -- '-- %s\n' "$label"
    GIT_DIR=$meta GIT_WORK_TREE=$root uv run --locked diff-cover "$report" \
      --diff-file="$reports/changes.diff" || true
    if [[ -n ${CRITICAL_PATHS:-} ]]; then
      printf -- '-- %s, critical paths: %s\n' "$label" "$CRITICAL_PATHS"
      local include=()
      for pattern in $CRITICAL_PATHS; do include+=(--include "$pattern"); done
      GIT_DIR=$meta GIT_WORK_TREE=$root uv run --locked diff-cover "$report" \
        --diff-file="$reports/changes.diff" "${include[@]}" || true
    fi
  done
}

security() {
  step "Secrets (detect-secrets)"
  local exclude='(^|/)(\.venv|node_modules|dist|coverage|data|\.[a-z_]+_cache|playwright-report|test-results)/|package-lock\.json$|uv\.lock$'
  uv run --locked detect-secrets scan --all-files --exclude-files "$exclude" . > "$reports/secrets.json"
  uv run --locked python - "$reports/secrets.json" <<'PY' || status=1
import json, sys
results = json.load(open(sys.argv[1]))["results"]
for path, findings in sorted(results.items()):
    for item in findings:
        print(f"{path}:{item['line_number']}: possible secret ({item['type']})")
sys.exit(1 if results else 0)
PY
  step "Declared dependencies and lockfiles"
  uv lock --check || status=1
  (cd frontend && npm ci --dry-run --ignore-scripts --no-audit --no-fund > /dev/null && echo "npm lock consistent") || status=1
  step "Known vulnerabilities in runtime and development dependencies (pip-audit, npm audit)"
  if [[ ${UV_OFFLINE:-} == 1 || ${npm_config_offline:-} == true ]]; then
    # Advisory databases are online services. Offline, the audit is not run here (not a pass and not
    # a finding); it runs on the delivered snapshot where advisory access exists.
    echo "NOT RUN: offline environment, no access to vulnerability advisories. Report the audit as not run."
  else
    uv export --locked --all-groups --no-emit-project --format requirements.txt > "$reports/requirements.txt"
    uv run --locked pip-audit --require-hashes --disable-pip -r "$reports/requirements.txt" || status=1
    (cd frontend && npm audit --audit-level=high) || status=1
  fi
  step "Software bill of materials (CycloneDX)"
  uv export --locked --all-groups --format cyclonedx1.5 > "$reports/sbom-python.cdx.json" && echo "Python SBOM: $reports/sbom-python.cdx.json"
  (cd frontend && npm sbom --sbom-format cyclonedx > "$reports/sbom-frontend.cdx.json") && echo "Frontend SBOM: $reports/sbom-frontend.cdx.json"
}

docs() {
  step "Local Markdown links (remark-validate-links)"
  mapfile -t markdown < <(find . \( -name node_modules -o -name .venv -o -name .quality -o -name data \) -prune -o -name '*.md' -type f -print)
  if ((${#markdown[@]})); then
    (cd frontend && npx remark --quiet --frail --no-config --no-ignore --use 'remark-validate-links=repository:false' \
      "${markdown[@]/#./..}" > /dev/null) || echo "warning: broken local links reported above"
  fi
}

case ${1:-all} in
  signals) signals ;;
  coverage) coverage ;;
  security) security ;;
  docs) docs ;;
  all) signals; coverage; security; docs ;;
  *) echo "Usage: bash quality/checks.sh signals|coverage|security|docs|all" >&2; exit 2 ;;
esac
exit "$status"
