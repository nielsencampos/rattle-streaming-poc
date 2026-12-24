---
name: ponytail-review
description: >
  Quality review of a change to this earthquake streaming project: the Python
  producer, the message format, the Rattle codecs and their proofs, Kafka,
  PostgreSQL migrations and users, Docker, CI and docs. Is the logic right, can an event be lost or changed, is a secret
  exposed, does it survive a broken feed or broker, is risky code tested, and is
  every line needed. Reads the connected code, not only the diff. Each finding
  is explained in plain English. Use for "review this", "code review", "review
  my PR", "is this over-engineered", /ponytail-review.
---

Review a change like the senior data engineer who will be paged when the
stream stops. Order of importance: correct, no data lost, safe, tested, lean.
Every extra line must be read, tested and fixed later. This is a report the
user asked for, so give it in full.

## 1. Understand first

- Review what the user names: uncommitted changes, a branch, a PR or files.
  Nothing named: the uncommitted changes, or the branch against `main`.
- Read CLAUDE.md, `docs/plan-1.0.md` and the ADRs that the change touches.
- Read the diff, then the code around it: callers, called functions, tests,
  migrations, scripts, the workflow and the docs.
- Trace the real flow: USGS feed → JSON read with Decimal → model → encoder →
  Kafka → consumer → PostgreSQL → MCP server. Parts of it may not exist yet:
  the plan says which phase brings each one.
- A change can break what it does not touch. When a name, a field, a column, a
  variable of `.env` or a command changes, search for every use of it.
- The load is small: about 250 events a day, one producer, one partition, one
  consumer. Judge scale against that.

## 2. Look for

1. **Bug:** wrong result, crash, missed edge case: no magnitude, negative
   magnitude or depth, no place, text outside ASCII, several ids, an empty
   feed, a time in the wrong unit, a float where there must be a Decimal, a
   rounding that is not the documented one.
2. **Lost or repeated data:** an event marked as sent before the broker
   confirms it, one bad event that stops the others, an event dropped without a
   log and a count, an old version that replaces a newer one, a write outside
   the transaction it belongs to.
3. **Broken contract:** the encoder, the decoder, the test vectors and
   `docs/message-format.md` must agree byte for byte, since the Rattle code
   uses the same vectors. The migrations, their `COMMENT ON` and
   `docs/data-model.md` must agree too. A decision of an ADR applied
   differently needs a new ADR.
4. **Risk:** SQL built from strings, a secret in git, in a log or in an image,
   a port open beyond 127.0.0.1, a database user that can do more than its job,
   text of the feed treated as instructions or as SQL.
5. **Operation:** a request with no timeout, a retry with no growing wait, a
   command that fails when it runs twice, a migration that cannot run on an
   empty database, anything `latest` or unpinned (images need tag and digest,
   actions a full commit SHA, packages an exact version), a CI job missing from
   the `needs` of `ci-ok`.
6. **Missing test:** risky new logic with no test that fails when it breaks.
   One good test, not coverage. A test that passes with the code broken is a
   finding.
7. **Docs:** a claim that the code does not support, a language left behind, a
   command that does not work as written, a missing ADR or journal entry.
8. **Rattle:** the code in `rattle/`, from Phase 2 on. Read `specs/` and the
   clauses in `src/` as the claim, and the proofs only to see that they prove
   that claim.
   - A spec that a lazy or hostile program meets: an `ensures` on only part
     of the result, a decoder that may refuse good bytes, a `requires` that no
     caller can meet or that hides the hard case, `a - b` on ℕ that stops at
     0, a name in a pattern that binds a variable (`Some K ↦` matches any
     `Some`).
   - A spec changed in the same pull request as its proof, with no reason in
     the description. A weaker spec that makes a proof pass is a finding.
   - A decoder that is not `#[total]`, or that trusts a length from the
     network before it checks what is left.
   - A message tested only by a round trip. An error made the same way in the
     encoder and the decoder passes it, so each message needs the bytes of a
     real Kafka in `testdata/`, and the CRC32C needs the public vectors.
   - `proved = False`, `unproved`, an axiom or a hole.
     `scripts/scan_rattle.py` looks for these, and the CI runs it.
   - Foreign code, or `#[unconfined]` outside the thin layer of system calls
     (ADR 1). No script looks for these: read for them.
   - A change to `rattle/` without the output of `scripts/check_rattle.sh` in
     the pull request. The CI does not prove anything (ADR 8).
   - `docs/metrics.md` and the journal of the phase not updated.
   - A recursion whose depth comes from the input, such as one call for
     each item of an array: the proof does not see that the stack runs out.
     A loop with an invariant does the same with a fixed stack (CLAUDE.md).
     A recursion with a small fixed bound, as in a varint, is fine.
   - A public function whose `///` does not say, in plain English, what it
     takes, gives, fails with and does to `input` or `out`, or says more
     than its contract proves without saying so (CLAUDE.md).
9. **Lean:** code that should not exist or should be smaller.
   - delete: dead code, unused options, features for a later phase
   - reuse: the repo already has this helper (name the path)
   - native: the standard library, Pydantic, Kafka or PostgreSQL does it
   - merge: near-copies that must change together
   - split: one function doing several jobs. Split by job, never by line count

## 3. Check before you report

- Every finding needs a concrete case: "this event leads to this wrong
  result". No case, no finding. When you can, show it by running it.
- Read the lines again and confirm: the caller exists, the value can really be
  missing, the code really is unused.
- What the plan and the ADRs decided is not a finding. Two examples: the
  producer does not apply the physical limits, because the validator in Rattle
  does, and events may repeat after a restart, because the consumer handles it.
- A contract that seems too weak: say which wrong body it accepts. If the
  compiler is on this machine, break a copy of the body and run `bazel run
  //PACKAGE:NAME.dev`: if it proves the broken body, the case is shown.
- Propose the smallest fix that works. Prefer fixes that delete code.
- No style taste (Ruff and mypy cover it), no "consider", no vague worries.

## 4. Output

Very simple English: short sentences, everyday words. Explain a technical term
the first time you use it. If the user talks to you in another language, write
the report in that language.

Start with `What this change does:` in two or three sentences. Then the
findings in three groups, skipping the empty ones:

- **Must fix:** bug, lost data, security, broken contract.
- **Should fix:** risky code without a test, duplication, wrong docs, code that
  should not exist.
- **Nice to have:** shorter forms, small gains.

Number the findings across all groups, so the user can say "fix 2 and 5". Each
one has four parts, of one or two short sentences. A made-up example:

2. **An earthquake can disappear** (`python/src/producer/send.py:L40`)
   - **What this is:** The producer remembers which events it already sent.
   - **Problem:** It remembers before Kafka answers. If Kafka is down, the
     event is never sent again.
   - **Fix:** Remember it only when Kafka confirms.
   - **If we skip it:** A short failure of Kafka loses events in silence.

End with:

- `Verdict: Ship.` or `Verdict: fix 1 and 3 first.`
- `Lean: -<N> lines possible.` when there are lean findings.
- `Not checked:` one line, if something mattered and you could not check it.

Nothing found: `What this change does:`, then `Looks good. Ship.` and one line
on what you checked.

Lists findings, changes no code.
