# Journal of Phase 3: the Kafka client

**English** · [Português (Brasil)](phase-3.pt-BR.md) · [Español (Latinoamérica)](phase-3.es-419.md)

What was tried, what got stuck, how it was solved and how long it took. An AI assistant does the work, on the maintainer's mini PC, so the times are of that machine. The experiments of this page were throwaway programs outside the project: what matters of them is here.

## Before the first pull request: the recon

2026-12-24. Four questions, before any code of the client. Nothing in the project changed.

**1. Can one wait see the socket and SIGTERM together?** Yes. A program subscribes with `std::signal::Signals`, connects without blocking (`EINPROGRESS`, then `poll`, then `SO_ERROR`), and waits up to 5 seconds in one `poll` for both. A server in Python did the other side:

| What happened during the wait | What the program saw | Time to exit |
|---|---|---|
| SIGTERM, 20 times | the signal, every time | at most 0.81 ms |
| Bytes | bytes | 0.32 ms |
| The server closed | the end of the stream | 0.46 ms |
| Both at once | the signal, which it checks first | 0.53 ms |
| Nothing | nothing | the 5 seconds |

It is proved that the program never panics. The times are only measured. The default tactic left two goals, that each entry of `poll` starts with no answer, closed with `next_entry` and `no_entries`. Reading the source of `Signals` showed a rule: it fails once the program has tried to start a thread.

**2. How does a library take a function with a contract, and what can be proved of a loop that never ends?** With a trait that has a ghost member, a value that exists only in the proof. The loop has an invariant, and at each call the library has to prove what the method requires. The first prototype had a method that saves, a source of records of which nothing is known, and an endless loop. It was proved with one short lemma. Five bugs, all refused.

**3. Which errors pass by themselves?** The code of Kafka 4.4.0 has the answer in two places that differ: the class of each error in `Errors.java`, and what the consumer does, in `FetchCollector.handleInitializeErrors`. Error 2, a corrupt message, is "retriable" by class, and the consumer stops at it. [Decision 21](../adr/0021-how-long-to-wait-and-when-to-stop.md) has the list.

**4. And if the announced address is not 127.0.0.1?** It already is not: our Compose announces `localhost`. [Decision 22](../adr/0022-where-the-client-connects-and-starts.md).

### What a real Kafka did

Kafka 4.4.0 of our Compose, under a project of its own, removed after. The limits of Fetch, with 15 records of 100 kB, and 3 seconds as the most to wait:

| Request | Time | What came |
|---|---|---|
| `min_bytes` 1 MiB, `partition_max_bytes` 1 MiB | 14 ms | 1,048,576 bytes of records |
| `min_bytes` 1 MiB and 1 byte, `partition_max_bytes` 1 MiB | 3,007 ms | the same |
| `min_bytes` 1 MiB, `partition_max_bytes` 2 MiB | 4 ms | 1,501,080 bytes |
| `min_bytes` 2 MiB, `max_bytes` 1 MiB, `partition_max_bytes` 4 MiB | 2 ms | 1,048,576 bytes |
| 200 kB, with 100 kB arriving at 0.5 s and 150 kB at 1 s | 1,006 ms | both |
| One batch of 2.5 MB, with limits of 1,000 bytes | 4 ms | the whole batch |
| An offset far above the end | 4 ms | error 1 |

The second line is the trap that the maintainer had suspected: the data was there, and Kafka waited the whole time. The fourth shows that Kafka lowers `min_bytes` to `max_bytes`, but not to the limit of the partition.

Then Kafka went away while five loops asked it, each 20 ms: Metadata, the first and the last offset, and Fetch from a discarded offset and from the end.

| | `docker restart` | `docker kill`, then `docker start` |
|---|---|---|
| Before it closed | error 6 in Fetch and ListOffsets, 5 in Metadata | nothing |
| Until it answered again | 3.2 s | 12.5 s |
| In between | refused connections, and many accepted and dropped | refused connections; the filter of the output hid the dropped ones |
| A good offset answered with error 1 | never | never |

**A run that said nothing.** The first run of the kill watched for 12 seconds after the start, and Kafka was not back yet. It ran again with 28 seconds.

Each case ran once, so "never" is what was seen, not a rule. That the port accepts and drops connections comes from Docker, which holds the port before Kafka does. So a connection is not a sign that Kafka is back, and the wait starts over only after a good answer.

## Pull request 1: the decisions

2026-12-24. The maintainer approved the recon and the six decisions with five changes, and asked for the response with only control batches in the prototype.

**The prototype found a hole in its own spec.** The first contract said that what is saved is exactly where the next records start. A response with only control batches breaks that, since the offset moves and nothing is saved. So "equal" became "not after". It was proved at the first run, and 5 of 6 bugs were refused. The sixth passed: after a `TryAgain`, the loop jumped to the next offset, and the records that were left disappeared in silence. "Not after" allows any jump, not only over control batches.

The fix has two parts:

- The source of the records says which offsets have a record for the application, and promises that each response brings all of them. That is the assumption about Kafka, now written down.
- The invariant of the loop says that there is no such record between what is saved and the current offset. The function that chooses the records has to give exactly the ones in the range, and not just some of them.

These are the invariant of the loop, and the definition that it uses:

