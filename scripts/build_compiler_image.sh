#!/usr/bin/env bash
# Builds the image with the compiler of Rattle, which repeats our proofs (ADR 63). It publishes nothing.
#
# It fails if something is not committed, if there is no compiler, or if the compiler is not the one that
# is pinned in check_rattle.sh. Arguments go to `docker build`.
#
#   scripts/build_compiler_image.sh
#
# Needs rattle/local.bazelrc, as rattle/MODULE.bazel says, Docker and the internet.
set -euo pipefail

cd "$(dirname "$0")/.."
[[ -z "$(git status --porcelain)" ]] || {
  echo "build_compiler_image: something is not committed, and the label has the commit." >&2
  exit 1
}
pins="$(grep -E '^(COMMIT|COMPILER_SHA256)=[0-9a-f]+$' scripts/check_rattle.sh)"
eval "$pins"
folder="$(sed -n 's/.*--override_module=rattle=\([^ ]*\).*/\1/p' rattle/local.bazelrc | head -n 1)"

# The Dockerfile compares its SHA-256.
install -D -m 755 "$folder/build/rattle" docker/build/rattle
docker build --file docker/rattle-compiler.Dockerfile \
  --tag "ghcr.io/nielsencampos/tremor-rattle-compiler:${COMMIT:0:7}" \
  --build-arg REVISION="$(git rev-parse HEAD)" \
  --build-arg RATTLE_REVISION="$COMMIT" \
  --build-arg COMPILER_SHA256="$COMPILER_SHA256" \
  "$@" .
