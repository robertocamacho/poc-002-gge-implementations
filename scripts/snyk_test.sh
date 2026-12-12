#!/usr/bin/env bash
# Snyk Open Source (npm and Python) and Snyk Code for one implementation, on a temporary copy.
#   scripts/snyk_test.sh ID WORK_DIR RESULTS_DIR
# Writes RESULTS_DIR/snyk-oss-ID-npm.json, snyk-oss-ID-python.json, snyk-code-ID.json and exit codes in snyk-ID-status.txt.
# Snyk exit codes: 0 no issues, 1 issues found, 2 or more failure. Only failures stop the script.
set -euo pipefail
id="$1"; work="$2/$id"; out="$3"
src="$(cd "$(dirname "$0")/.." && pwd)/implementations/$id"
[ -d "$src" ] || { echo "unknown implementation: $id" >&2; exit 2; }
mkdir -p "$work" "$out"
cp -a "$src/." "$work/"
status="$out/snyk-$id-status.txt"
: > "$status"

run() {  # name, then the snyk command
  local name="$1"; shift
  set +e; "$@"; local code=$?; set -e
  echo "$name exit=$code" >> "$status"
  if [ "$code" -ge 2 ]; then echo "$name failed with exit $code" >&2; return 1; fi
}

# npm: the single package-lock.json (root or frontend/), development dependencies included.
cd "$work"
lock="$(ls package-lock.json frontend/package-lock.json 2>/dev/null | head -1)"
run npm snyk test --file="$lock" --dev --json-file-output="$out/snyk-oss-$id-npm.json"

# Python: uv projects export the locked set (all groups); pip projects use their requirements file.
if [ -f uv.lock ]; then
  uv export --frozen --no-hashes --all-groups --no-emit-project -o requirements-snyk.txt
elif [ -f requirements-dev.txt ]; then
  cat requirements.txt requirements-dev.txt | grep -v '^-r ' > requirements-snyk.txt
else
  cp requirements.txt requirements-snyk.txt
fi
python -m venv .snyk-venv
.snyk-venv/bin/pip install --quiet --requirement requirements-snyk.txt
run python snyk test --file=requirements-snyk.txt --package-manager=pip --command="$work/.snyk-venv/bin/python" \
  --json-file-output="$out/snyk-oss-$id-python.json"
cp requirements-snyk.txt "$out/requirements-snyk-$id.txt"
rm -rf .snyk-venv requirements-snyk.txt

# Snyk Code (static analysis) over the implementation copy, without the analysis files added above.
run code snyk code test "$work" --json-file-output="$out/snyk-code-$id.json"
cat "$status"