```antt
turns = λ now. (g.H-Handler.position now.handler.old ≡ now.saved) × (now.saved ≤ now.offset)
  × Covers g.S-Source.is_record now.saved now.offset [];

Covers is_record low high xs = (x : ℕ) → low ≤ x → x < high → is_record x ≡ true → Has x xs
```

With two lemmas about the choice of the records, everything was proved. `bazel build` took 4 min 10 s for the prototype before this fix, almost all of it the library of Rattle from an empty cache, and 3.5 s for the fixed one.

**Broken on purpose**, each alone, all 9 refused by the quick check, `.dev`: the jump after a `TryAgain`; `saved_to` before the start; `saved_to` after the next offset; SIGTERM in the wait giving the next offset as saved; a control batch counted as saved; a response with one record taken as control; old records handed over; the first record lost; and a function that claims to have saved less than its position.

**Run:** the function asked for another try at offset 3, passed over a control batch at 5 and 6, and stopped at 8. It printed 0, 1, 2, 3, 4 and 7, once each. With the signal in the wait, it left at 3 with no new try. The source and the signal were made up inside the program: no network and no real SIGTERM here.

**What this means for the next pull requests.** A contract that only says "in range" also accepts losing records. The rules of pull request 2 have to say which records come out, and not only where they may be.

**The review.** `/ponytail-review` found two mistakes in the decisions, both fixed. The rule about the leader in decision 22 would have stopped the client at each restart of Kafka, since Metadata then gives error 5 and the leader -1: the error codes now come first. And decision 17 did not say what happens when SIGTERM comes during the function and the answer is `TryAgain`: the client leaves.

**A rule that was wrong.** The maintainer approved the pull request and asked for one more rule in decision 21: a response that arrives whole, but wrong, stops the client. One of the cases was a partition that was asked for and is missing. Before writing it, each case was looked up in the code of Kafka 4.4.0, in search of a reason to try again. None was found for the others. But the consumer does not fail when a partition is missing: `FetchSessionHandler` has a branch for a response with no topic, with the comment that it is not an error. In the broker, `KafkaApis` sends exactly that, on purpose, to a client that went over a quota.

So the first rule would have stopped a healthy client on the day that someone set a quota. Our Compose has none, so no test with it would have shown this. The rule now has that one exception. All of it is from reading the code: pull request 6 tests it with a real quota, and has to show the wait, that no record is lost or repeated, and that the client moves on even when the quota is always exceeded.

## Pull request 2: the rules, with no IO

2026-12-24. The module `client` starts, with only its rules: which records of a response reach the application, what a response to Fetch says, the error codes, the waits and the settings. [Decision 23](../adr/0023-what-the-client-checks-and-hands-over.md) has what is new.

**The spec came first.** The maintainer approved it before any function existed. It had definitions and small examples, which the checker computes. One starts from the bytes of a real Kafka, asked from offset 2, and gives the records 2 to 7. Their times were read from the bytes by hand. With one of them wrong by 1 ms, the build refused it.

**What the approval changed.** The offsets that do not fit in 64 bits got their own errors, for a record and for the next offset. The errors now say offsets, and not deltas. And two cases got an example: a repeated record before the offset asked for, and a fault inside a control batch.

**A plain reason to stop at a repeated record.** The maintainer's session found that the broker does not check the `offset_delta` of a batch that is not compressed. It was checked again in `LogValidator`: the loop counts the records and never reads their deltas. No real Kafka has shown it yet: pull request 6 tries.

**The proofs were short.** The invariants of the two loops say that the fault of what is left is the fault of everything, and that what was handed over plus what is left is everything. With that, the default tactic did almost all: 5 answers by hand. The one about a turn of the loop over the records has 52 lines, and the others have from 6 to 18. The error codes, the waits and the settings needed none. Writing `record` as the name of a variable cost two tries, since it is a word of the language.

Three facts about the rule itself are proved apart, with no code: the records come in order and inside the range, none that is wanted is missing, and the next offset moves on if any batch came.

**Broken on purpose**, 35 bugs, each alone in a copy of the module, judged by `bazel build`, all refused. The first 33 took 1 min 13 s with 8 jobs, with a copy that was not broken, which passed. But 7 of the refusals said little: the bug had changed the name of a fact that the proof mentions, and a missing name is refused whatever the code does. These were planted again and refused for the right reason. Either the shape of the code was kept, or the proof was adapted to the new name. The 35 are:

- **Records:** a repeated one accepted, or skipped in silence as Kafka does; one outside its batch accepted; the first one lost; the last one lost; only the first handed over; those before the offset handed over; headers lost; key and value swapped.
- **Time:** the first of the batch in place of the highest; the delta ignored; the two kinds swapped; a negative one taken as none; -1 handed over; a sum that wraps around; one that does not fit replaced by the largest number.
- **Batches:** a control batch handed over, or one that does not move the offset; the next offset taken from the last record, or one less; batches out of order accepted; one that ends before its start accepted; no progress accepted; only a cut batch accepted.
- **Response:** a missing partition taken as a quota, and the reverse; the correlation id, the topic or the partition not checked; two topics or two partitions accepted; error code -1 ignored.
- **Small rules:** a corrupt message tried again; a quota wait with no limit; a limit of a response with no room.

**Tests:** 7, which run. One has a million records in a batch and another a hundred thousand batches, since the proof does not see the stack.

