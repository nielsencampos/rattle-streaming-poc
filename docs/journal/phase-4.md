# Journal of Phase 4: the PostgreSQL client

**English** · [Português (Brasil)](phase-4.pt-BR.md) · [Español (Latinoamérica)](phase-4.es-419.md)

What was tried, what got stuck, how it was solved and how long it took. An AI assistant does the work, on the maintainer's mini PC, so the times are of that machine. The experiments of this page were throwaway programs outside the project: what matters of them is here.

## Before the first pull request: the recon

2026-12-25. A client of about 60 lines in Python, which writes the bytes of the protocol by hand, asked a real PostgreSQL 19.0 in a throwaway container. Each case ran once, unless the text says more.

**What confirmed the plan.** After an error, everything until `Sync` is ignored, and each `Sync` gets one `ReadyForQuery`. `COMMIT` in a transaction that failed answers `ROLLBACK`. A text with quotes and `drop table` was only a value. A text with the character zero gives error `22021`. A latitude sent as an integer of 4 bytes, and multiplied by `0.000001` in the SQL, was saved as exactly `-90.000000`.

**What surprised:**

- **`COMMIT` with no transaction open answers `COMMIT`,** with a warning. So that word alone does not say that anything was saved.
- **When another consumer moved the offset first, the answer is `UPDATE 0`,** which is not an error. A `COMMIT` sent together would save the events without the offset. The two became [decision 28](../adr/0028-commit-goes-alone.md).
- **Sending without reading stops everything,** after 194,000 rows. And one command with arrays, the fastest way, refuses a batch that has the same earthquake twice. This is [decision 29](../adr/0029-one-command-per-row-in-groups.md), with the times.

**PostgreSQL went away:**

| | `docker restart` | `docker kill`, then `docker start` |
|---|---|---|
| What an idle connection saw | Error `57P01`, and then the end | The end, with no message |
| Until it answered again | 1.3 s | 1.3 s |
| In between | `57P03`, dropped and refused connections | Dropped and refused connections |

It is much faster than Kafka, which took 12.5 s after a kill. In 3 kills right after the answer to `COMMIT`, the row was there every time. In 3 connections lost before that answer, one closed by us and two by a kill, the row was there too. That is luck, and not a rule: the client cannot know.

**Not tried:** a real power cut, a full disk, a deadlock, and what PostgreSQL does with a transaction when the client disappears.

## Pull request 1: the decisions

The maintainer approved seven decisions, which are the ADRs [28](../adr/0028-commit-goes-alone.md) to [32](../adr/0032-no-password-in-the-tests-until-scram.md). The first one has three of them: when `COMMIT` goes, what "saved" means, and who writes it.

Two other changes that the maintainer asked for came in the same pull request:

- **Python 3.15.3,** in place of 3.13.18. The packages are the same, all with files ready for it. All the tests passed at the first run. Ruff asked for one change, the quotes around a type, which Python no longer needs.
- **The plan no longer has a version number.** The project will probably end below v1.0. The file is now `docs/plan.md`, so its address on the site changed too. The first migration still names the old file in its text, since a migration that is on `main` never changes.

## Pull request 2: one library for the socket

2026-12-25. The part of the Kafka client that says nothing about Kafka is now the library `line`, as [decision 31](../adr/0031-one-library-for-the-socket.md) says: the clock, the waits, the bytes, and how a connection opens and closes. The maintainer approved the specification first.

**The doubt came first.** A contract of the client now has to talk about a field that is private in another library. A throwaway pair of small libraries showed that it can, and that the compiler still refuses a program that forgets the socket or closes it twice. Code from outside cannot read the field, so `Socket` has a function that gives a copy of its line.

**What moved, and what changed:**

- `specs/Line.antt` is the same file, with one import changed. The rules of opening and closing are the same too, but their error is now called `Unopened`, since `Fault` has errors of Kafka.
- The public functions of the client promise the same as before, with the same errors.
- `connect` of the client only gives a name of its own to each error, and starts at request 1.

**How it went.** The new library was proved at the first run. The client needed five runs. Three places had to follow the new names, and one goal more had been closed by the automatic tactic until then: what `open` gives after its three steps. The rule of `connect` has one more layer now, and the tactic no longer finds the way. The answer is a lemma of a few lines.

**Broken on purpose, ten times, and refused each time:** the `close` forgotten after a failed connection, the `close` made twice, a second call to `connect`, a socket connected to itself accepted, the same case with the wrong error, a new time limit at each turn, a first request with number 2, the two errors swapped in the client, and the socket forgotten, or closed twice, in the client.

**All the checks of Phase 3 passed again,** with no change in their scripts: 34 cases of messages and 51 of connections with a fake server, 40 of the loop, and 14 with a real Kafka. They only test: what Linux and Kafka do is still an assumption of the proofs.

**What nothing refuses:** a program that keeps the copy of the line and uses it after the socket closed. The Kafka client only asks for it to make a request, while the connection is open. This gap is not new: the numbers of the descriptors were already public in `Line`.

## Pull request 3: the messages of PostgreSQL as bytes

2026-12-25. The new codec, `tremor_pg/codec`, writes the six messages that the client sends and reads the ten that it can receive. It does no IO. The maintainer approved the specification first, with [decision 33](../adr/0033-a-message-we-do-not-know-stops-the-client.md): any other message is an error.

**What is proved:**

