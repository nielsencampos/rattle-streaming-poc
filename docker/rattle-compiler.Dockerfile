# The compiler of Rattle with all that scripts/check_rattle.sh needs, so that anyone can repeat our
# proofs (ADR 63). Our code is not in it: it comes in when it runs. scripts/build_compiler_image.sh
# builds it, and README.md says how to use it.

# Rattle, at the commit of check_rattle.sh, without the big folders that no proof reads. Git still says
# if one of its files changed.
FROM rust:1.100.1-slim-trixie@sha256:ad7ede69a91f2774ba938f9beeb7971568f056854f269b7be7b27cfb4d72062e AS source
SHELL ["/bin/bash", "-euo", "pipefail", "-c"]
# The packages of the day of the image, since the usual address drops the old versions.
RUN sed -i 's|^URIs: http://deb.debian.org/\(.*\)$|URIs: http://snapshot.debian.org/archive/\1/20261218T000000Z|' \
      /etc/apt/sources.list.d/debian.sources \
  && apt-get -o Acquire::Check-Valid-Until=false update \
  && apt-get install -y --no-install-recommends git=1:2.47.3-0+deb13u1
ARG RATTLE_REVISION
RUN git init -q /rattle && cd /rattle \
  && git config core.logAllRefUpdates false \
  && git remote add origin https://github.com/anthropics/rattle.git \
  && git sparse-checkout set --no-cone '/*' '!/antt/mathlib/' '!/antt/fixtures/' '!/antt/docs/' \
    '!/antt/bench/' '!/antt/editors/' '!/rattle/examples/' '!/rattle/docs/' \
  && git fetch -q --depth 1 --filter=blob:none origin "${RATTLE_REVISION:?use scripts/build_compiler_image.sh}" \
  && git -c advice.detachedHead=false checkout -q FETCH_HEAD

# antt again, only to check the layout of .antt files: Cargo writes in it the folder where it was made,
# and here that is nobody's. The commands are the ones of build_antt, of Rattle, with --locked. The lock
# file changes only in the allocator, which Rattle replaces, and require_same_crates checks that.
FROM source AS antt
WORKDIR /rattle/rattle
RUN cd ../antt && rustup toolchain install && rustup target add x86_64-unknown-linux-musl
RUN source bootstrap/steps.sh \
  && lock="$PWD/build/cargo/antt/Cargo.lock" \
  && install -D -m 644 ../antt/Cargo.lock "$lock" \
  && options=(--config "resolver.lockfile-path='$lock'" \
    --config "patch.crates-io.mimalloc.path='$PWD/bootstrap/image/for-antt'") \
  && env -C ../antt cargo fetch "${options[@]}" \
  && require_same_crates "$lock" \
  && env -C ../antt cargo build --locked --release --package antt --target "$musl" "${options[@]}" \
  && install -D "build/cargo/$musl/release/antt" /made/antt
# The licenses of the compiler, of antt, and of the crates and the libraries inside both. The script of
# Rattle asks crates.io for each crate again, with no lock file, and serde_core 1.0.229 was withdrawn
# from there after that commit. So this copy of it takes first what the lock file already brought.
RUN sed -i -e 's|^  echo "$1 = { version = .*|  manifest=$(find "$CARGO_HOME/registry/src" -path "*/$1-$2/Cargo.toml")\n  [ "$manifest" ] \|\| {\n&|' \
    -e 's|^    grep -o "\[^\\"\]\*/$1-$2/Cargo.toml")$|&\n  }|' bootstrap/notices.sh \
  && bootstrap/notices.sh && mv build/notices /made/notices

FROM debian:trixie-20261218-slim@sha256:faa19aad47c2bab02ff384beff2e98af8a452d6a089015a639b502e123d48979
SHELL ["/bin/bash", "-euo", "pipefail", "-c"]
RUN sed -i 's|^URIs: http://deb.debian.org/\(.*\)$|URIs: http://snapshot.debian.org/archive/\1/20261218T000000Z|' \
      /etc/apt/sources.list.d/debian.sources \
  && apt-get -o Acquire::Check-Valid-Until=false update \
  && apt-get install -y --no-install-recommends ca-certificates=20250419+deb13u1 g++=4:14.2.0-1 \
    git=1:2.47.3-0+deb13u1 procps=2:4.0.4-9 python3=3.13.5-1 \
  && rm -rf /var/lib/apt/lists/* /var/log/apt /var/log/dpkg.log \
  && useradd --create-home prover \
  && git config --system safe.directory /rattle
ADD --checksum=sha256:7f775b54bbec487efaf0f49ccda1d2ed02cd34f582edfdd6aeeec76e39ef585c --chmod=755 \
  https://github.com/bazelbuild/bazel/releases/download/9.3.1/bazel-9.3.1-linux-x86_64 /usr/local/bin/bazel
RUN mkdir /usr/share/doc/bazel \
  && bazel --output_user_root=/tmp/bazel license > /usr/share/doc/bazel/copyright 2> /dev/null \
  && rm -rf /tmp/bazel
COPY --from=source /rattle /rattle
COPY --from=antt /made/notices /usr/share/doc/rattle
COPY --from=antt /made/antt /rattle/rattle/build/cargo/release/antt
COPY docker/build/rattle /rattle/rattle/build/rattle
COPY docker/rattle-compiler.sh /usr/local/bin/prove
ARG REVISION RATTLE_REVISION COMPILER_SHA256
RUN echo "${COMPILER_SHA256:?use scripts/build_compiler_image.sh}  /rattle/rattle/build/rattle" | sha256sum --check
LABEL org.opencontainers.image.revision="${REVISION:?use scripts/build_compiler_image.sh}" \
  tremor.rattle.revision="${RATTLE_REVISION:?use scripts/build_compiler_image.sh}" \
  tremor.compiler.sha256="$COMPILER_SHA256"
USER prover
WORKDIR /home/prover
ENTRYPOINT ["prove"]