**The review.** The pull request was opened without `/ponytail-review`, which the rules ask for before. The maintainer's session reviewed it, found no mistake in the rules, and asked for the review. It found nothing wrong in the code or in the rules, and four mistakes in the text, all fixed:

- This journal said that the 5 answers by hand had a few lines each. One has 52.
- It also said that the approval added the example of a response where nothing came. That one was there before.
- 30 definitions and proofs had no comment of their own, which the rules of the project ask for.
- 21 imports were not used.

No function, contract or rule changed. The maintainer's session also found a comment broken in the middle of a sentence, now fixed.

## Pull request 3: a whole message, out and in

2026-12-24. The client sends a request and receives its response, or says why not. [Decision 24](../adr/0024-how-the-bytes-of-a-message-move.md) has the rules: the turns, the time limit, what each answer of `poll` means, and which errors of Linux are a lost connection.

**The spec came first**, and the approval changed it in four places: the wait rounded up, the answers that `poll` gives without being asked, a wait too long for `poll`, and the list of the errors. A fifth change, a type for the connection that closes itself on an error, goes to pull request 4, with `connect`.

**The proofs took 15 minutes**, from the commit of the spec to a build that passed. The contract follows the calls: each one may only come where the spec says so. The invariant of `send` has one line that matters: what went out, then what is left, is the message. The default tactic did the pure functions, and 33 goals about the calls needed an answer by hand. Three facts about the rules are proved with no code:

- At any moment, also after an error, what Linux took is the start of the message: nothing repeated, nothing left out.
- A wait is at least 1 ms, below 2 ^ 31, and never past the limit.
- After an answer of `poll` with something in it, the next step is never another wait.

**What answers each question.** The tests are the 34 cases of `scripts/check_client.py`, a fake server on the same machine:

| Question | Proved | Only tested | Assumed of Linux |
|---|---|---|---|
| Partial sends and receives | every byte once, in order, and as many as asked | a response byte by byte, in odd pieces and of 5 MiB; a request of 20 MiB read slowly | that it took or wrote the bytes it says |
| SIGPIPE | every send has `MSG_NOSIGNAL`, and error 32 is a lost connection | `strace` sees no SIGPIPE | that the flag stops the signal |
| One time limit | made once, never renewed, and no wait starts after it | a byte each 20 ms, a server that never reads and one that never answers: all end at 1 s | that `poll` wakes on time |
| The clock | it is always `CLOCK_MONOTONIC` | nothing: the time of this machine was not changed | that it never goes back |
| The size | only 4 to the limit goes on, and nothing is asked for after a refused one | -1, 0, 3, 4, the limit, one more, the least int32; closed after 0, 2 and 4 bytes and in the middle | nothing |
| SIGTERM | with a signal in the answer of `poll`, no other byte moves | out in under 5 ms, while it sends, while it receives and while bytes keep coming; the signal is still pending | that `poll` shows the signal |

Two more things are only tested. The memory grows with what arrives, and not with the size that the server declares: with 2 GiB declared and 512 MiB allowed, the program lives. And the program ends: a proof of that needs a clock that moves.

**Turns made for nothing.** The maintainer's session had seen 1,033 turns in the last millisecond of a wait that was rounded down. With the rounding up, a silent server costs three calls to `poll`, `sendto` and `recvfrom` in all, for limits from 1 ms to 1 s. The calls to the clock don't enter the kernel, so `strace` does not count them.

**Broken on purpose**, 36 bugs, each alone in a copy of the module, judged by `bazel build`, all refused. A copy that was not broken passed. Five of the refusals came only from a name that had changed, so those bugs were planted again with the shape of the code kept, and refused for the right reason. The 36 are:

- **Calls:** no `MSG_NOSIGNAL`; no `MSG_DONTWAIT`, in `send` or in `receive`; the clock that can be set; one more call to the clock.
- **Time:** the wait rounded down; a wait above 2 ^ 31; the limit itself not taken as the end; the limit renewed after the size; a later limit for the size; `receive` with no limit; seconds that wrap around.
- **`poll`:** bytes that hide a signal; a signal ignored; `POLLNVAL` ignored; an empty answer that moves on; `POLLERR` alone waiting again; every move taken as sure.
- **Errors:** `EAGAIN` that always waits again, or never; `EINTR` that ends it; `EBADF` as a lost connection; `EPIPE` as a defect.
- **Bytes:** the same ones sent again; a part that was sent, or that came, taken as the whole; more asked for than is missing; the last byte of each part lost; the end of the stream taken as the end of the response; one byte less than declared.
- **Size:** 0 to 3 accepted; a negative one read as a big one; the limit itself refused; one byte over it accepted; the limit ignored; the four bytes read backwards.

**Breaking the tests too.** Four bugs were planted in the spec and in the code together, or where the proof says nothing, so that only the test could see them. That showed that two of the tests were worth nothing:

- **SIGPIPE.** Without `MSG_NOSIGNAL`, all the cases still passed. The first ones gave error 104, which comes with no signal. With a case for error 32, they passed again: every program in Rattle starts by ignoring SIGPIPE, as in Rust. So the flag is a second lock. The test now fails if `strace` sees the signal at all.
- **The rounding.** With the wait rounded down, a silence of 1 s passed, since Linux ends a long wait late, and that hides the last millisecond. The test now has limits of 1 to 5 ms, and fails at any wait of 0. In 6 runs, it caught the bug every time.