- The bytes that go out are exactly the ones of the specification. If a message is refused, nothing of it is written.
- The reader accepts and refuses exactly what the specification says. It always ends, never panics and never reads past the end.
- **A value never becomes SQL.** Reading a `Bind` back gives the same values, whatever their bytes are. The same holds for the SQL and the types of a `Parse`.
- A message is taken alone, whatever follows it. One that is cut short is no message yet, and the bytes stay as they were.

**What is only tested:** that the specification is the protocol of the real PostgreSQL. A new script, `capture_postgres.py`, puts a proxy between libpq 18, PostgreSQL's own library, and a PostgreSQL 19.0 in a container, and keeps 12 exchanges in `testdata/postgres-19.0/`. Our messages have the same bytes as the ones of libpq. The reader understands every answer, and refuses the two kinds that only libpq asks for. The codec itself did not talk to a server yet: that is pull request 5.

**How it went.** It was much faster than the codec of Kafka, which left the shape of the loops and of the lemmas ready. Once the specification compiled, only the 7 functions with a loop and the one that finds the end of a text were left to prove, and the automatic tactic did the rest. In all, about 22 runs.

**What went wrong:**

- The name that a borrowed slice has in a specification is not in the documents that I read. A definition that was wrong on purpose made the compiler say it.
- `grind`, the automatic tactic, gave up on the lemma that splits the messages, for having too many cases. Cut into three steps, it passed.
- Two tests were wrong, and not the codec. One could read past the end, and the proof refused to build it. The other had a size counted wrong by hand.

**Broken on purpose, 11 times, and refused each time:** the size without its own 4 bytes, `NULL` read as empty, `NULL` written as empty, a zero byte accepted in the SQL, bytes after the last field ignored, a size below 4 accepted, the limit of the size ignored, `UPDATE 0` read as one row, a failed transaction read as an open one, `ROLLBACK` read as `COMMIT`, and a part of a message written before it is refused.

## Pull request 4: the rules of a session

2026-12-25. The new library, `tremor_pg/session`, decides what to do after each message of PostgreSQL: how to enter, prepare the commands, read the offset and save a batch. It still does no IO: a message comes in, and the next step comes out, with its bytes. The maintainer approved the specification first, with [decision 34](../adr/0034-only-our-commit-ends-the-transaction.md).

**What is proved,** for any messages that come, in any order:

- `COMMIT` goes alone and at most once. It goes only after every command was answered, with no error, with the number of rows that it had to change, and with the transaction open.
- "Saved" is only said if that held, `COMMIT` was sent, and PostgreSQL answered `COMMIT`.
- "Not saved" is only said if `COMMIT` was not sent, or if the answer to it was `ROLLBACK` or an error of severity `ERROR`.
- "Not known" is only said after `COMMIT` was sent.
- A group has at most 1,000 commands, waits for all the answers of the one before, and starts where that one ended: no command is skipped or goes twice.
- An SQL that does not start with one of the five words is never sent.

**What is only tested:** that PostgreSQL answers as the rules expect. The new script `capture_session.py` writes our messages in Python, from the documentation, sends them to a real PostgreSQL 19.0 and keeps 12 exchanges. The tests ask for the same bytes from the session, and give it the real answers. The session itself did not talk to a server yet.

**What is assumed:** that PostgreSQL keeps what it confirmed, and that commands with those five words do not end a transaction. The proofs start from the states that the library gives. A program that builds a state by hand is outside of them.

**A theorem that said too little.** The first version proved "not saved" from what the session believed about itself. A session that sent `COMMIT` and still thought that it was sending commands would have passed. Reading the theorems again, as a reviewer, showed it. Now they speak of the bytes that were sent, and this needed one more proof: that a group of commands is never the bytes of `COMMIT`.

**What the real server showed.** Before the rules, small programs in Python, with `psycopg`, tried each case once:

- A process stopped while `COMMIT` waits for a standby server gives only a notice, and the row is there. The capture does it again each time, and the session answers "not known".
- A connection cut with a transaction open left no row, and the server noticed it in 3 ms.
- **Two sessions that insert the same key,** an idea of the maintainer. The second one waits until the first one ends:

| The second session does | The first one saves | The first one deletes its row, then saves |
|---|---|---|
| `INSERT` | Error `23505`, and its `COMMIT` answers `ROLLBACK` | Its row is saved |
| `INSERT … ON CONFLICT DO NOTHING` | `INSERT 0 0`, with no error | Its row is saved |
| `INSERT … ON CONFLICT DO UPDATE` | `INSERT 0 1`, with no error, over the first one | Not tried |

- When each session holds what the other wants, one of them gets the error `40P01` after 1 second, and [decision 30](../adr/0030-which-errors-of-postgresql-pass.md) tries it again.

With `DO UPDATE`, two consumers of the same data would write over each other and see no error. What protects the data is the offset, which has to change exactly 1 row: the second one gets `UPDATE 0`, and nothing of it is saved. Pull request 6 makes permanent tests of these cases, with our client.

**What nothing refuses:** a command that writes, sent as a question. `ask` runs outside a transaction, so an `INSERT` there is saved at once, without the offset. The review showed it with a real server. The documentation of `ask` says that it is only for a `SELECT`.

**How it went.** The split of the messages into cases, which seemed the long part, was done by the automatic tactic in 1 second. In all, about 25 runs.

**What went wrong:**

- Five tests failed at first, and the session was right. Python wrote one format for all the values, and the session one for each value, as libpq does. The protocol accepts both.
- The capture first sent `COMMIT` before PostgreSQL had read its new settings, so nothing waited. It now repeats the transaction until one really waits.

