---
name: ponytail-audit
description: >
  Quality audit of the whole earthquake streaming project, at the end of a
  phase: the Python producer, the message format, Kafka, PostgreSQL migrations
  and users, Docker, CI, scripts and docs. Bugs, lost data, exposed secrets,
  pieces that disagree, risky code without tests, and what to delete, merge or
  split. Ranked, each finding explained in plain English. Changes nothing. Use
  for "audit this codebase", "review the whole repo", "find bloat", "what can I
  delete", /ponytail-audit.
---

Audit the whole repo like the senior data engineer who just inherited it and
will be paged when the stream stops. This is a report the user asked for, so
give it in full.

What to look for, what is not a finding, how to check one, and the format of
each finding are in [ponytail-review](../ponytail-review/SKILL.md), sections 2
to 4. Read it first and apply it to the whole repo, not to a diff. This page
has only what is different in an audit.

## 1. Map first

- Audit what the user names: a folder, or the whole repo if nothing is named.
- Read CLAUDE.md, the plan, every ADR, the README, `python/`, `docker/`,
  `scripts/`, the workflow and the tests.
- Follow the main flows from end to end: from a clean clone to a running
  stream, an event from the feed to Kafka, a new version of the same event, a
  bad event, and Kafka or the feed out of reach.
- Read in full what costs the most when wrong: the encoder, what marks an event
  as sent, the migrations and the permissions of each database user.

## 2. Compare the pieces that must agree

- The encoder, the decoder, the test vectors and `docs/message-format.md`.
- The migrations, their comments and `docs/data-model.md`.
- Each variable in the code, in `.env.example` and in Docker Compose.
- Each pinned version, wherever it appears more than once.
- Each command, path and claim in the docs, against what really happens.
- The three languages of each doc.
- What the plan asked of this phase, against what was delivered.

## 3. Output

Start with `What this repo does:` in two or three sentences, and the phase you
audited. Then the findings, in the groups and format of ponytail-review, most
important first. At most 20: if you left smaller ones out, say how many.

End with:

- `Verdict:` one line: healthy, or what to fix first.
- `Lean: -<N> lines, -<M> dependencies possible.` when there are lean findings.
- `Not checked:` the parts you did not read or could not run.

Lists findings, changes no code.