The other two, memory taken by the declared size and a `sendto` that blocks, were caught at once.

**The review.** `/ponytail-review` ran before the pull request, and found four things, all fixed:

- The contract of `ask` spoke only of its end. A body that sent the request forever, and never returned, passed the build. Now the contract also holds at each call, which the endless loop of pull request 5 needs too. The same body is refused. The spec only became stronger.
- This journal said that nothing moves after the time limit. The limit is checked before each wait, so one last call may come just after it.
- 39 proofs had no comment of their own, the same mistake as in pull request 2.
- An option of the test and some imports were not used.

**What got stuck.** The first version of the test hung: a server that never reads does not see the client leave. It was stopped after 3 min 33 s. All 34 cases now take under 3 seconds, four at a time. And the first check of the memory measured Python, and not the client, since a process starts with the peak of the one that made it.

In the last run of the checks, one case failed: a server that never reads ended at more than 1.1 s. It failed 10 times in 10 with the machine busy, and 0 times in 8 with nothing else running. The client was right: from its first call to its end it took 1.0 s each time. The test also counted the time that the program takes to make a request of 20 MiB, before the limit starts. Now it counts from the first call.

The CI refused the first push: `check_client.py` had no test of its own, and the coverage fell to 84%. The suite had not run on this machine before the push. Now a small client in Python takes the place of the proved one. The right one passes the 34 cases, and nine wrong ones are refused, each for its reason.

## Pull request 4: connect, and the first questions

2026-12-24. The client connects, checks that the broker can serve the partition, and asks where the log starts and ends. [Decision 25](../adr/0025-how-a-connection-opens-and-closes.md) has the rules.

**The spec came first**, and the approval changed it in five places: the `RST` after a socket connected to itself, the empty list of an old broker with error 35, port 0, the three answers of a `connect` that does not wait, and errors that say at which step it was. The last one came from a question of the maintainer: refused, no answer, and "opens and drops" have different causes.

**The proofs, the laws and the test program took 22 minutes**, from the commit of the spec to the next one. Of the goals, 41 needed an answer by hand. Five facts about the rules are proved with no code, and all count calls to `close`: a connection that opens has none, and every way that fails has exactly one, or none if Linux gave no socket. `locate`, which always ends the connection, has one too.

**What answers each question.** The tests are the 51 cases of `scripts/check_connect.py`, a fake broker on the same machine. `strace` gives the answers of Linux that no server can provoke, and `gdb` changes the answer of a `connect` that was really made:

| Question | Proved | Only tested | Assumed |
|---|---|---|---|
| `connect` never hangs | the socket has `SOCK_NONBLOCK`, `connect` is called once, and no wait starts after the 10 seconds | done at once, in progress, `EINTR`, and a server that never accepts: it ends in 10 s | that `poll` wakes on time |
| Which step failed | each error has its step and its API | refused, no answer, opened and dropped, and closed or reset at each of the three requests | that `SO_ERROR` is how it ended |
| One `close` on each error | exactly one, as the last call; a program that forgets the connection does not compile | 14,000 connections, 5,000 of them refused, with room for 32 descriptors: none left open | that `close` frees it also with an error |
| Connected to itself | its own address is compared, and `SO_LINGER` comes before the `close` | made to happen, and a server took the port at once | that `SO_LINGER` with 0 frees the port |
| The number of the response | compared in every request, from 1, one more each time | a wrong number in each of the three | nothing |
| Versions | the four are checked, and the error says the API and the versions | too new, missing, error 35 with versions and with none | what an old Kafka sends |
| Metadata | the error codes come before the rule of the leader | codes 3 and 5 with two brokers and no leader; two brokers, none, another leader | that one broker in the list is ours |
| ListOffsets | which offset is asked for, and that a second question comes only after a good first one | the start, the end, a negative one, an error in each | that the offset is the one of the log |

As before, that the client ends is only tested: a proof needs a clock that moves.

**With a real Kafka 4.4.0**, in a container made for this and removed: a missing topic gives code 3, a log with 4 records deleted starts at 4, an offset below it gives "4 to 10: 1 gone", and 2,000 connections in a row left no descriptor. The answer to an unknown version of ApiVersions is now in `testdata/`: error 35, with the versions 0 to 5.

**The strange case, connected to itself.** It can be made to happen: a client that tries a port of the range of Linux, with nobody there, gets it after some hundreds or thousands of tries. Only even ports did, since `connect` takes those first.

**Broken on purpose**, 51 bugs, each alone in a copy, judged by `bazel build`, all refused, and a copy that was not broken passed. Where the refusal came only from a name that had changed, the bug was planted again in another shape. One of them is still like that: a wait that ignores that the socket is ready. The 51 are:

- **Connecting:** a `connect` that waits; no `SOCK_CLOEXEC`; `EINTR` that ends it, or that calls `connect` again; an immediate success taken as an error; a refusal that goes on to the wait; no time limit; waiting for bytes and not for the connection; an error alone waiting again; trying forever.
- **After the wait:** `SO_ERROR` not asked, asked twice, or ignored; the name not asked, never the same, the same for any address, or compared with another port.
- **Closing:** no `close` after a failed `connect`, a failed request or a refused answer; two of them; one after a good answer; closing forever; `close` that does nothing; no `SO_LINGER`, or one that is off.
- **Errors:** a request told as a `connect`, and the reverse; another API; the number of the response not checked; the same number for every request.
- **Questions:** ApiVersions not asked; Fetch not checked; a version above the highest accepted; a range that nobody said; two brokers accepted; another leader; the leader before the code; a code below 0 accepted; another partition; the offset -1; the start asked twice; 100 seconds for each step; port 0.
- **The second decoder:** the lowest and the highest exchanged; a byte left at the end; an API left out; an empty list as an error.