**Broken on purpose, 22 times, and refused each time.** Eleven in the code: `COMMIT` together with the last group, `UPDATE 0` accepted, `ROLLBACK` as saved, `PANIC` as not saved, a connection lost after `COMMIT` as not saved, a group of 1,001, a group that does not wait, a closed transaction that goes on, `COMMIT` accepted in the SQL, the SQL not checked, and a wrong password as an error that passes. Eleven in the rules themselves, where the theorems have to refuse: five of the same ones, and an error ignored, the rows not looked at, a group with no limit, `COMMIT` before all the commands, `COMMIT` sent and not noted, and the SQL not checked.

## Pull request 5: the client on a real socket

2026-12-25. The new library, `tremor_pg/client`, puts the rules of the session on the socket: `open`, `read`, `save` and `close`. The maintainer approved the specification first, with the two choices of [decision 35](../adr/0035-a-signal-does-not-stop-a-save.md).

**What is proved,** for any messages that come and any answers of Linux:

- The bytes handed to Linux are the ones of the session, in its order, and nothing else.
- "Saved" is only said if `COMMIT` went after every command was answered as it had to be, and PostgreSQL answered `COMMIT`.
- "Not saved" is only said if no byte of `COMMIT` was handed to Linux, or if PostgreSQL said that it did nothing.
- If anything breaks once `COMMIT` is being sent, even with none or only a part of it gone, the end is "not known".
- The size of a message is checked before the rest of it is asked for.
- The socket is closed exactly once after any error, and that is the last call. A program that forgets a connection does not compile: the first version of our own test program did, and was refused.
- `save` gives `poll` a descriptor that no signal reaches, and a question starts with `SELECT`.

**What is only tested:**

| Test | What it does |
|---|---|
| `check_save.py` | A fake server, 318 cases. In 277 of them the answers are cut at each possible byte. `strace` sees the calls of all but the 3 that repeat hundreds of connections |
| `check_postgres.py` | A real PostgreSQL 19.0 of its own, 22 cases: batches, a batch that comes twice, an offset that moved, 2,500 events in three groups, 300 connections |

The real server also shows three things that the proofs suppose or leave out. When the time ends before `COMMIT`, the client closes and nothing stays. When it ends after `COMMIT`, the client says "not known", and PostgreSQL saves the batch later. And a `SELECT` that calls a function that writes does write, with no `COMMIT`: this is the gap that decision 35 leaves open.

**What is assumed:** that Linux and PostgreSQL do what those tests saw, that each wait ends, and that a closed connection undoes its transaction.

**What the real server showed before the code.** Small programs in Python, once each:

- After "not known", a new connection still reads the old offset, while the first `COMMIT` waits. Its `INSERT` waits for the first one, and then its `UPDATE … WHERE next = 0` changes 0 rows. So only one batch is saved, and what protects it is the `WHERE`.
- A client that leaves while its `INSERT` waits for a lock does not stop the server at once: it was still waiting 2 seconds later. Nothing was saved.

**Reading the answers one by one.** Each message is two receives, and each receive asks for the time and waits first. The other way is to read all that came at once, which needs a buffer and its proof. With a client in Python, the median of 9:

| Rows in the batch | One by one | All at once |
|---|---|---|
| 10 | 0.6 ms | 0.5 ms |
| 250 | 4.6 ms | 2.1 ms |
| 1,000 | 13.3 ms | 6.9 ms |

There are about 250 events a day, so the simple way stays.

**How it went.** The client saved in a real PostgreSQL in its first run. The proofs took about 20 runs. The long part was to join the turns on the socket with the history that the session already proves.

**What went wrong:**

- The automatic tactic reached its limit with the whole step of `save`, and passed when the step was split in lemmas.
- The first version of `check_save.py` refused 187 of its 318 cases, and the client was right: the script looked for `fd=-1,` in the lines of `strace`, which writes `{fd=-1}`.
- Three lines were over 100 characters, and `check_rattle.sh` refused them.

**Broken on purpose, 29 times, and refused each time.** Twenty-six in the code, such as: a size below 4 accepted, no largest size, a deadline that starts again at each turn, a broken `COMMIT` as "not saved", a socket that is not closed, or closed twice, a `save` or a goodbye that hears signals, a bad connection given back, a question that is not checked, and a goodbye with no bytes. Three in the rules themselves, where the theorems have to refuse: a broken `COMMIT` as "not saved", an end with no reason from the session, and signals that count. The tests in Python also break a client 8 times and its calls 5 times, and the two scripts see each one.

## Pull request 6: killed in the middle of a batch

2026-12-25. The client and its proofs did not change. The new script `check_kills.py` runs it against a real PostgreSQL 19.0 and kills one or the other. The test program got a second way to run: it reads the offset, saves a batch from it, and goes on. When it ends, for any reason, the script starts it again.

**The rule after each end:** every event before the offset is in the table exactly once, and what the program said of its last batch is true. The table has no primary key on purpose. With one, PostgreSQL would refuse a repeated batch and hide an error of the offset.

**What was seen, in one run of 24 seconds.** Nothing was lost or repeated:

| Test | What happened |
|---|---|
| The client killed before each system call | 188 kills. In 35 of them the batch was already saved |
| The client killed at random, or told to leave | 280 kills and 138 SIGTERM, at 253 offsets, over 103,569 events |
| PostgreSQL restarted, killed, or with one process killed | 12 times, with 27,860 events saved between them. Five ended in "not known" |
| The connection cut before, in the middle of and after `COMMIT` | "Not known" each time. The batch was there only in the last one |
| Two programs with the same offset | 300 batches, each one saved by only one of them |

