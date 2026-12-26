#!/usr/bin/env bash
# Checks the Go: the format, the code, its rules, and the tests with the race detector, under 95% of
# coverage it fails. It needs Docker, and uv for the migrations. The CI runs it too.
#
#   scripts/check_go.sh
set -euo pipefail
cd "$(dirname "$0")/../go"

coverage="$(mktemp)"
trap 'rm -f "$coverage"' EXIT

unformatted="$(gofmt -l .)"
if [ -n "$unformatted" ]; then
  echo "Not in the format of gofmt: $unformatted"
  exit 1
fi

# The lint compiles a program of its own, so it runs beside the tests.
(go vet ./... && go run honnef.co/go/tools/cmd/staticcheck@v0.8.2 ./...) &
lint=$!
failed=0
# -count=1: Go would give the last result again when only testdata/ changed, since it is not in go/.
# -parallel: most of the time is waiting for containers, and Go would run one test for each core.
go test -count=1 -parallel 16 -race -coverpkg=./... -coverprofile="$coverage" ./... || failed=1
wait "$lint" || failed=1
[ "$failed" = 0 ]

go tool cover -func="$coverage" | awk '
  $NF != "100.0%"
  /^total:/ { exit ($NF + 0 < 95) }'