**Breaking the tests too.** Three bugs were planted in the spec and in the code together, so that only the test could see them: no `RST`, `EINTR` that ends the `connect`, and 5 seconds in place of 10. It caught the three.

**The review.** `/ponytail-review` ran before the pull request, and found no wrong rule. It found 19 definitions with no comment of their own and some 30 imports that were not used, the same mistakes as before, now fixed. It also found that one bug of the list, trying forever, had been refused because of a mistake in planting it. It was planted again, and refused for the right reason.

**What got stuck.**

- The case of the socket connected to itself failed once: the server could not take the port. The client was right. A client of another case had that port by chance, and left it taken for a minute, as usual. The case now runs first, at a port that is free.
- The test said that the client closed twice. It was counting the socket that the test program opens at its end, to see that the descriptor is the same.
- A new capture in `testdata/` broke a test of the capture tool, which knew how many there were. The whole suite, run before the push, showed it.

## Pull request 5: the loop

2026-12-24. The client reads, hands the records over, waits, tries again and ends. [Decision 26](../adr/0026-the-loop-tries-again-tells-and-ends.md) has the rules.

**The spec came first**, and the approval added four things: a test of the greatest risk, from end to end; an interrupted wait that goes on; SIGTERM in the wait of a `TryAgain`; and a quota that says that it is one.

**The proof took 12 minutes**, from the commit of the spec to the next one, and was of no use yet. The contract of the loop said which system calls it makes. In Rattle, that forbids any function that makes others, such as one that writes to a file, and no test program could be written. Ten more minutes gave each function that calls Linux a second contract, with no list of calls. The loop uses this one. It says less than it seemed, as the end of this section tells.

**What answers each question.** The tests are the 40 cases of `scripts/check_run.py`, a fake broker on the same machine:

| Question | Proved | Only tested | Assumed |
|---|---|---|---|
| No record is passed over | each hand-over is exactly what a well-formed response to a request from that offset would give, and the saved offset only moves with an answer of the function | that the response is the one that Kafka sent; nothing lost, repeated or out of order, with the program killed | that Kafka sends all that it has, and that the function saved what it says |
| How long the waits are | the rule, for each fault | 100 ms to 5 s in a row; back to 100 ms only after a good Fetch; a quota of 1.5 s, and one of 90 s that waits 30 | that `poll` wakes on time |
| The 60 seconds of "does not exist" | the rule, for a time that the clock could give | that the time is the one that the clock gave; it stopped at about 61 s, and not when a lost connection or a good Fetch came between | that the clock goes on |
| SIGTERM is seen | a wait ends with the signal, if `poll` shows it | nine moments, from the `connect` to the wait of a `TryAgain` | that `poll` shows it |
| The program gets to know | that the wait of each event follows the rule, for some pace | that it is the wait that follows; one `close` and one event for each connection | nothing |
| Why it ended | only for refused settings | the reason, in each case | nothing |

**The greatest risk: an offset ahead of the data.** The test program writes the records and the offset to a new file, and then renames it over the old one, so the file has both or neither. A broker drops two connections of each three, with control batches in the log and a `TryAgain` in the middle of the records. The program is killed with `kill -9` and starts again from the offset in the file:

- **At random:** 977 kills in one run, over 135 whole logs and 1,192 connections, with the machine busy.
- **Before each system call:** 52 of them, one at a time, from the first `socket` to the last `rename`.

Nothing was lost, repeated or out of order. It is the program that dies, not the computer: what a power cut leaves in the file is not tested.

**The test was wrong, and a planted bug showed it.** The first version said that it killed the program before each of 21 calls. A program that wrote the offset before the records passed. `strace` counts the calls of each name apart, so asking for the 5th of any name killed at the first name that got to 5, and never at the `rename`. Now each kill has a name and a number, and that same bug is seen at 18 of them.

**Broken on purpose**, 42 bugs, each alone in a copy, judged by `bazel build`, all refused in the end. Where the refusal came only from a name, the bug was planted again in another shape. One bug passed at first: an error of the clock taken as 0. The rule of the 60 seconds took any time. Now it takes one that the clock could give, and the bug is refused, but only because the proof that is written no longer fits. The contract does not forbid it: another proof could make up the answer of the clock. The bugs are:

- **Offsets:** saved or asked moves with no answer; it is the one of all the records after a `Stop` or a `TryAgain`; it stays behind after a `Saved`; it is lost after a `Stop`; the next request goes from the old one, or from another number; the end of the log in place of the start; the start forgotten.
- **Records:** what is left after a `TryAgain` skipped, or all handed over again; the first one lost; one too many skipped; an empty list; a wrong start.
- **Settings:** partition -1 and offset -1 accepted.
- **Waits:** 50 seconds in place of 5; one that never grows; none at all; a quota with the usual wait, or with half of the time, or that stops; 6 seconds or two minutes in place of the 60; a count that goes on after another fault; half a second, or up to 60, for the function.
- **Ends:** a signal ignored in a wait or tried again; an error of the wait ignored; an error of the clock taken as 0, or another time in place of the one that it gave; a defect tried again; the socket connected to itself as an end; error 1 as any other code; a Fetch with no more time than Kafka may take.
- **The spec itself, weaker in five ways:** records allowed between what is saved and the next request; a step over a response that starts later; an offset that another response gave; a hand-over with records missing, or from a response that starts after it. One of these had been refused only because of a name when the spec was shown.

