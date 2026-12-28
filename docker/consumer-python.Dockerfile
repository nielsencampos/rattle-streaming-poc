# The consumer in Python, for docker/docker-compose.yml. From the root of the repository:
#
#   docker build --file docker/consumer-python.Dockerfile --tag tremor-consumer-python:phase-5 python
#
# The settings come in environment variables when it starts (docs/consumer.md). None is here, and
# the password least of all (ADR 44). Not Alpine: `confluent-kafka` has no wheel for its libc.

FROM astral/uv:0.14.0@sha256:63f073253f2826c7776cfd6072c08003422c4ada0ed87c7edc734ad2358f2c7f AS uv

# Where the packages are put together. Nothing else of it goes to the image.
FROM python:3.15.3-slim-trixie@sha256:0f67aa500f18586fe4e9bb124c4431661e28e5254fddab76027fc8b8fc751b8a AS packages
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
# Exactly what uv.lock says, with no development tools. The code is only copied, below: to install it
# would bring a build tool that uv.lock does not cover.
RUN uv sync --locked --no-dev --no-install-project --no-cache --no-python-downloads --compile-bytecode

FROM python:3.15.3-slim-trixie@sha256:0f67aa500f18586fe4e9bb124c4431661e28e5254fddab76027fc8b8fc751b8a
WORKDIR /app
COPY --from=packages /app/.venv .venv
# The consumer uses the message and the settings of the producer.
COPY src/tremor_consumer src/tremor_consumer
COPY src/tremor_producer src/tremor_producer
ENV PATH=/app/.venv/bin:$PATH PYTHONPATH=/app/src PYTHONDONTWRITEBYTECODE=1
USER nobody
# With no shell and no uv in front of it, SIGTERM goes straight to the program.
ENTRYPOINT ["python", "-m", "tremor_consumer.main"]
