# 13. Two feeds: the day and the week

**English** · [Português (Brasil)](0013-two-feeds-the-day-and-the-week.pt-BR.md) · [Español (Latinoamérica)](0013-two-feeds-the-day-and-the-week.es-419.md)

**Accepted**, on 2026-12-23 · [All decisions](README.md)

## Context

The USGS publishes an earthquake in minutes, and changes it for days. In the 30 days before 2026-12-23, the last change came more than 1 hour after the event in 76.7% of them, more than 24 hours in 53.0%, and more than 7 days in 20.0%.

## Options

- **Only the past hour, or the past day.** Small and quick. Most of the later changes would be lost.
- **The past month, each minute.** It loses less, and downloads the same 10,000 events all the time.
- **The search API,** which can ask only for what changed. One more format of questions, with limits of its own.
- **The past day each minute, and the past week each hour.**

## Decision

`all_day` each 60 seconds and `all_week` each hour. The first one brings what is new, and the second one the changes of the last days.

A request says which version we already have, and the USGS answers 304 if it did not change. We never ask sooner than the cache of the answer allows. Each request has 30 seconds for each step of the connection. After an error the wait starts at 60 seconds and doubles, up to 15 minutes.

## Consequences

- A change that comes more than 7 days after the event is lost. In the final version, that is accepted.
- The week goes first when the program starts, since it has the older versions.
- If the program stops for less than a week, no event is lost, but the versions in between may be.
- An event with a problem is logged, counted and left out, and the others go on. A feed that cannot be read at all is an error, and is asked for again.