**Breaking the tests too.** What the proof says nothing about was broken in seven programs that it accepts, and the test caught all of them: the wait back to 100 ms after the connection, after ApiVersions, after Metadata, after ListOffsets and after a quota; the end told twice; and the offset written before the records.

**The review.** `/ponytail-review` ran before the pull request. It found that the text of `run` promised the reason of the end as if it were proved. The contract only has it for refused settings, and the text now says so. The usual tidying came before it: comments that were missing and imports that were not used.

**The review tried to fool the proof, and could.** The proofs passed, the tests passed, 42 planted bugs were refused, and the pull request was open. Then the maintainer's review did not break the code. It took the contract and looked for a lie that it would accept. It found a response that never existed.

- **How.** The contract with no list says that there can be calls to Linux that give this result. It does not say that they were made. So the review made them up: a clock, a wait, a `sendto`, and a `recvfrom` with the bytes of a response written in Python, with one control batch at offset 7. The proof took them, and offset 7 was passed over with nothing from Kafka.
- **What it broke.** Two laws said that no record is passed over if Kafka is honest. "Honest" was about every response that the contract allows, also the made-up ones, so it was false for any log with a record at that offset. A law that starts from something false proves nothing. The build passed all the same.
- **What changed.** Honest is now about each response that was used, one by one, and the two laws were proved again. The texts promised that the records came from Kafka and that the time came from the clock. Now they say what is proved, and leave the rest to the tests and to the reading of the code. The code did not change.
- **What stays.** `a_clock_that_nobody_read`, in `lemmas/LineLaws.antt`, proves that a clock that nobody read may give 0. It is there to show the limit of this contract.

A planted bug asks if this proof still fits another program. It does not ask if the contract accepts a lie. For that, someone has to try to prove the lie.

**What got stuck.**

- `strace` could not make the clock fail: the program reads it from memory that Linux shares, the `vDSO`, with no system call. `gdb` hides that memory at the start, and then the clock is a call as any other.
- A client that forgets its connection could not be planted: it does not compile.
- With the machine very busy, a case with a port where nobody listens failed: another program took the port between two steps of the test. Now there is only one step.
- After a log that ends in a control batch, the test waited forever: the function never receives that batch, so the offset in the file stays before it, as decision 17 says.

## Pull request 6: a real Kafka

2026-12-24. No proof says that the responses came from Kafka: the contract of the loop does not promise it. This pull request is where that is seen. `scripts/check_kafka.py` starts five brokers of Kafka 4.4.0 only for itself, runs the test program against them, and compares what it saved with what somebody else read: `librdkafka`, the client in C behind the Python package. Offset, time, key, value and headers must be equal, and each value has a random number, made in that run. The library of the client did not change, only two of its texts.

**A recon came before the spec**, with a Kafka to throw away. It changed the spec in three places: a batch larger than the window of the quota never comes; a real broker takes a batch whose records all have the delta 0; and records of an aborted transaction are handed over, which no decision said. The maintainer approved the spec with five additions. [Decision 27](../adr/0027-records-of-aborted-transactions-come-too.md) is new, and decisions [21](../adr/0021-how-long-to-wait-and-when-to-stop.md) and [23](../adr/0023-what-the-client-checks-and-hands-over.md) now say what was tested where they said what was read in the code. The real Kafka contradicted no decision.

**What was seen**, in 14 cases and about 80 seconds:

| Case | Result |
|---|---|
| A whole topic of 3,000 records, and one of 600 with the time of the log | Equal, with a batch above `partition_max_bytes` in each. 5 of 7 responses, and 1 of 3, ended in the middle of a batch |
| Kafka stopped or killed, with the client reading or waiting | Equal after eight outages, with a producer that never stopped |
| The client killed at random while the log grows | 689 kills, at 461 offsets, over 20,613 records: nothing lost, repeated or out of order |
| A quota of 10 kB a second | 300 kB in small batches came in 47 seconds. A batch of 200 kB did not come in 60, and came after the quota was raised |
| A message of version 2 | The bytes come as they are, the function stops at it, and a new run stops at the same offset |
| Every `offset_delta` 0 | The client stops, and goes on from the next offset by hand |
| An offset deleted, one that retention took, and one after the end | Error 1, with the right numbers. The end itself is no error |
| A topic that does not exist | Read if it is born after 20 seconds. If not, the client stops after 61, and creates no topic, on a broker that creates one for whoever asks |
| Transactions, and a compacted topic | Aborted and open records come, control batches do not. Holes and an empty batch change nothing |
| SIGTERM with the Fetch at the broker, 20 times | The program ends in 4 ms at most, with the right offset |
| `gzip`, `snappy`, `lz4` and `zstd` | The client stops and says that the batch is compressed. With `compression.type=uncompressed` in the topic, the broker decompresses, and all comes |

