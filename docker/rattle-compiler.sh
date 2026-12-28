#!/usr/bin/env bash
# Runs scripts/check_rattle.sh inside the image of the compiler, on the code that is mounted at /code.
# It works on a copy of rattle/ and scripts/, so nothing changes in the folder of whoever runs it.
# Arguments go to check_rattle.sh, such as --jobs=4.
set -euo pipefail

[[ -f /code/scripts/check_rattle.sh ]] || {
  echo "prove: mount the project at /code, with --volume \"\$PWD\":/code:ro" >&2
  exit 1
}
mkdir code
# The links of Bazel and the folder of Rattle are of the other machine.
tar -C /code --exclude='rattle/bazel-*' --exclude=rattle/local.bazelrc -c rattle scripts | tar -C code -x
echo "common --override_module=rattle=/rattle/rattle" > code/rattle/local.bazelrc
exec code/scripts/check_rattle.sh "$@"
