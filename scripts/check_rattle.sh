#!/usr/bin/env bash
# Proves everything in rattle/ and prints the summary to paste in a pull request (ADR 8).
#
# It fails if the compiler is not the pinned one, if scan_rattle.py finds a hole, an axiom, a skipped
# proof, a line over 100 characters or a function with a wrong comment or none, if a file is not laid
# out as Rattle's formatters lay it out, if any proof or test fails, or if the build prints an axiom.
# Bazel's own log goes to .cache/check_rattle.log. Arguments go to Bazel, such as --jobs=4.
#
# Bazel does not print again what a result that it reuses printed, so the build shows only the axioms of
# what is proved now. To look at all of it, run `bazel clean` in rattle/ first.
#
#   scripts/check_rattle.sh
#   scripts/check_rattle.sh --jobs=4
#
# Needs rattle/local.bazelrc, as rattle/MODULE.bazel says, Bazel, python3, and the antt that the build
# of Rattle left in its folder.
set -euo pipefail

COMMIT=3237c1496bb7566637d2bacf51c67d8c984d4e56
COMPILER_SHA256=f33002fbf311d44a0c1d4df229dbcbed5bdb06e401a992fb12f615fdc35747e0
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
LOG="$ROOT/.cache/check_rattle.log"

# Prints a message to standard error and stops.
#
# Args:
#     $*: The message.
#
# Raises:
#     Code 1, always: it ends the shell that it runs in.
fail() {
  echo "check_rattle: $*" >&2
  exit 1
}

# Prints the folder of Rattle that rattle/local.bazelrc names.
#
# Returns:
#     The folder, on standard output, or an empty line if the file does not name one.
#
# Raises:
#     Code 1, if the file is missing.
rattle_folder() {
  local file="$ROOT/rattle/local.bazelrc"
  [[ -f "$file" ]] || fail "rattle/local.bazelrc is missing: rattle/MODULE.bazel says what it has."
  sed -n 's/.*--override_module=rattle=\([^ ]*\).*/\1/p' "$file" | head -n 1
}

# Prints seconds as "N min NN s".
#
# Args:
#     $1: The seconds.
#
# Returns:
#     The text, on standard output, with no new line.
duration() {
  printf '%d min %02d s' $(($1 / 60)) $(($1 % 60))
}

# Prints the targets that a Bazel query finds in rattle/, on one line.
#
# Args:
#     $1: The query.
#
# Returns:
#     The targets, on standard output, with a space after each one.
#
# Raises:
#     Code 1, if the query fails.
query() {
  (cd "$ROOT/rattle" && bazel query "$1" 2>> "$LOG") | tr '\n' ' ' || fail "bazel query failed: see $LOG."
}

# Fails if a .rt file is not as rattle_format lays it out, or a .antt file not as antt fmt does. antt fmt
# cannot read a file that imports a module that the compiler makes, such as RattleGenerated.Prelude, so
# it counts how many it read, for the summary, in antt_read and antt_all.
#
# Raises:
#     Code 1, if one of the two programs is missing or refuses a .rt file, or if a file is laid out in
#     another way.
check_format() {
  local antt="$folder/build/cargo/release/antt" file laid
  "$antt" --version > /dev/null 2>&1 || fail "no antt runs at $antt, so the .antt files cannot be checked."
  (cd "$ROOT/rattle" && bazel build @rattle//tools/format/cli:rattle_format) >> "$LOG" 2>&1 ||
    fail "rattle_format did not build: see $LOG."
  copy="$(mktemp -d)"
  trap 'rm -rf "$copy"' EXIT
  while IFS= read -r file; do
    mkdir -p "$copy/$(dirname "$file")" && cp "$ROOT/rattle/$file" "$copy/$file"
  done < <(cd "$ROOT/rattle" && find . -name '*.rt' -not -path './bazel-*')
  find "$copy" -name '*.rt' -exec "$ROOT/rattle/bazel-bin/external/rattle+/tools/format/cli/rattle_format" {} + ||
    fail "rattle_format refused a file."
  while IFS= read -r file; do
    cmp -s "$ROOT/rattle/$file" "$copy/$file" || fail "$file is not as rattle_format lays it out."
  done < <(cd "$ROOT/rattle" && find . -name '*.rt' -not -path './bazel-*')
  antt_read=0
  antt_all=0
  while IFS= read -r file; do
    antt_all=$((antt_all + 1))
    if laid="$("$antt" fmt --stdout "$file" 2> /dev/null)"; then
      antt_read=$((antt_read + 1))
      [[ "$laid" == "$(cat "$file")" ]] || fail "$file is not as antt fmt lays it out."
    fi
  done < <(find "$ROOT/rattle" -name '*.antt' -not -path '*/bazel-*')
}

# Runs Bazel in rattle/, adding its output to the log.
#
# Args:
#     $@: The command of Bazel, with its options and its targets.
#
# Raises:
#     The code of Bazel, if it fails.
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
check_format
# The rules of Rattle tag NAME.dev, NAME.tests and NAME.tests.dev as manual. Any other manual target would
# be skipped by //... and still look proved.
manual="$(query 'attr(tags, "\bmanual\b", //...) except attr(name, "[.](dev|tests|tests[.]dev)$", //...)')" || exit 1
[[ -z "$manual" ]] || fail "//... skips these manual targets, so they are not proved: $manual"
# rattle_test adds NAME_harness and NAME_io_harness, which are built too, but not listed.
crates="$(query 'kind("^_(binary|library) rule", //...) except attr(name, "([.](dev|tests)|_harness)$", //...)')" || exit 1
suites="$(query 'attr(name, "[.]tests$", //...) except attr(name, "[.]dev$", //...)')" || exit 1

start="$(date +%s)"
# shellcheck disable=SC2086 # one word per target
run_bazel build "$@" //... $suites || fail "a proof failed: see $LOG."
tests="$(query 'tests(//...)')" || exit 1
if [[ -n "$tests" ]]; then
  run_bazel test "$@" //... || fail "a test failed: see $LOG."
fi
seconds=$(($(date +%s) - start))
! grep -qi 'axiom' "$LOG" || fail "the build printed an axiom: see $LOG."

processes="$(grep -E '^INFO: [0-9]+ process' "$LOG" | tail -n 1 | sed 's/^INFO: //' || true)"

cat << EOF
### Rattle proofs

| | |
|---|---|
| Result | **passed**: every proof checks, and the files of \`rattle/\` have no hole, no axiom and nothing skipped |
| Axioms in the output of the build | none. It is only the output of what was proved now, and not of what Bazel reused |
| Command | \`scripts/check_rattle.sh${*:+ $*}\` |
| Targets | ${crates% } |
| Format | every \`.rt\` as \`rattle_format\` lays it out, and $antt_read of $antt_all \`.antt\` as \`antt fmt\` does: it cannot read the others, which import modules that the compiler makes |
| Tests | $(echo ${tests:-none}) |
| Time | $(duration "$seconds") |
| Bazel | ${processes:-no process line} Bazel reuses the result of an action whose inputs did not change. |
| Rattle | commit \`$commit\` |
| Compiler | SHA-256 \`$sha256\` |
| Machine | $(nproc) threads, $(free -g | awk '/^Mem:/ {print $2}') GiB, $(uname -sr) |
EOF