**Whose error is it?** After an outage, the client sees error 104, a connection that is dropped. The maintainer thought that it came from the proxy of Docker, which takes the connection before Kafka is up. So each outage ran twice, once through the proxy and once on the network of the host:

| | Through the proxy | On the host |
|---|---|---|
| First error, after a clean stop | Code 6 in Fetch, or a closed connection, from Kafka | the same |
| First error, after `kill -9` | Connection closed, since Kafka died | the same |
| While Kafka is down and coming back | 111 with the container stopped, then 104 or closed, from the proxy | only 111 |

The hypothesis was right. A client on the same machine as Kafka, with no container between them, would not see the 104 while Kafka comes back. At the moment of the kill, a connection may still be reset by Kafka itself. All of these errors are tried again, as decision 21 says.

**In a compressed batch, which offset is the right one?** If the good records before it were already saved, the client stops exactly at the batch. If all came in one response, nothing of it is handed over, and the error has the offset that was asked for, not the one of the bad batch. That is the rule of decision 23, "one fault, no record", and nothing is lost. Whoever looks for the batch has to look from that offset on.

**The records of a response come together.** With the messages of versions 1, 2 and 1 in three batches, the function still got the three in one call, since they came in one response. It stops at the second, saves nothing of the third, and is not called again.

**The test was wrong, once more.** The first version said that Kafka fell while the client was reading, and passed. It was not reading: the 300 records had gone out as one batch, so the client already had them all. What gave it away was the time, 173 seconds in place of 60, waiting for calls that never came. Now the records go in batches of 5, and the case itself checks that the client was in the middle of them.

**Broken on purpose.** Four bugs in the test program, which the proof accepts, and all were caught: a record lost, one repeated, one byte changed in the key of a header, and the offset written before the data. The format of the file changed, so `check_run.py` ran again: 40 of 40 cases, and the seven broken programs of pull request 5 are still caught. The CI cannot build the client. It runs the same 14 cases, with real brokers and a small client in Python, and 11 wrong copies of that client, which must each be refused.

**The review.** `/ponytail-review` found that the case of the kills could pass and show nothing: with a client that took 1.4 seconds to start, almost half of the kills came before it saved anything. Now the test counts the offsets where the client died, and not the kills. It also found that the script left its brokers running when it got SIGTERM.

**A change from the spec.** The spec said that `strace` would confirm that the Fetch had gone out and nothing had come back. A relay does it: a small program between the client and Kafka, which changes nothing and keeps the bytes of each way. It does not slow the client down, it shows the batches that were cut, and it works in the CI.

**What got stuck.** The first run in the CI failed in the case of the outages, through the proxy, after a clean stop. The client had saved exactly what was in the log. It was the producer of the test that did not send all of its records in 60 seconds. It did not happen again in 24 outages on the mini PC, 14 of them with little CPU, so the cause was not known then: the next section has it. `librdkafka` waits 60 seconds for a lost request, as long as the test did, so now it waits 10. If it fails again, the test says how many records were left, and the errors.

**What this does not show.** It is a test, not a proof. Not tested: a power cut, in the client or in the broker, which may lose records that the client already read and give their offsets to others; other versions of Kafka; more than one broker; a real network; a full disk; and days of running.

## After pull request 6: the producer that went mute

2026-12-24. **The test of our client found a defect in our producer.** The CI of `main` failed right after the merge of pull request 6, in the same case as the first time: Kafka stopped cleanly, 302 records in the log, and 324 that the producer of the test never sent.

**The hypothesis was wrong.** In pull request 6 we blamed a request lost in the proxy of Docker, for which `librdkafka` waits 60 seconds. This time there was no proxy, since the case was on the network of the host, and the wait was already 10 seconds. The list of errors was empty.

