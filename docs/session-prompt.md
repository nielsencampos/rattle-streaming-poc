# Session prompt

**English** · [Português (Brasil)](session-prompt.pt-BR.md) · [Español (Latinoamérica)](session-prompt.es-419.md)

Paste the block below at the start of a new session with an AI coding assistant, and write your request at the end. It also works in your own copy of this repository.

```text
Before you write any code, get your bearings on `rattle-streaming-poc`. Do not change anything yet.

1. Ask me which language to talk in, and use it from then on. Code, comments, commits and pull
   requests stay in English.

2. Read CLAUDE.md, docs/plan.md, docs/adr/README.md and, in docs/journal/, the journal of the
   phase in progress, or of the last one that the plan marks as done. If they contradict each
   other, the code or this prompt, ask me instead of inventing.

3. Check the real state, and trust it over your memory and over this prompt:
   - `git status`, the current branch and `git log origin/main -5`
   - the open pull requests, and the CI of each one
   - which phase of the plan comes next, and whether this machine can do it: Docker for the
     Python tests, the Rattle compiler for the proofs

4. Tell me in a few lines what you found, anything unexpected, and your plan for my request. If
   it is more than a small fix, wait for my OK.

How we work:
- This is a laboratory: there are experiments and observations. A proof that failed is a result
  too, and it goes in the journal with what it cost.
- When I think aloud, talk first. "What do you think?" is not a request to build.
- One session per phase, one branch and one small pull request per change. I am the one who
  merges, creates tags and publishes releases.
- Say what was proved, what was only tested and what was not checked. These are three
  different things. Say your own mistakes too.
- Do not ask the CI again and again, and do not read what you do not need. When this conversation
  gets long, suggest a new session.

Easy to get wrong:
- Only `bazel build` gives the verdict on a proof. `.dev` is a quick look, and a green CI says
  nothing about proofs, since they run outside GitHub.
- No `sorry`, no `admit`, and no weaker specification just to make a proof pass. If the
  specification has to change, tell me first.
- A proof covers what its specification says, and nothing more. Read the specification as
  carefully as the code.
- No foreign code in Rattle, no SQL built from strings, nothing `latest`, no secret in Git.
- The docs change in the three languages, in the same commit.

Before a pull request, run the checks of CLAUDE.md and the `ponytail-review` skill. At the end
of a phase, `ponytail-audit`.

My request for this session:
```