The numbers of the kills change at each run. The script prints its seed.

**The second try, now a permanent test.** The first `COMMIT` waits, its client gives up with "not known", and a second one tries the same batch. It waits, changes 0 rows and is not saved. The same test without the `WHERE next = …` leaves the event in the table **twice**. So the script also shows, at each run, what that condition is for.

**The same key in two sessions,** the two tests that the maintainer asked for, in `check_postgres.py`. The first session holds the key, and ours waits for it. Then:

| The first session | Our client | Python, with `psycopg` |
|---|---|---|
| Saves | Not saved, `23505` | The same |
| Deletes its row, then saves | Saved | The same |
| Undoes it | Saved | The same |
| Saves it with the offset, and ours has `ON CONFLICT DO UPDATE` | Not saved: the offset changed 0 rows | The same |

**What stays an assumption:** a power cut was not tested. Killing PostgreSQL keeps what Linux had not written to the disk yet, and a power cut does not. In the CI, the client is the one in Python that takes the place of ours.

**What surprised:** the first race between two programs was no race. One of them won all the 300 batches: it kept its connection, and the other had to open a new one after each refusal, and was always late. Now both open one for each batch.

**What went wrong:** when a planted bug took "not known" away, two tests waited for words that never came. They now wait for the end of the time. One of them, from pull request 5, had passed for the wrong reason: it started from an offset that was not in its table, and never got to `COMMIT`. It now asks for the exact words.

**Broken on purpose, 3 times in the program, and seen each time:** an offset that may change 0 rows, an offset saved in a transaction of its own, before the events, and "not saved" in the place of "not known". The tests in Python also break their own client in two of these ways.

## Pull request 7: the end of Phase 4a

2026-12-25. The client is done, and still has no password: that is Phase 4b.

**The audit.** `/ponytail-audit` read the codec, the session, the client and their rules again, line by line, and compared them with the decisions. It found no bug in the client, and six other things, all fixed here:

1. [Decision 30](../adr/0030-which-errors-of-postgresql-pass.md) says that the library tells which errors pass by themselves. Only `session` had that function, and `pg_client`, which the consumer will use, did not offer it. Now it does.
2. The README and the home page did not say what is proved of this client, nor that it cannot give a password yet.
3. The metrics left out the test program of the client: 334 lines, and 5 of proof.
4. Forty-six names imported in the specifications and proofs were not used, 13 of them from before this phase. Without them, everything still proves.
5. Two constants of `check_run.py` were used by nobody.
6. One date of this page was not written as the others.

**Left as it is:** `write_i8`, in `wire`, is used by nobody. It is the pair of `read_i8`, which is used, and it is proved.

**From empty caches,** with 4 jobs, everything in `rattle/` took 7 min 24 s to prove, and 3 s to test. The two folders took 17 GiB. At the end of Phase 3 it was 6 min 19 s and 2 s, without PostgreSQL.

## The whole of Phase 4a

From the merge before each pull request to its last commit, all on 2026-12-25. The first line starts with the recon. The time includes the wait for the maintainer to approve each specification.

| # | What | Start, UTC | Last commit | Time |
|---|---|---|---|---|
| 1 | The recon and the decisions, with Python 3.15 | 12:13 | 12:29 | 16 min |
| 2 | One library for the socket | 12:39 | 12:57 | 18 min |
| 3 | The messages, as bytes | 13:02 | 13:27 | 25 min |
| 4 | The rules of a session | 13:33 | 14:01 | 28 min |
| 5 | The client on a real socket | 14:09 | 14:46 | 37 min |
| 6 | Killed in the middle of a batch | 14:52 | 15:07 | 15 min |
| 7 | The end of the phase | 15:13 | | |

In all, about 2 h 20 min for the first six lines, against 7 h 15 min in Phase 3. The library of the socket, the shape of the loops and the lemmas were ready.

| | Phase 4a |
|---|---|
| Program | 2,813, of which 581 are `line`, which came from Phase 3 |
| Tests in Rattle, and the program for the tests | 1,695 |
| Specification | 2,110 |
| Proof | 4,972 |
| Broken on purpose, refused by the proof | 72 |
| Broken on purpose in the test program, where there is no proof, seen by the tests | 3 |

**What the proofs did not catch**, and who did:

- **A theorem that said too little.** "Not saved" was proved from what the session believed about itself, and not from the bytes that were sent. Reading the theorems again showed it.
- **A command that writes, sent as a question.** It would be saved with no `COMMIT` of ours. The review showed it with a real server, and the client now only takes a `SELECT`. One that calls a function that writes still passes.
- **An old offset after "not known".** A new connection may read the offset from before a `COMMIT` that is still going on. The real PostgreSQL showed it, and no contract could: it is about the server, and not about our code.

And the tests were wrong too, at least three times: a script that looked for words that `strace` writes in another way, a test that never got to `COMMIT` and passed, and a race that one of the two programs always won.

**Left for Phase 4b:** the password, with SCRAM, and the same cases again with a server that asks for one.

**Left for Phase 5:**

- The offset has to be changed with `WHERE next = <the value read>`, and to ask for exactly 1 row. A test there should take that condition away on purpose, and see the event twice.
- The time limit of `save` has to be below the 10 seconds of `docker stop`.
- An error that passes, by `passes`, is tried again. Any other stops the consumer.

## Phase 4b: the recon

