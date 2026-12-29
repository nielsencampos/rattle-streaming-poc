# Decisions

**English** · [Português (Brasil)](README.pt-BR.md) · [Español (Latinoamérica)](README.es-419.md)

An ADR (architecture decision record) is a short note about one decision: the context, the options, what was chosen and what it costs. A decision can change. Then the old page stays, says which one replaced it, and the new one gets the next number.

| | Decision |
|---|---|
| 1 | [Raw system calls and pure codecs](0001-raw-system-calls-and-pure-codecs.md) |
| 2 | [One flexible Kafka API, and three simple ones](0002-kafka-api-versions.md) |
| 3 | [SCRAM-SHA-256, written in Rattle](0003-scram-written-in-rattle.md) |
| 4 | [The extended protocol, without COPY](0004-extended-protocol-without-copy.md) |
| 5 | [The offset lives with the data](0005-the-offset-lives-with-the-data.md) |
| 6 | [An event may change its ID](0006-an-event-may-change-its-id.md) |
| 7 | [Chosen MCP tools, and no free SQL](0007-chosen-mcp-tools-and-no-free-sql.md) |
| 8 | [The proofs run outside GitHub](0008-proofs-run-outside-github.md) |
| 9 | [A site made from the texts where they are](0009-a-site-made-from-the-texts-where-they-are.md) |
| 10 | [Alembic, with plain SQL](0010-alembic-with-plain-sql.md) |
| 11 | [confluent-kafka for the producer](0011-confluent-kafka-for-the-producer.md) |
| 12 | [A binary message of our own](0012-a-binary-message-of-our-own.md) |
| 13 | [Two feeds: the day and the week](0013-two-feeds-the-day-and-the-week.md) |
| 14 | [A reader that says why, and varints that refuse extra bits](0014-a-reader-that-says-why.md) |
| 15 | [The codec follows Kafka's own readers, and is tested with a real broker's bytes](0015-the-codec-follows-kafkas-readers.md) |
| 16 | [The codec reads every batch, and the client chooses what to hand over](0016-the-codec-reads-all-the-client-chooses.md) |
| 17 | [The function says how far it saved](0017-the-function-says-how-far-it-saved.md) |
| 18 | [The client reports what happens, and writes no log](0018-the-client-reports-what-happens.md) |
| 19 | [Checkpoints that Kafka itself waits for](0019-checkpoints-that-kafka-waits-for.md) |
| 20 | [A limit on each response, above any valid batch](0020-a-limit-on-each-response.md) |
| 21 | [How long to wait, what to try again and when to stop](0021-how-long-to-wait-and-when-to-stop.md) |
| 22 | [Where the client connects, and where it starts](0022-where-the-client-connects-and-starts.md) |
| 23 | [What the client checks in the records, and what it hands over](0023-what-the-client-checks-and-hands-over.md) |
| 24 | [How the bytes of a message go out and come in](0024-how-the-bytes-of-a-message-move.md) |
| 25 | [How a connection opens, fails and closes](0025-how-a-connection-opens-and-closes.md) |
| 26 | [The loop tries again, tells what happens, and ends](0026-the-loop-tries-again-tells-and-ends.md) |
| 27 | [Records of aborted and open transactions come too](0027-records-of-aborted-transactions-come-too.md) |
| 28 | [COMMIT goes alone, after every answer](0028-commit-goes-alone.md) |
| 29 | [One command for each row, sent in groups](0029-one-command-per-row-in-groups.md) |
| 30 | [Which errors of PostgreSQL pass by themselves](0030-which-errors-of-postgresql-pass.md) |
| 31 | [One library for the socket of both clients](0031-one-library-for-the-socket.md) |
| 32 | [No password in the tests, until SCRAM](0032-no-password-in-the-tests-until-scram.md) |
| 33 | [A message that we do not know stops the client](0033-a-message-we-do-not-know-stops-the-client.md) |
| 34 | [Only our COMMIT ends the transaction](0034-only-our-commit-ends-the-transaction.md) |
| 35 | [A signal does not stop a save, and a question is a SELECT](0035-a-signal-does-not-stop-a-save.md) |
| 36 | [With a password, only a server that signs](0036-only-a-server-that-signs.md) |
| 37 | [A limit on the iterations, and the key done once](0037-a-limit-on-the-iterations.md) |
| 38 | [Linux gives the random number of each login](0038-linux-gives-the-random-number.md) |
| 39 | [What is refused, and what stops the consumer](0039-what-is-refused-and-what-stops.md) |
| 40 | [A large response is saved in parts](0040-a-large-response-is-saved-in-parts.md) |
| 41 | [The consumer recognizes the log where it stopped](0041-the-consumer-recognizes-the-log.md) |
| 42 | [After "not known", the offset is read first](0042-after-not-known-read-the-offset.md) |
| 43 | [An old ID always points to the current one](0043-an-old-id-points-to-the-current-one.md) |
| 44 | [When Docker starts the consumer again](0044-when-docker-starts-it-again.md) |
| 45 | [One event, one line, and a line may be lost](0045-one-line-that-may-be-lost.md) |
| 46 | [The first defect gives the reason](0046-the-first-defect-gives-the-reason.md) |
| 47 | [A row that is already there sends the consumer to the offset](0047-a-row-that-is-already-there.md) |
| 48 | [How the consumer in Python sees time and errors](0048-how-python-sees-time-and-errors.md) |
| 49 | [How the consumer in Python reads Kafka](0049-how-python-reads-kafka.md) |
| 50 | [The proof is against how a message is written](0050-the-proof-is-against-how-a-message-is-written.md) |
| 51 | [How the consumer in Go sees PostgreSQL](0051-how-go-sees-postgresql.md) |
| 52 | [With no broker and no error, the client tries again](0052-no-broker-and-no-error.md) |
| 53 | [How the consumer in Go reads Kafka](0053-how-go-reads-kafka.md) |
| 54 | [Each defect is defined alone](0054-each-defect-is-defined-alone.md) |
| 55 | [The client asks not to read whole tables, as it enters](0055-the-client-asks-not-to-read-whole-tables.md) |
| 56 | [The proof says which commands a part has, and the tables test the SQL](0056-the-proof-says-the-commands-the-tables-test-the-sql.md) |
| 57 | [The database and the client of Kafka have two offsets](0057-the-database-and-the-client-have-two-offsets.md) |
| 58 | [One command for the rule of the IDs](0058-one-command-for-the-rule-of-the-ids.md) |
| 59 | [The 8 seconds are of the whole try](0059-the-eight-seconds-are-of-the-whole-try.md) |
| 60 | [The two offsets of a row follow each other](0060-the-two-offsets-follow-each-other.md) |
| 61 | [What the program carries to the next part](0061-what-the-program-carries-to-the-next-part.md) |
| 62 | [General plans for the consumers, for the comparison](0062-general-plans-for-the-consumers.md) |
| 63 | [An image with the compiler, to repeat the proofs](0063-an-image-with-the-compiler.md) |
| 64 | [PostgreSQL writes the answer](0064-postgresql-writes-the-answer.md) |
| 65 | [Each server checks the values, and decimals are texts](0065-each-server-checks-the-values.md) |
| 66 | [A question is repeated once](0066-a-question-is-repeated-once.md) |
| 67 | [A connection has many questions, chosen by their names](0067-many-questions-by-their-names.md) |
| 68 | [Rattle reads JSON with no limit of depth](0068-json-has-no-limit-of-depth.md) |
| 69 | [JSON is written from values that are always good](0069-json-is-written-from-values.md) |
| 70 | [Which error of MCP comes first, in Rattle](0070-which-error-comes-first.md) |
| 71 | [The answers of MCP are specified by what a reader finds](0071-an-answer-is-what-a-reader-finds.md) |
| 72 | [When the MCP server in Rattle leaves](0072-when-the-mcp-server-in-rattle-leaves.md) |
| 73 | [Nothing that runs changes in Phase 7](0073-nothing-that-runs-changes.md) |
