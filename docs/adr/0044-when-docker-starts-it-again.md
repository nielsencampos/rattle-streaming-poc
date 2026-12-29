# 44. When Docker starts the consumer again

**English** · [Português (Brasil)](0044-when-docker-starts-it-again.pt-BR.md) · [Español (Latinoamérica)](0044-when-docker-starts-it-again.es-419.md)

**Accepted**, on 2026-12-25 · [All decisions](README.md)

## Context

The consumer runs as a service. If it dies, somebody has to start it again. But a wrong password has to stop it for good, and Docker does not know why a program ended: it only sees the exit code. With `restart: always`, the wrong password would be tried without end.

The Kafka client and the function already wait and try again by themselves, for everything that passes. So, when the program decides to leave, starting it again does not help.

Programs that only sleep or leave were tried with Docker 29.10.2, once each, with `restart: on-failure`:

| What happened | What Docker did |
|---|---|
| Left with code 0 | Nothing |
| Left with code 1 | Started it again, 6 times in 4 seconds |
| Docker stopped and started, with the program running | Started it again |
| Docker and the program killed, and Docker started | Started it again |

## Options

- **`always` or `unless-stopped`.** They start the program again after any end.
- **`no`.** A program that is killed stays down.
- **`on-failure` with a limit.** A wrong password is still tried a few times.
- **`on-failure`, with code 0 for each end that the program chose.**

## Decision

`restart: on-failure`. The program leaves with code 0 after SIGTERM, and also when it stops for good: a wrong password, a configuration that is refused, an unknown version, another log. The last line of its log says which one it was, as an error. Any other code means that it did not choose to leave: it was killed, or it broke.

**The image** is made by a `Dockerfile` of this repository, with the program that was compiled and proved outside GitHub ([decision 8](0008-proofs-run-outside-github.md)). At first, it was only used on the computer where it was made, and before the end of Phase 5 it became [public](../consumer.md). It runs on the network of the computer, since the clients only connect to `127.0.0.1`. The configuration comes in environment variables, with no password in the image.

## Consequences

- Whoever looks only at the exit code does not see that the consumer stopped because of an error. The log says it, and so does a container that is not running.
- A program that breaks each time it starts is started without end, and Docker waits longer each time.
- Whoever sees the environment of the container sees the password. On this computer, that is who can already read `.env`.
- The consumers of Phase 7 may use the same variables, the same network and the same rule of the exit code, so that only the image changes.
- The table above was not made with the consumer, nor with a computer that really started again. Phase 5 tests the consumer itself: a wrong password has to give one connection in the log of PostgreSQL, and no more.