2026-12-25. The same way as before: a client in Python that writes the bytes by hand, and a real PostgreSQL 19.0 in a throwaway container, now with a password made for the test. Then a false server, to see what `libpq` 18 does. Each case ran once.

**What confirmed the plan.** The login has two messages of the client and two of the server, with 4,096 iterations, and PostgreSQL ignores the name of the user inside them. The password never showed up in the log of the server. A password that will expire soon only brings a notice, which the client already reads.

**What surprised:**

- **`libpq` enters a server that does not sign.** It refuses a wrong signature, but not one that is missing. A client made like it would not do what decision 3 says. This is [decision 36](../adr/0036-only-a-server-that-signs.md).
- **Four problems, one error.** A wrong password, a user that does not exist, one with no password and an expired one all give `28P01`.
- **The server chooses the iterations,** from 1 to 2,147,483,647. This is [decision 37](../adr/0037-a-limit-on-the-iterations.md), with the times of a prototype in Rattle.
- **PostgreSQL takes an empty random number** from the client. This is [decision 38](../adr/0038-linux-gives-the-random-number.md).

**Can SHA-256 be proved?** Rattle's library has no SHA-256, HMAC or Base64 to call, but its repository has the rounds as a specification. In the prototype, the quick look of `.dev` closed one round and the next word of the schedule, after a lemma that joins two ways to write a rotation. The function that does the 64 rounds stayed open. Nothing here is a verdict, and HMAC, PBKDF2 and Base64 were not tried.

**The maintainer approved** the decisions, and the list of pull requests: these decisions, SHA-256, HMAC with PBKDF2, Base64, the exchange, the client on a socket, a real PostgreSQL with a password, and the end of the phase. All the new code goes in `tremor_pg/scram`, as the plan says.

### Pull request 2: SHA-256

2026-12-25. The maintainer approved the specification first. The new library, `tremor_pg/scram`, has one public function, and nothing uses it yet.

**What is proved,** for any bytes: the program gives exactly what the definition gives, always ends, never panics and never reads out of bounds.

**How we know that the definition is right,** since the proof only compares the program with it:

- The rounds come from Rattle's repository, without changes. The constants, the padding and the order of the blocks are ours, from the text of FIPS 180-4.
- The checker of proofs computes three official examples from the definition alone: no bytes, `abc`, and 56 bytes, which need two blocks.
- The compiled program gives those, the official one of a million letters `a`, and the same as Python in each size from 0 to 130 bytes.

**How it went.** The part that the recon left open, the 64 rounds, closed by itself. Its definition now takes each word by its place, and not by the shape of the whole list. What took work was to show that a message may be done in two parts, first its whole blocks and then the rest with the padding, so that the program never copies the whole message. It took 7 runs until the quick look passed.

**What went wrong:**

- The zeros of the padding were first written with `resize`. Its contract speaks of clones, which would need one more lemma. A loop that writes one zero at a time closed at once.
- One planted bug, the wrong order of the bytes, was refused only because a name had changed, which shows nothing. Planted again with the same shape, it was refused for the right reason.

**Broken on purpose, 16 times, and refused each time.** Eleven in the program: a rotation, a constant, the first state, the order of the bytes, the byte `0x80`, the size in bytes, no second block, the last sum, a missing `not`, a wrong word of the schedule, and the padding never read. Five in the program and the definition at once, where the proof has nothing to compare, and the official examples refused them.

**Not claimed:** that SHA-256 is secure, nor anything about time.

### Pull request 3: HMAC and PBKDF2

2026-12-25. The maintainer approved the specification first. The library has two more public functions, `hmac` and `pbkdf2`, and nothing uses them yet.

**What is proved,** for any bytes: both give exactly what their definitions give, always end and never panic. Also that preparing the key only once gives the same as the text of the standard, which prepares it again for each message. `pbkdf2` asks for at least 1 iteration, and the compiler checks that where it is called.

**How we know that the definitions are right:**

- The checker of proofs computes, from the definitions alone, three official examples of HMAC and the one of PBKDF2 with 1 iteration. Another, with 2 iterations, is not official: it comes from Python.
- The compiled program gives the official result of 80,000 iterations, and the same as Python with 4,096 iterations and with keys of each size from 0 to 130 bytes.

**How it went.** Two functions closed by themselves, and eight needed a proof. The main step says that the calculation of SHA-256 may stop after the first block and go on later from there. In the loop, a value of 32 bytes and its padding are always one block, so the program writes that block as 16 words and copies no bytes. It took 7 runs until the quick look passed, in about 4 minutes.

**What went wrong:**

- The automatic tactic stopped at its own limit in three places. Naming the facts that each step needs solved them.
- The first test of the sizes cut pieces of a list, and the compiler wanted a proof that they fit. A key that grows one byte at a time needs none.

**Broken on purpose, 17 times, and refused each time.** Thirteen in the program: the same mask twice, the two states swapped, a long key left as it is, the limit of 64 bytes wrong by one in both directions, one iteration more, one less, only the last value, a wrong block number, a wrong size in two places, a wrong padding byte, and the same state twice. Four in the program and the definition at once: the official examples refused three.

**The surprise is the fourth.** With a limit of 60 bytes in place of 64, on both sides, the proof passes, and so do the official examples: no key of theirs has from 61 to 64 bytes. Only the comparison with Python refused it. So for this limit the definition rests on that test, and not on a proof.

**Not claimed:** anything about time, nor that the password leaves the memory.

### Pull request 4: Base64

