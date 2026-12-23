#!/usr/bin/env bash
# Proves everything in rattle/ and prints the summary to paste in a pull request (ADR 8).
#
# It fails if the compiler is not the pinned one, if scan_rattle.py finds a hole, an axiom or a skipped
# proof, if any proof or test fails, or if the build prints an axiom. Bazel's own log goes to
# .cache/check_rattle.log. Arguments go to Bazel, such as --jobs=4.
#
#   scripts/check_rattle.sh
#   scripts/check_rattle.sh --jobs=4
#
# Needs rattle/local.bazelrc, as rattle/MODULE.bazel says, and Bazel.
set -euo pipefail

COMMIT=3237c1496bb7566637d2bacf51c67d8c984d4e56
COMPILER_SHA256=f33002fbf311d44a0c1d4df229dbcbed5bdb06e401a992fb12f615fdc35747e0
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
LOG="$ROOT/.cache/check_rattle.log"

# Prints a message to standard error and stops.
fail() {
  echo "check_rattle: $*" >&2
  exit 1
}

# Prints the folder of Rattle that rattle/local.bazelrc names.
rattle_folder() {
  local file="$ROOT/rattle/local.bazelrc"
  [[ -f "$file" ]] || fail "rattle/local.bazelrc is missing: rattle/MODULE.bazel says what it has."
  sed -n 's/.*--override_module=rattle=\([^ ]*\).*/\1/p' "$file" | head -n 1
}

# Prints seconds as "N min N s".
duration() {
  printf '%d min %02d s' $(($1 / 60)) $(($1 % 60))
}

# Runs Bazel in rattle/, adding its output to the log.
run_bazel() {
  (cd "$ROOT/rattle" && bazel "$@") >> "$LOG" 2>&1
}

folder="$(rattle_folder)"
[[ -x "$folder/build/rattle" ]] || fail "no compiler at $folder/build/rattle."
sha256="$(sha256sum "$folder/build/rattle" | cut -d ' ' -f 1)"
[[ "$sha256" == "$COMPILER_SHA256" ]] || fail "the compiler's SHA-256 is $sha256, not the pinned one."
commit="$(git -C "$folder/.." rev-parse HEAD)"
[[ "$commit" == "$COMMIT" ]] || fail "Rattle is at $commit, not at the pinned commit."
changed="$(git -C "$folder/.." status --porcelain --untracked-files=no | wc -l)"
[[ "$changed" == 0 ]] || fail "Rattle has $changed changed files."

python3 -I "$ROOT/scripts/scan_rattle.py" || fail "a finished proof may not have the lines above."

mkdir -p "$ROOT/.cache"
: > "$LOG"
start="$(date +%s)"
run_bazel build "$@" //... || fail "a proof failed: see $LOG."
tests="$(cd "$ROOT/rattle" && bazel query 'tests(//...)' 2>> "$LOG" | tr '\n' ' ')" || fail "bazel query failed: see $LOG."
if [[ -n "$tests" ]]; then
  run_bazel test "$@" //... || fail "a test failed: see $LOG."
fi
seconds=$(($(date +%s) - start))
! grep -qi 'axiom' "$LOG" || fail "the build printed an axiom: see $LOG."

targets="$(cd "$ROOT/rattle" && bazel query 'kind("^_(binary|library) rule", //...) except attr(name, "[.](dev|tests)$", //...)' 2>> "$LOG" | tr '\n' ' ')" || fail "bazel query failed: see $LOG."
processes="$(grep -E '^INFO: [0-9]+ process' "$LOG" | tail -n 1 | sed 's/^INFO: //' || true)"

cat << EOF
### Rattle proofs

| | |
|---|---|
| Result | **passed**: every proof checks, no hole, no axiom, nothing skipped |
| Command | \`scripts/check_rattle.sh${*:+ $*}\` |
| Targets | ${targets% } |
| Tests | ${tests:-none} |
| Time | $(duration "$seconds") |
| Bazel | ${processes:-no process line} Bazel reuses the result of an action whose inputs did not change. |
| Rattle | commit \`$commit\` |
| Compiler | SHA-256 \`$sha256\` |
| Machine | $(nproc) threads, $(free -g | awk '/^Mem:/ {print $2}') GiB, $(uname -sr) |
EOF
