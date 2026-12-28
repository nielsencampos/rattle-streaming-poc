# 1. Raw system calls and pure codecs

**English** · [Português (Brasil)](0001-raw-system-calls-and-pure-codecs.pt-BR.md) · [Español (Latinoamérica)](0001-raw-system-calls-and-pure-codecs.es-419.md)

**Accepted**, on 2026-12-23 · [All decisions](README.md)

## Context

The clients need TCP. In Rattle, a call to C is an axiom, and one false axiom voids every guarantee. The standard library has `TcpStream`, but no contract says which bytes it moves.

## Options

- **C sockets.** Known to everybody, and nothing about them is proved.
- **`std::net::TcpStream`.** Comfortable, but its functions have to be `#[unconfined]`, and a claim about bytes stops there.
- **`std::os::linux`.** One function per system call. Each contract states the bytes that were sent and received.

## Decision

We use `std::os::linux`, in a thin layer that only opens, reads, writes and closes. Everything else, the codecs and the state of each session, is pure code: bytes in, bytes out. Pure code can be `#[total]`, so it never panics and always ends.

## Consequences

- The hard proofs never touch the network, and the codecs can be tested without a server.
- Partial reads, partial writes and interrupted calls are ours to handle.
- Code that does IO cannot be total. Nothing proves that the network answers.
- [Decision 26](0026-the-loop-tries-again-tells-and-ends.md) changed a part of this: the loops above the thin layer are `#[unconfined]` too, and their proofs say nothing of the calls.
- The minimal example, [`rattle/here`](../../rattle/here/src/main.rt), was proved on 2026-12-23.