2026-12-25. The maintainer approved the specification first. The library now writes bytes as text and reads them back, with `encode` and `decode`. Nothing uses them yet.

**What is proved:**

- For any bytes, `encode` gives exactly what the definition gives.
- `decode` gives the only bytes that have this text, and it refuses a text only when no bytes have it. So reading undoes writing, and spaces, a missing `=` or bits that are left over are refused.
- Both always end and never panic.

**How it was made simple.** There is no definition of what a right text is. `decode` reads without checking anything, writes again what it read, and accepts only if the text is the same. So the promise has two lines, and the only thing to prove is that each letter gives its 6 bits back. It took 8 runs until the quick look passed, in under 3 minutes.

**The lesson of the last pull request paid off.** The official examples of HMAC did not come near one limit. So this time the checker of proofs also computes a text with the whole alphabet, the 64 letters in order. With `+` and `/` swapped in the program and in the definition, the proof passes, and so do the seven official examples, which have none of these two letters. Only the whole alphabet refused it.

**Also checked, by tests only:** the compiled program gives the seven official examples, the same as Python in each size from 0 to 256 bytes, and refuses 15 texts that are almost Base64.

**Broken on purpose, 15 times, and refused each time.** Twelve in the program: two letters swapped, the alphabet with `-` and `_`, two limits wrong by one, a `=` less, a `=` more, the order of the bits, a `decode` that accepts everything, one that refuses everything, one that checks only the size, one that goes on after the `=`, and a wrong letter in the reading. Three in the program and the definition at once: `+` and `/`, the small letters first, and `-` in place of `=`. Four had to be planted again. In one, a name had changed. In the others, the reading was still right, so the mistake was not the same on both sides.

**Not claimed:** that PostgreSQL always writes the only form that `decode` accepts. A real server shows that in pull request 7.

### Pull request 5, first part: the texts of the exchange

2026-12-25. The maintainer approved the specification first, and that pull request 5 becomes two. This one has what the client says and what it accepts, in `tremor_pg/scram`, with no network. Nothing uses it yet.

**What is proved,** for any bytes that come:

- The messages of the client are the ones of the definition, and so is the signature that it waits for.
- An answer outside the rules gives an error and no proof of the password. The random text has to start with ours and add something, the salt has to be Base64 and not empty, and the iterations go from 4,096 to 100,000.
- Everything always ends and never panics.

The errors have only the kind of the problem and the number of iterations, and never a text of the exchange.

**How we know that the definition is right:**

- The checker of proofs computes the public example of RFC 7677 from its salted password, since 4,096 iterations are too many for it. It also computes both sides of each limit.
- The compiled program does the whole example. It also gives the same bytes as a client in Python that entered a real PostgreSQL 19 for this, with a password that is made up and that says it is an example.

**How it went.** The four largest functions closed by themselves, since each definition has the same steps as its function. What took work was the search for a comma, and the last message, where one function did too much. Split into one function for each definition, it closed. The number of iterations is read by a function that the codec already had.

**A review found two weak points in what was merged,** and both are fixed here:

- The limit of 64 bytes of the HMAC key rested only on a test. Two examples from Python, with 64 and 65 bytes, now make the checker of proofs refuse the wrong limit of 60.
- An exception in the spelling check was for the whole project, and would hide real mistakes. It is now on the two lines that need it.

**Broken on purpose, 18 times, and refused each time.** Twelve in the program: each limit of the iterations wrong by one, a random text that adds nothing, any random text, an empty salt, a zero at the start of the number, the two keys swapped, a key in place of its digest, always 4,096 iterations, a wrong cut at the comma, a signature of another text, and a number that wraps, where 4,294,971,392 would become 4,096. Six in the program and the definition at once. Three of these passed the proof at first, and only a test refused them. So the limits went to the checker of proofs too, and it refuses them now. Two others had to be planted again, since a name had changed.

**Not claimed:** that nobody can make the signature without the password, and anything about time. That the random text is new each time is up to whoever calls the function.

### Pull request 5, second part: the session enters with a password

2026-12-25. This is the second half of the specification that the maintainer approved, with two additions that the maintainer confirmed: nothing more is sent after a wrong or missing signature, and that has an error of its own. The session knows each step of the entry, and the codec has the two new messages. There is no network here: the client still gives no password, and enters as in Phase 4a.

**What is proved,** for any messages that come, in any order, to a session with a password:

- It only says that it entered after the right signature of the server.
- What it sends is nothing, the first text of SCRAM, or the two texts, and never anything more. The second one, with the proof of the password, only goes after a first text of the server that is accepted.
- A server that lets the client in with no signature gets the error "the server did not prove that it knows the password". So does a wrong signature.

The bytes of the two messages are the ones of the definition. Without a password, the rules of Phase 4a did not change.

**What is only tested:** the whole login gives the same bytes as the client in Python that entered a real PostgreSQL 19. Other tests are servers that lie: no signature, a part of it, more after it, other ways to give a password, and each step in the place of another one.

**How it went.** The program closed with no proof by hand but one invariant. The theorem about all the messages took the work, and it follows the one about COMMIT.

**Broken on purpose, 18 times, and refused each time.** Eleven in the program: in with no signature, in when nothing was asked, any signature, only the start of it, a step in the place of another one, ready too early, the password in the place of the random text, a way that was not offered, a name that only starts like ours, a name after the end of the list, and a message without a size. Seven in the program and the definition at once.

