#!/usr/bin/env bash
# Builds the image of the consumer in Rattle, with the program that is already compiled and proved, and
# writes in it where it comes from.
#
# It fails if something is not committed, if the compiler or Rattle is not the one that is pinned in
# check_rattle.sh, or if the program is missing or is not the one of the files that are here. Arguments
# go to Docker Compose, before `build`: the tests give the image another name with them.
#
#   scripts/build_rattle_image.sh
#
# Needs what check_rattle.sh needs, and Docker.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SERVICE=consume-rattle

# Prints a message to standard error and stops.
#
# Args:
#     $*: The message.
#
# Raises:
#     Code 1, always.
fail() {
  echo "build_rattle_image: $*" >&2
  exit 1
}

cd "$ROOT"
changed="$(git status --porcelain)"
[[ -z "$changed" ]] || fail "these are not committed, so no commit says what is in the image: $changed"

# COMMIT and COMPILER_SHA256, as check_rattle.sh has them.
pins="$(grep -E '^(COMMIT|COMPILER_SHA256)=[0-9a-f]+$' scripts/check_rattle.sh)"
eval "$pins"
folder="$(sed -n 's/.*--override_module=rattle=\([^ ]*\).*/\1/p' rattle/local.bazelrc | head -n 1)"
compiler="$(sha256sum "$folder/build/rattle" | cut -d ' ' -f 1)"
[[ "$compiler" == "$COMPILER_SHA256" ]] || fail "the compiler is not the one of check_rattle.sh."
rattle="$(git -C "$folder" rev-parse HEAD)"
[[ "$rattle" == "$COMMIT" ]] || fail "Rattle is not at the commit of check_rattle.sh."
[[ -z "$(git -C "$folder/.." status --porcelain --untracked-files=no)" ]] || fail "Rattle has changed files."

(cd rattle && bazel build --check_up_to_date //consumer/program:consume > /dev/null 2>&1) ||
  fail "the program is missing or old: run scripts/check_rattle.sh first."

# Docker does not follow the link bazel-bin, which goes out of the project.
install -D -m 755 rattle/bazel-bin/consumer/program/consume docker/build/consume
# The licenses of the library of Rattle, and of the code of others in it, have to go with the program.
rm -rf docker/build/licenses
mkdir docker/build/licenses
git -C "$folder" ls-files LICENSE NOTICE library |
  grep -E '(^|/)((UN)?LICENSE|NOTICE|COPYING|COPYRIGHT|AUTHORS)[^/]*$' |
  tar -C "$folder" -c -T - | tar -C docker/build/licenses -x
# To build needs no password, and .env.example has what Compose asks for.
docker compose --env-file .env.example -f docker/docker-compose.yml "$@" build \
  --build-arg REVISION="$(git rev-parse HEAD)" \
  --build-arg RATTLE_REVISION="$rattle" \
  --build-arg COMPILER_SHA256="$compiler" \
  --build-arg PROGRAM_SHA256="$(sha256sum docker/build/consume | cut -d ' ' -f 1)" \
  "$SERVICE"
