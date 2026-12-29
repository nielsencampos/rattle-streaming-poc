# Journal of Phase 7: delivery

**English** · [Português (Brasil)](phase-7.pt-BR.md) · [Español (Latinoamérica)](phase-7.es-419.md)

What was tried, what got stuck and how it was solved. The site came early, to let people read the journal while the work went on, and some notes for the final report were kept here, while they were fresh. The phase itself [started](#the-start-of-the-phase) on 2026-12-29.

## The site

2026-12-23. The work is done by an AI assistant.

**What was tried.** The site of Dummy User Manager, with only what fits here, and then the newest version of each package. The texts stay where they are, and a script makes the pages ([decision 9](../adr/0009-a-site-made-from-the-texts-where-they-are.md)).

**What worked at once.** The first build had every page and drew all 18 diagrams, with no change in any text.

**What got stuck, and how it was solved.**

- **A black outline on a dark page.** The snake lost its shape, and the lines of its rattle disappeared. On the dark theme it now has a thin white line around it.
- **Two rules that did not fit together.** The check of the site had to be in `scripts/`, and nothing in `python/` could change. But the tests, their coverage and the list of packages are in `python/`. The maintainer chose a small exception, for the tools only.
- **The coverage missed lines that had run.** Playwright switches between tasks in its own way (greenlets), and the tool that counts the lines lost track. One setting tells it about them.
- **Six security alerts.** All came from `domutils`, which one package still asks for in an old version. Forcing a newer `css-select`, which uses the fixed one, took them to zero.

**What is different from Dummy User Manager.** The menu has the journal near the top, a page with no place of its own goes to "More", and the warnings of GitHub become boxes. The site goes online at each merge, and not at each version.

## Notes for the final report

2026-12-24, in the middle of Phase 3. They are written by the AI assistant that plans and reviews, from a talk with the maintainer. The conclusions will be the maintainer's own.

**"Would vibe coding do this project?"** The maintainer asked if someone who does not know Kafka or PostgreSQL could just tell an AI to do it, and where they were making a difference. The assistant's answer: it would probably give something that runs, but not this project. Nobody tried the other way, so this is an opinion, and not a result.

What the maintainer changed in the middle of the work:

| What they said | What it changed |
|---|---|
| Not everything in one session | One session does the work and another reviews it |
| Nobody should have to write `while true` | The whole shape of the Kafka library |
| Save by time or by size | It replaced the assistant's idea, and showed the trap of `min_bytes` ([decision 19](../adr/0019-checkpoints-that-kafka-waits-for.md)) |
| Explain what each function takes and gives | The Rattle code can be checked by someone who does not read proofs |
| I want to compare when the data arrived | The time of arrival was missing from the tables, and could not be recovered later |

What they did not change: the small technical choices, such as error codes, `poll` and SIGPIPE. They approved what the assistant recommended, and the result would be almost the same without them.

**"So far, the AI can be trusted."** That is the maintainer's verdict, for now. The assistant adds a condition: with checking. In Phase 3 alone, the AI wrote these with the same confidence as everything else:

- A rule that would stop a healthy client on the day that someone set a quota.
- A first contract that let records disappear in silence.
- Two tests that passed without testing anything.
- A journal that said "a few lines" of a proof with 52. The review read it and let it pass.

**What each layer caught, in pull request 3 of Phase 3:**

| Layer | What it caught |
|---|---|
| The proof | 46 bugs planted on purpose: 37 by the session that wrote the code, and 9 by the one that reviewed it |
| Cheating on the specification | A client that sends forever and never returns was accepted |
| Breaking the tests on purpose | Two tests that were worth nothing |
| The CI | A script with no test of its own |
| A busy machine | A test that measured the wrong thing |
| Linux giving wrong answers, with `strace` | Nothing this time |

The proof says that the code does what is written. Someone still had to notice what was not written.

**Why Kafka and PostgreSQL.** The maintainer sees four common ways to move data in a system: streaming, a database, an API, and files or batches. This project tests two of them, and says nothing about the others. An API over HTTP would be a weak test of Rattle. A sentence for the report, which the maintainer asked to keep: "We chose the two cases where a silent mistake costs the most."

**Were the slow tests worth it?** In pull request 6 of Phase 3, the tests in the CI went to almost 5 minutes, because they start real brokers of Kafka and take them down. The assistant had planned to question that time. Then the slowest case failed, and led to a defect in a place that nobody was testing: after a clean stop of Kafka, the project's own producer could go silent until somebody restarted it ([journal](phase-3.md)). The maintainer asked if the assistant was convinced now. It was, for three reasons:

- **Repeating is also testing.** The defect depends on a race. The 14 cases passed on two machines, and the CI passed four times in a row, with the defect there all along.
- **A failure with no known cause is not a "flaky test".** The first explanation was wrong, and both sessions had accepted it. The journal said that the cause was not known, so the second failure was looked into, and not only run again.
- **A proof and a test catch different things.** The proofs cover the code in Rattle. This defect was in a library in C, used by the producer, which has no proof.

The time still needs a limit. Five minutes for each pull request is fine. Twenty would make people skip it.

**"Proved that it works, and not that it can't fail."** The maintainer said it at the end of Phase 3, when the client had read from a real Kafka that was stopped, killed and limited. The report has to keep both halves. The proofs cover what their specifications say, the tests cover what they tried, and decision 22 describes a case where the client loses records with no warning.

**Still to come,** and able to change the verdict: the login of PostgreSQL, and a consumer that runs for days.

## The thanks, a draft

The maintainer chose who to thank, and asked the assistant for the words. They can change until the report is out, and what it says about him is checked again before that.

> To Sérgio Sacani, editor of Space Today, geophysicist, teacher and one of the great science communicators of Brazil.
>
> This project reads earthquakes: the Earth moves, somebody measures it, and the number crosses the world until it reaches a table. Those who taught me to look at this kind of data with curiosity were people like him, who talks about volcanoes on Mars, black holes and artificial intelligence as if we were chatting at the kitchen table.
>
> I have twice started the graduate course in astronomy with Sérgio Sacani himself, and have not finished it yet. But the curiosity stayed, and a part of it is here.
>
> And to the [U.S. Geological Survey](https://www.usgs.gov/) (USGS), the institution that made it possible for me to test Kafka. It measures the earthquakes of the whole world and leaves the numbers open to anyone, also to a laboratory like this one.

## The start of the phase

2026-12-29, on the mini PC. The work is done by an AI assistant, with the maintainer. Before any change, it read the plan, the decisions and the journals, and looked at the real state: nothing open on GitHub, the CI green, and no image, container or volume left in Docker. The six public images, of the three consumers and the three servers, are in the registry.

**What the maintainer decided:**

- **Nothing that runs changes.** Code, tests and images are frozen ([decision 73](../adr/0073-nothing-that-runs-changes.md)).
- **One PostgreSQL, with one database and nine schemas,** so that the runs can be compared.
- **The MCP servers are not measured again.** The report shows the results of the rehearsal of Phase 6.
- **The article is a Markdown file.** It is updated and reviewed in English, and translated only after that.
- **Both reviews on each pull request,** and not only the audit at the end.
- **The last version is `v0.5.0`,** `Yes, it was myyyyyyy waaaaaaay!`.

**Where the plan and the freeze did not fit.** The plan asked for one command for the nine runs, a notebook with the API of the USGS, the reading and the decoding measured apart, and an article in LaTeX. All of them are new code, so they left the plan. The nine runs stay, with a short program outside the repository.

**What the assistant had proposed, and the maintainer changed.** It had followed the plan, with a new PostgreSQL in each cycle and three databases at the end. The maintainer asked for one, to compare. What is lost is that each program would be the first one once in a new PostgreSQL. Now only `go_1` is.

**The thanks, corrected.** Until this day, the draft above said that the maintainer had tried twice to take the course in astronomy. They started it twice, and did not finish it. The draft says so now.

**Not checked yet:** the short program of the nine runs is not written, and nothing was proved again, since `rattle/` did not change.

## What the reviews found

2026-12-29. `ponytail-review` and `ponytail-audit` read the project before the first pull request of the phase. They found no lost data and no secret in sight. The texts were corrected. What is in the code is only written here, since it is frozen.

**The bytes written to disk were counted three times.** The disk of the mini PC has three layers: LVM, the encryption and the disk itself. Linux counts each write in each one, and `scripts/rehearse.py` adds them all. In the raw numbers of the six runs, more than 99 in 100 values divide exactly by 3. So PostgreSQL wrote about 8.0, 3.7 and 3.8 GB in Phase 5, in the order Go, Python and Rattle, and about 7.8, 3.8 and 3.8 GB in Phase 6, in the order Rattle, Python and Go. The first to run still wrote twice as much. The raw files and the notebooks keep the old numbers, and nobody edits them.

**A new suspicion about that double, not tested:** the later runs may write as much, and Linux may count a part of it outside the container, since PostgreSQL starts again before each run. The nine runs will also keep the bytes that the whole disk wrote, to tell one thing from the other. PostgreSQL also starts again before the first run, so this alone does not explain it.

**What the short program has to do,** since `rehearse.py` only does it when it runs alone: keep Kafka away from the processors of the consumer, leave PostgreSQL there at the end, take the containers away after a SIGTERM, and refuse a folder that already has results. It also has to give each run its own schema name, since `rehearse.py` always uses `_1`, and to count each write to the disk only once.

## The nine runs

2026-12-29, on the mini PC. The assistant wrote the short program, tried it with a small load, and started it. The maintainer followed the runs on the screen. The [final report](../poc-report.md) has all the numbers.

**What it shows.** The three left the same tables in the nine runs, with nothing lost or repeated. On average, Go took 18 min 10 s, Python 18 min 34 s and Rattle 19 min 36 s. The order of the runs did not matter.

**The question of the double, answered in part.** Docker says again that the first run wrote twice as much. The disk itself says that all of them wrote almost the same, from 7.3 to 8.4 GB. So most of the double was in the counting. Why Docker does not see the rest is not known.

**The ideas that fell.** Each one came from the maintainer or from the assistant, looking at the runs, and the numbers did not agree:

- **Go and Python were tied.** With the three cycles, Go was always ahead.
- **Go has no slow batches at the start.** The maintainer saw them in `go_3`.
- **The automatic cleaning of PostgreSQL makes those slow batches.** It also ran in the runs that did not have them.
- **The start is faster because of the cache.** The refused records explain it better: 67% of them are in the first fifth of the catalog. Nobody tested it apart.

**Mistakes of the assistant.** It said that the tables of one run take about 1 GB, and they take 1.77 GB with the indexes. It counted 250 events a day, from the feed of a single day, and the catalog has about 385 for each day of 2026. Both were corrected before the report. Decisions [29](../adr/0029-one-command-per-row-in-groups.md), [40](../adr/0040-a-large-response-is-saved-in-parts.md) and [62](../adr/0062-general-plans-for-the-consumers.md) keep the 250 of the day when they were taken, and 385 would not change them.

**What the reviews of the report found.** `ponytail-review` did all the sums again from the raw files, and `ponytail-audit` compared the report with the rest of the project. No new defect in the code. But some sentences said more than the numbers: that one run of each is enough to see the 8%, that the decimals were the only suspect of the slower saving, when the consumer in Rattle itself also works more there, and that almost all the refused records are at the start. The report now says what is known.

**What the maintainer decided after reading the list.** The plan no longer says that the report is to come, nor that the first run wrote twice as much. And the report has its own place in the menu of the site, and not in "More". It is an exception to the freeze ([decision 73](../adr/0073-nothing-that-runs-changes.md)), only for the menu.

**Not checked:** how much of the slower saving of Rattle comes from PostgreSQL and how much from the consumer, the reading and the decoding by themselves, and why Rattle uses less network. The first two need new code, which is frozen.

## The article and the end of the project

2026-12-29. The phase, and with it the project, ends here. What the plan asked for, and where it is:

| Asked | Delivered |
|---|---|
| The three consumers measured side by side | [Nine runs](#the-nine-runs), with the same tables in all of them |
| A report | [The final report](../poc-report.md) |
| An article | [The article](../poc-article.md), in the three languages |
| READMEs and the site | They say that the project is complete, and lead to the article |
| A final review of the data catalog | [Nothing to change](../data-model.md): no table or column is different since Phase 6, and the tests compare each one with its text |
| Release notes | For the maintainer, who publishes `v0.5.0` |

**Who wrote what in the article.** The abstract, sections 1, 2 and 7, and the "Plot twist!" are the maintainer's. The assistant wrote the rest, and read those parts again only to see whether everything connected. It found seven sentences to correct or to complete, and the maintainer accepted them all. Another assistant read the draft too, and three more changes came from it.

**One more exception to the freeze.** The maintainer asked for a [notebook](../../notebooks/measurements-phase-7.ipynb) of the nine runs, more complete than the ones of the rehearsals. It only reads. It makes the tables and the charts again from the raw numbers, and the averages are the ones of the report. It also compares the nine tables outside PostgreSQL, with a number for each row, and looks for each offset of the topic. [Decision 73](../adr/0073-nothing-that-runs-changes.md) says so.

**Small differences between the notebook and the report.** For the network, the notebook gives 1 to 2 bytes less for each record in some runs, since it starts and ends the count at other readings.

**What the reviews of this change found.** The maintainer asked for both only over what was delivered here, and not over the whole project again. `ponytail-review` did the sums again from the raw files, and drew the same charts, byte by byte. The averages were right, and some sentences were not. The catalog starts in 1568, and not in 1728, which is the oldest event that was saved: the journal of Phase 5 had the same mistake, and is corrected. The time to repeat the proofs was from before Phase 6. The client with no brokers was seen with a fake Kafka, and the text did not say so. `ponytail-audit` compared the translations, and found places where "tested" or "proved" had changed.

**Left as it is, with the code frozen:**

- What Phase 6 [did not correct](phase-6.md#the-end-of-the-phase), and the bytes that `rehearse.py` counts three times.
- GitHub warns of a flaw in Pillow, a library that Matplotlib brings for the notebooks: a division in its `ImageMath` may end the program. There was no corrected version on this day. No program or image has Pillow, and nothing here uses `ImageMath`.

**Not checked:** nothing was proved again in this phase, since `rattle/` did not change. The estimate of the price in the article was not tried on AWS.