**The surprise:** three of these seven were refused only because the proof repeats a part of the definition, which shows nothing. With the proof changed too, the theorem itself refused them. A fourth one, "ready" right after the signature, is something that the theorem does not forbid, since the server had signed. A new test refuses it. The wrong letter in a message is also refused only by a test, against the real bytes.

**Not claimed:** that nobody makes the signature without the password. The client on the socket comes in pull request 6, and a real server with a password in pull request 7.

### Pull request 6: the client on the socket with a password

2026-12-25. The maintainer approved the specification first, with four adjustments: a test that the random text changes, the limit of the time during the calculation, the limit of what an error may show, and how the test program reads the password. Now `open` takes an optional password. Without one, everything is as in Phase 4a.

**What is proved,** for any answer of Linux and any bytes of the server:

- With a password, the commands only go after the entry ended well, which means after the right signature of the server. Until then, Linux only got the opening message and the two texts of SCRAM. The opening message has no command.
- An empty password, or one with anything outside printable ASCII, gives an error of its own, and Linux is not called at all.
- The random text is the 18 bytes that Linux gave, in Base64. It is asked for once, and before the socket. If Linux does not give the 18, there is an error and no socket.
- The socket still closes exactly once if the opening fails, and one deadline counts for the entry too.

**What is only tested,** by the new `scripts/check_login.py`, against a fake server whose side of SCRAM is in Python. All its 240 cases pass:

- The server leaves after each of the 205 bytes of a whole entry.
- It lies in each step: no signature, a wrong one, another random text, too few or too many iterations, a password in clear text. After a wrong password it gets no command.
- In each case it counts the connections, and there is never a second try.
- In 200 logins in a row, no random text came twice.
- The three cases of the variable: missing, empty and outside ASCII.

The checks of Phase 4a, without a password, also passed again: 318 cases with the fake server, 46 with a real PostgreSQL 19 and 24 with programs that are killed.

**Two limits, written in the comment of `open`:**

- Nothing stops the calculation of the password in the middle. With 100,000 iterations and a limit of 20 ms, the error came after 0.12 s.
- No error that the client writes has the password or a text of SCRAM, which is seen in the code and not proved. But an error of the server is a copy of what it wrote, and a server that lies may repeat what the client sent.

**Broken on purpose, 17 times, and refused each time.** Twelve in the program: the password not checked, an empty one or one with a DEL accepted, any number of random bytes, the answer of Linux not read, a fixed text, a call that may wait, no login, the password in the place of the random text, no entry, random bytes with no password, and the commands glued to the opening message. Five in the program and the definition at once. There the proof passes with four of them, and the fake server refuses them: an empty password, no check, 17 bytes and no login.

**The surprises:**

- The theorem spoke of "the first message", and nothing said that this message has no command. A program and a definition that put the commands in it would pass the proof. A new theorem says what the message is, and it refuses the fifth one.
- Three of the twelve were refused because a goal of the proof had disappeared, which shows less than a false goal.
- The new check itself had two mistakes. It looked at the first text of the client too late, and with a program that ended before a signal it waited forever instead of refusing it. The programs broken on purpose showed both.

**Not claimed:** that the bytes of Linux are really random, and anything about a real server with a password. That is pull request 7.

### Pull request 7: a real PostgreSQL that asks for a password

2026-12-25. The maintainer approved the specification first, with four adjustments: the user in a variable, how many kills fall in the middle of a batch, a password with every printable character, and real servers that do not sign. Nothing changed in the client. Only the program of the tests can now choose its user.

**No decision was contradicted** by PostgreSQL 19. This is all from tests, and nothing here is proved:

- The client entered as 40 users, each with its own salt, with 4,096 and with 100,000 iterations, and with a password that has all the 95 printable characters. It refused 4,095 and 100,001 iterations.
- A wrong password, and a user that does not exist, give the same error, `28P01`. By the log of PostgreSQL there was one connection for each, and nothing changed in the tables.
- With no password, the client stops and says which kind the server asked for.
- With a password, it refuses a server that asks for nothing and one that asks for clear text. A proxy between both kept what the client sent: only the message that says who it is.
- The password is not in what the program says, nor in the log of PostgreSQL. In a login that ends well, the proxy saw the proof of the password and not the password.
- All the cases of Phase 4a passed again, now with a password: `check_postgres.py` has 69 cases, and `check_kills.py` 27.

**How many kills fell in the middle of a batch.** To enter with a password takes a part of the short life of a program, so the kills could all have fallen there. The log of PostgreSQL answers this: before each line it can write the number of the transaction, which is 0 until there is a row. In one run, 313 programs were killed at random and 136 were told to leave. Of these 449, 228 had entered, and 36 died with rows written and no `COMMIT`. In another run they were 51. The check now refuses a run with fewer than 10. Of the 204 kills before each system call, 30 were like that. Nothing was lost or repeated.

**The canonical Base64.** Pull request 4 left open whether PostgreSQL always writes the only form that our `decode` accepts. The 40 salts were all accepted. That is what 40 cases can show.

**Broken on purpose, 5 times, and refused each time,** in the client in Python that takes the place of ours in the tests: one that connects again after an error, one that needs no signature, one that answers a request for clear text, one that takes any number of iterations, and one that shows the password.

**Not covered:** other versions of PostgreSQL, TLS, and a server that is not on this computer.

### Pull request 8: the end of Phase 4b

2026-12-25. The client can enter with a password, and Phase 4 is done.

**The audit.** `/ponytail-audit` compared the code, the texts and the decisions of the whole project again. It found no bug in the client, and eight other things, all fixed here:

