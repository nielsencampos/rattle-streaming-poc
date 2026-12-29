# The MCP server in Rattle, with the program that was proved outside GitHub (ADR 8). Nothing is compiled
# here. Only scripts/build_rattle_image.sh builds it: it puts the program in docker/build/, and says
# where it comes from. docs/mcp.md says how an assistant starts it.

FROM scratch
ARG REVISION RATTLE_REVISION COMPILER_SHA256 PROGRAM_SHA256
# The output of the proofs is in the pull request of the last label. A new one, if rattle/ changes.
LABEL org.opencontainers.image.revision="${REVISION:?use scripts/build_rattle_image.sh}" \
  tremor.rattle.revision="${RATTLE_REVISION:?use scripts/build_rattle_image.sh}" \
  tremor.compiler.sha256="${COMPILER_SHA256:?use scripts/build_rattle_image.sh}" \
  tremor.program.sha256="${PROGRAM_SHA256:?use scripts/build_rattle_image.sh}" \
  tremor.proofs="https://github.com/nielsencampos/rattle-streaming-poc/pull/168"
# The licenses of the library of Rattle, which is inside the program.
COPY docker/build/licenses /licenses
COPY docker/build/mcp_server /mcp-server
USER 65532:65532
ENTRYPOINT ["/mcp-server"]
