# Journal of Phase 1: infrastructure and producer

**English** · [Português (Brasil)](phase-1.pt-BR.md) · [Español (Latinoamérica)](phase-1.es-419.md)

What was tried, what got stuck, how it was solved and how long it took. The work is done by an AI assistant, so the times are its own, on a cloud machine.

## Pull request 1: the base

2026-12-23. About 7 minutes from the approval to the pull request.

**What was tried.** The text checks of Dummy User Manager, first as they were, on the docs that already existed. Then the same checks adapted, the check of the docs, the Python project, the CI and the two review skills.

**What got stuck, and how it was solved.**

- **Correct texts were refused.** With no change, the scripts found 176 problems in 29 docs. All were technical terms, names or false alarms, so no existing text had to change. The terms are now in `scripts/text_check.toml`.
- **A drawing was read as prose.** The tree of folders in the plan gave 17 warnings about spaces. Dummy User Manager checks its `text` blocks because one of them is a prompt. Here none is, so every code block is skipped.
- **The article before a piece of code.** English chooses it by the sound of the next word, and LanguageTool cannot tell how code sounds. The script skips that rule only when code comes right after it.
- **The plan was only in English.** The maintainer chose to translate it. The three versions have the same SQL, and nothing stopped one of them from getting old. So the check of the docs now also compares the code, not only the headings and tables.
- **Three blind spots.** codespell skips hidden folders by default, so it did not read `.github/` nor `.claude/`. The check of the docs lost its place after a block of code in a language such as `c++`. It also accepted a broken link that had a title. All were found in the review, and the last two have tests.

**What is different from Dummy User Manager.** mypy in place of Pyright, as the plan asks. No pre-commit, since the CI runs the same checks. A rule of Ruff refuses a file, class or function with no docstring.

## Pull request 2: Docker, the database and the data catalog

2026-12-23. About 10 minutes from the start to the pull request.

**What was tried.** The SQL of the plan, as it was, on PostgreSQL 19. Then Kafka and PostgreSQL in Docker Compose, the migrations, the three users, and the data catalog with its tests. The tests start the same Compose file that everybody uses, on free ports.

**What worked at once.** The plan had tested its SQL only on PostgreSQL 16. Version 19 needed no change. The digests of both images are the ones on Docker Hub.

**What got stuck, and how it was solved.**

- **Kafka announces its own address.** A client goes on to the address that Kafka gives, so the port has to be the same inside and outside the container. The tests need another port, so one variable changes all of them.
- **PostgreSQL trusts whoever is inside the container**, by default. An option of the first start now asks for a password there too.
- **A first start that fails leaves half a database.** The image does not try the users again. The README says how to start from nothing.
- **A test that could not fail.** Five changes made on purpose in the pages were noticed, and one was not: a column that says "No" with a note after it. The test was fixed.

**A choice to know about.** Alembic keeps a table of its own, `alembic_version`. It has comments and a place in the catalog too, so the rule that everything is described has no exception.

## Pull request 3: the message and the producer

2026-12-23. About 13 minutes from the start to the pull request.

**What was tried.** The message format, with an encoder and a decoder in Python, the examples that Rattle will also use, and the producer. Then a run with the real feeds and the real Kafka.

**What worked at once.** The 10,835 events of the past month all fit the format, with 110 bytes each on average. The first real run published 1,812 earthquakes in 1.3 seconds, and the second one had no error. The USGS answers 304 when nothing changed.

**What got stuck, and how it was solved.**

- **A feed that did not change could hide a failure.** If Kafka was down and the USGS then answered "not changed", the events would wait for the next change. So the producer says which version it has only when Kafka confirmed all of it.
- **A message that is late is not lost.** After 30 seconds with no answer, the library still tries. Sending the same event again would repeat it, so the producer also remembers what is on its way.
- **Kafka down filled the log.** There was one line for each message, almost 2,000 each time. Now there is one line for each kind of error, with the count.
- **An encoder cannot check itself.** The bytes of the examples come from another small program, which shares no code with the encoder. Both agreed.
- **Reading numbers as floats broke no test.** The audit at the end of the phase changed the code on purpose to find that out. Now one test has a number that tells the two apart.
- **The name "localhost" has two addresses on many machines.** Kafka listens only on 127.0.0.1, and the CI also tried the IPv6 one, which refused. The producer tries again by itself, but `show-messages` gave up. A simulation here failed 9 times in 20. Now both use only IPv4.

**Real events in the tests.** Six of them, from the feed of the past month: no magnitude, no place, negative magnitude, negative depth, two ids with text outside ASCII, and a common one.