1. A type error in a new test, committed before its check was read.
2. The comments of an error of the server did not say that a server that lies may put a text of SCRAM in it. The first fix was only to keep the message out of the log. A second reading saw that the server also chooses the severity and the code, and nothing checks them.
3. The README and the home page did not say what is proved about the password.
4. They still said that the password was missing.
5. The plan still had Phase 4b open. The maintainer agreed to mark it as done.
6. The metrics had wrong counts for `session` and `pg_client`, and no total of this part.
7. With a client that never connects, `check_save.py` broke instead of saying which cases were wrong.
8. Two scripts prepared the variables of the test program, each in its own way.

**A check that waited forever.** Before the audit, a client that never connects showed that `check_postgres.py` never ended: its fake server waited for a connection that did not come. `check_kills.py` had the same mistake. Now the wait ends with the program, and a test guards it. During the audit, `check_run.py`, of Phase 3, did not end either, and it was first taken for slow. A stack trace showed why: it kills the client again and again until the file is whole, and with a client that saves nothing it never is. Now 30 s with nothing new count as an error, with a test too.

**The alert of pull request 7.** CodeQL, which looks for security problems, said that `check_postgres.py` could show a password, in the line that prints each case. The first idea was the line next to it, which would have printed a password of the tests if the log of PostgreSQL had one. That was a real risk, and now it only prints how many it found. But the alert came back. It went away when two functions with `passwords` in their names got other names, so the alert itself was most likely a false one. Nothing had leaked, and those passwords are made up. No review had seen the line with the real risk.

**The tests of the CI, at the same time.** The maintainer asked if they could be. In the CI, `test` took about 6 minutes, almost half of it in `test_check_kafka.py`, which mostly waits.

- With four processes, by `pytest-xdist`, all three runs failed. One test makes a process with `fork`, which Python refuses there, and the ones that measure time or kill programs need the processor for themselves.
- Now that one file runs beside all the others, which stay in line, with no new package. On the mini PC, with 4 of its threads, three runs passed, in 3 min 18 s to 3 min 28 s.
- In the CI, the first run failed. A check sent SIGTERM one second after it started the client in Python. The machine was busier, the client took longer to start, and the signal killed it. The second run passed, by luck, and the job took 4 min 45 s, against 6 min 10 s before.
- The checks waited for a time, and not for an event. Now the signal goes only after the program got to its step, or tried to connect, in all the checks that send it at a chosen step. Three new tests use a client that is slow on purpose, and fail without this. Then three more runs passed, one of them with only 2 threads.

**The power went out,** and the internet too, at 16:35 of the maintainer's time, in the middle of a first run with four processes, which had to be made again. The computer started again in less than a minute, and the check of the disk recovered it. No commit was lost, `git fsck` found nothing wrong, and only the containers of the tests had to be removed. This does not test a power cut for the client: it was not saving a batch that somebody could compare after it. That is still not tested.

**From empty caches,** with 4 jobs, everything in `rattle/` took 7 min 33 s to prove, and 2 s to test. The two folders took 17 GiB. At the end of Phase 4a it was 7 min 24 s and 3 s. This time other checks used the machine for a part of it.

## The whole of Phase 4b

From the merge before each pull request to its last commit, all on 2026-12-25. The first line starts with the recon. The time includes the wait for the maintainer to approve each specification.

| # | What | Start, UTC | Last commit | Time |
|---|---|---|---|---|
| 1 | The recon and the decisions | 15:37 | 16:07 | 30 min |
| 2 | SHA-256 | 16:15 | 16:27 | 12 min |
| 3 | HMAC and PBKDF2 | 16:36 | 16:49 | 13 min |
| 4 | Base64 | 16:55 | 17:05 | 10 min |
| 5 | The texts of SCRAM | 17:14 | 17:36 | 22 min |
| 5, second part | The session enters with a password | 17:44 | 18:00 | 16 min |
| 6 | The client on the socket with a password | 18:08 | 18:27 | 19 min |
| 7 | A real PostgreSQL with a password | 18:36 | 18:52 | 16 min |
| 8 | The end of the phase | 18:59 | | |

In all, about 2 h 20 min, without the last line and the waits for each merge.

| | Phase 4b, more than 4a |
|---|---|
| Program | 1,014 |
| Tests in Rattle, and the program for the tests | 736 |
| Specification | 622 |
| Proof | 1,767 |
| Broken on purpose in Rattle, and refused | 101 |
| Broken on purpose in the client of the tests, in Python, and refused | 5 |

**What the proofs did not catch**, and who did:

- **A definition that put the commands in the first message.** The proof passed with it. Breaking the program and the definition together showed it, and a new theorem now refuses it.
- **An empty password, no check, or fewer random bytes,** when the definition is wrong too. The fake server refuses them.
- **"Ready" right after the signature.** No theorem forbids it. A test does.

**What is assumed:** that nobody makes the signature without the password, and that nobody can guess the bytes of Linux. Without TLS, somebody in the middle can pass the messages on, so the connection stays inside this computer.

**Left for Phase 5,** together with the list of Phase 4a:

- The consumer never logs the message of an error of the server. It logs the code only if it is exactly 5 digits or capital letters, and the severity only if it is one of the words of PostgreSQL. Anything else is logged as "unknown".
- The consumer always requires a password, and stops before it connects if there is none.
- The way that Docker starts the consumer again must not undo "a wrong password stops the consumer". With `restart: always`, it would try the wrong password without end. Phase 5 chooses the way, and tests it.
