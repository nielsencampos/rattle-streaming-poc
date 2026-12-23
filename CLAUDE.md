# CLAUDE.md

Rules for AI assistants, and people, who work on this project. Read [docs/plan-1.0.md](docs/plan-1.0.md) and the [decisions](docs/adr/README.md) first: they say what to build and why. To start a session, paste [docs/session-prompt.md](docs/session-prompt.md).

## Rules

- Nothing goes straight to `main`. One branch and one small pull request per change. Only the maintainer approves merges and tags.
- Code, commits, pull requests and docs in English. Every doc, except this one, also in pt-BR and es-419, in the same commit.
- A docstring in every file, class and function. Short functions.
- Never `latest`: images by tag and digest, packages by exact version, actions by commit SHA, runners by version.
- No secret, no private email and no name of an AI model in files, commits or pull requests. Passwords live only in `.env`.
- Never build SQL from strings.
- A new table, view or column needs its `COMMENT ON` and its place in `docs/data-model.md`, in the three languages. Tests compare them.
- The message changes in four places at once: `message.py`, `testdata/message-v1.json`, `docs/message-format.md` and the Rattle code.
- A migration that is on `main` never changes: write a new one.
- `docs/plan-1.0.md` changes only in the maintainer's planning session. Its translations follow it.
- Before a pull request: the ADRs, the journal of the phase and `docs/architecture.md`, then `/ponytail-review`. At the end of a phase, `/ponytail-audit`. They only report.
- Add to `scripts/text_check.toml` only what LanguageTool gets wrong, never a real error.
- A new CI job goes in the `needs` of `ci-ok`.

## Commands

In `python/`, with [uv](https://docs.astral.sh/uv/):

```bash
uv sync                                                          # install, exactly as in uv.lock
uv run ruff check --config pyproject.toml . ../scripts           # lint (add --fix to correct)
uv run ruff format --config pyproject.toml . ../scripts          # format (CI adds --check)
uv run mypy                                                      # types, strict
uv run pytest --cov                                              # tests, needs Docker, fails under 95%
uv run codespell --toml pyproject.toml ..                        # spelling of everything in English
uv run python ../scripts/check_docs.py                           # links and equal structure
uv run --env-file ../.env alembic upgrade head                   # the tables, on the local PostgreSQL
uv run --env-file ../.env produce --once                         # read the feeds and publish, once
uv run --env-file ../.env show-messages --last 5                 # what is in the topic
../scripts/languagetool.sh --background                          # needs Java 17+, downloads once
uv run python ../scripts/check_text.py                           # grammar in the three languages
```

In `rattle/`, on the machine that has the compiler ([`MODULE.bazel`](rattle/MODULE.bazel) says how to point to it):

```bash
bazel run //here:here.dev                               # what is left to prove, in seconds, with no verdict
bazel build //here                                      # the verdict: only this one counts
python3 ../scripts/check_here.py bazel-bin/here/here    # the proved program against a real network
```

The skills `rattle` and `antt` come from Rattle's repository, unchanged, under Apache 2.0.
