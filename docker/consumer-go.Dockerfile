# The consumer in Go. docker-compose.yml builds it, from the folder go/ and nothing else, so .env and
# .git never come in. docs/consumer.md says how to start it.

# The version of go/go.mod.
FROM golang:1.27.5-alpine3.25@sha256:8a75a689dd0c842764e6df05ff6d8a06fd2c2824f3668352f747bef28e6b39fa AS build
WORKDIR /go/src/consumer
COPY go.mod go.sum ./
RUN go mod download
COPY cmd cmd
COPY internal internal
RUN CGO_ENABLED=0 go build -o /consume ./cmd/consume

# Only the program: no shell, no other file, and a user with no name and no rights.
FROM scratch
COPY --from=build /consume /consume
USER 65532:65532
ENTRYPOINT ["/consume"]
