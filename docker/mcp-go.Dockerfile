# The MCP server in Go. docker-compose.yml builds it, from the root of the project, and the file
# .dockerignore beside this one says what comes in. docs/mcp.md says how an assistant starts it.

# The version of go/go.mod.
FROM golang:1.27.5-alpine3.25@sha256:8a75a689dd0c842764e6df05ff6d8a06fd2c2824f3668352f747bef28e6b39fa AS build
WORKDIR /go/src/mcp-server
COPY go/go.mod go/go.sum ./
RUN go mod download
COPY go/cmd cmd
COPY go/internal internal
RUN CGO_ENABLED=0 go build -o /mcp-server ./cmd/mcp-server
# The licenses of Go and of each module that is inside the program, which have to go with it.
RUN set -o pipefail; mkdir /licenses \
  && { go env GOROOT; go list -deps -f '{{with .Module}}{{if not .Main}}{{.Dir}}{{end}}{{end}}' ./cmd/mcp-server; } \
  | grep . | sort -u | while read -r folder; do \
    find "$folder" \( -name 'LICENSE*' -o -name PATENTS \) -not -path '*/cmd/*' -not -path '*/testdata/*'; done \
  | tar -c -T - | tar -x -C /licenses

# Only the program and the licenses: no shell, and a user with no name and no rights.
FROM scratch
COPY --from=build /licenses /licenses
COPY --from=build /mcp-server /mcp-server
USER 65532:65532
ENTRYPOINT ["/mcp-server"]
