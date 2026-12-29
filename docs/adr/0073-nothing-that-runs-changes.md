# 73. Nothing that runs changes in Phase 7

**English** · [Português (Brasil)](0073-nothing-that-runs-changes.pt-BR.md) · [Español (Latinoamérica)](0073-nothing-that-runs-changes.es-419.md)

**Accepted**, on 2026-12-29 · [All decisions](README.md)

## Context

Phase 7 measures the three consumers and tells the story of the project. The two rehearsals passed, the images are public, and the audit at the end of Phase 6 found nothing in the consumers or in the servers that has to change. Any change now would need new images, new proofs or another rehearsal.

But the plan still asked for new code: one command for the nine runs, a notebook with the API of the USGS, the reading and the decoding measured apart, and an article in LaTeX. It also asked for a new PostgreSQL in each cycle.

## Options

- **Change only the scripts and the notebooks.** The programs would stay the same, but each change needs its tests and its reviews.
- **Change nothing that runs,** and take out of the plan what needs new code.

## Decision

**The second one.** Code, tests and images stay as they are in `v0.4.0`. If a review finds a defect in them, it goes to the journal and to the maintainer, and is not corrected. Only two things that are not text may change: the number of the version, in `pyproject.toml` and `uv.lock`, and the words that the checks of the texts get wrong, in `scripts/text_check.toml` and, for codespell, in `pyproject.toml`. Since 2026-12-29, the menu of the site may change too, by the maintainer's decision, so that the report and the article have a place in it. By another decision of the same day, there is one new notebook, `notebooks/measurements-phase-7.ipynb`. It only reads the raw numbers and the tables that the nine runs left, and makes the charts of the article.

**The nine runs share one PostgreSQL,** with one database and nine schemas, so that SQL can compare their rows. They also share one Kafka, with the topic filled once. `scripts/rehearse.py` does one cycle, always in the same order, and makes a new PostgreSQL each time. So a short program, outside the repository, uses its functions without changing them, and the report shows its text.

**Only the public images run,** by their digests. All of them are downloaded before the first run.

**The MCP servers are not measured again.** The report shows the results of the rehearsal of Phase 6, which passed.

**Out of the plan:** the notebook with the API of the USGS, the reading and the decoding measured apart, and LaTeX with its PDF. The article is a Markdown file.

## Consequences

- The numbers are of the same images that anyone can download.
- Only the first of the nine runs, `go_1`, has a new PostgreSQL. In both rehearsals, the first run in a new one wrote twice as much to the disk. With a new PostgreSQL in each cycle, each program would have been the first one once. The report shows the three numbers of each program, with this warning.
- If only `go_1` writes twice as much, that points to the new PostgreSQL, or to how its writes are counted, and not to the program. It does not say the cause. **Answered on 2026-12-29:** most of it is in the counting ([journal](../journal/phase-7.md#the-nine-runs)).
- The defects that Phase 6 [did not correct](../journal/phase-6.md#the-end-of-the-phase) are still there.
- Nobody checks the tables against the API of the USGS, and nobody knows how much of the time is reading and decoding. The report says both.
- Why a batch of Rattle takes longer, a [question of Phase 5](../journal/phase-5.md#questions-for-phase-7), stays with a suspicion and no measurement.
- The short program has no tests of its own in the CI. It runs first with a small load.