**The cause.** A Kafka that is stopping may answer Metadata with no brokers, and with nobody leading the topic. `librdkafka` 2.16.0 takes that as a good answer and removes the only broker that it knows. Then, depending on a race, it never connects again. Its internal log repeats `no usable brokers`, and the program is told nothing. It is [issue 5301](https://github.com/confluentinc/librdkafka/issues/5301) of the library, still open.

**What was seen**, on two machines:

| Where | How many went mute |
|---|---|
| Another machine, a real Kafka | 1 of about 680 |
| Another machine, a fake broker that gives that answer, busy CPU | 17 of 80, and none came back in about 6 minutes |
| The mini PC, a fake broker, busy CPU | 23 of 24, with no connection in 75 seconds |
| The mini PC, the same, idle CPU | 0 of 24 |

The first fake broker of the mini PC left at the first question of a new producer, and showed nothing, 0 of 80. The producer had to be writing already, and to get error 6 first, as with a real Kafka. The option of the library for this case, `metadata.recovery.rebootstrap.trigger.ms`, did not help. A new `Producer` in the same process always did.

**What it meant for the project.** The producer of the earthquakes could go mute after a restart of Kafka until somebody restarted it, with only a line in its log that Kafka did not have every event yet. Now it changes to a new `Producer` when 30 seconds pass with no answer ([decision 11](../adr/0011-confluent-kafka-for-the-producer.md)). On the mini PC, in the same race, 20 of 24 went mute. All 20 sent everything at the next reading, each message once. The maintainer's review did the same on another machine: 16 of 80 went mute, and all 16 sent everything at the next reading.

That undoes a choice of [Phase 1](phase-1.md): a message with no answer stayed on its way, so as not to go twice. Now it may go twice, and the consumer has to ignore the second, as it already had to after a restart.

**The tests.** That it goes mute is a race, so no test waits for it. A fake broker refuses everything until there is a second producer, and another keeps its answer until the first one is gone. Both tests fail with the code of before. In `check_kafka.py`, if the producer of the test goes mute, a new one writes and the case says so. The log still has to end with a record written after the outage, and the client still has to have exactly what is in the log.

**What is not proved.** The CI does not keep the internal log of the library. There the signs are the same, but nobody saw the cause. Nothing about the producer has a proof, and the race was only seen in tests.

## Pull request 7: the end of the phase

2026-12-24. Lab notes, in order.

**The blind spot is larger than we wrote.** [Decision 22](../adr/0022-where-the-client-connects-and-starts.md) spoke of a topic that is deleted and made again. The maintainer's review of pull request 6 saw the same when Kafka loses the end of the log. Both were repeated here before a word was written, three times each, always with the same result:

| | While the log is shorter than the saved offset | After it grows past it |
|---|---|---|
| Topic made again, saved offset 5 | 3 records: error 1, `out of range 0 to 3` | 8 records: only those at 5, 6 and 7 came, with no warning |
| Log cut from 10 records to 8, saved offset 10 | Error 1, `out of range 0 to 8` | 4 more: those at 10 and 11 came. The new ones at 8 and 9 never did |

The log was cut by hand, with Kafka killed, and Kafka accepted the file. It looks like a power cut, but it is not one.

**Left for Phase 5.** The consumer has to decide what it does about this blind spot, since its offset is in PostgreSQL and may outlive a Kafka that was made again. The producer has a part in it too: it remembers in memory what Kafka confirmed. If Kafka then loses the end of the log, the producer does not send those events again until it is restarted. That comes from reading its code. Nobody tested it.

**The audit.** `/ponytail-audit` of the whole project found no bug in the client, and eight other things, all fixed here:

1. Decisions 19 and 20 spoke of default values. The client has none: whoever uses it writes them all. The decisions now call them recommended. The code did not change.
2. Decision 17 said that the loop never ends. Since decision 26 it does.
3. The READMEs, the home page and the architecture said that there was no client yet.
4. The text of `ask` waited for a type that exists since pull request 4.
5. Thirty-one imports in the proofs of Phase 2 were not used. Without them, everything still proves.
6. Five definitions of the codec had no comment of their own.
7. The metrics had 10 lines too few in the proofs of the client, and a sum of planted bugs that did not add up. It is now the sum of the lists of this page.
8. `check_kafka.py` said that it takes two minutes. It takes about 80 seconds.

**A test that let a bug pass.** The review of the fix of the producer planted one more: a second `Producer` made with only the address, so with no idempotence. The tests passed. Now the test compares the settings of the two, and refuses it.

**From empty caches,** with 4 jobs, everything in `rattle/` took 6 min 19 s to prove, and 2 s to test. The two folders took 16 GiB. In Phase 2 it was 5 min 46 s and 2 s, without the client.

## The whole phase

From the merge before each pull request to its last commit. The time includes the wait for the maintainer to approve each spec.

| # | What | Start, UTC | Last commit | Time |
|---|---|---|---|---|
| 1 | The recon and the decisions | 16:11 | 17:05 | 54 min |
| 2 | The rules, with no IO | 17:09 | 17:46 | 37 min |
| 3 | A whole message, out and in | 17:50 | 18:42 | 52 min |
| 4 | Connect, and the first questions | 18:49 | 19:44 | 55 min |
| 5 | The loop | 20:03 | 22:06 | 2 h 04 min |
| 6 | A real Kafka | 22:17 | 23:23 | 1 h 06 min |
| | The producer that went mute | 00:55 | 01:43 | 48 min |
| 7 | The end of the phase | 01:46 | | |

In all, about 7 h 15 min for the first seven lines.

| | `client` |
|---|---|
| Program | 2,538 |
| Tests in Rattle, and the three programs for the tests | 968 |
| Specification | 1,670 |
| Proof | 4,979 |
| Broken on purpose, refused by the proof | 164 |
| Broken on purpose where the proof says nothing, caught by the tests | 18 |

**What the proofs did not catch**, and who did:

- **Records passed over after a `TryAgain`.** The first contract of the prototype only asked for offsets in range. A planted bug showed it.
- **A request sent forever.** The contract of `ask` spoke only of its end, and a body that never ends passed. The review found it.
- **A response that never existed.** The contract of the loop accepts one that the proof made up, and two laws started from something false, so they proved nothing. The maintainer's review found it. The laws were fixed, and the limit of the contract stays, written down.
- **A topic made again, or a log cut short.** The client cannot see it, and no contract could: it is about Kafka, and not about our code. The recon read the first in the protocol, and the review found the second.
- **A producer that goes mute.** It is in Python and has no proof. The tests of the client found it, by failing for the wrong reason.

And the tests were wrong too, at least five times: a kill that came before every call but some, a wait rounded down that nobody saw, a client that was idle when it should have been reading, kills before anything was saved, and settings that nobody compared. What showed them was a bug planted against the test, the review, or a time that made no sense.
