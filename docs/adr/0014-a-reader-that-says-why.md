# 14. A reader that says why, and varints that refuse extra bits

**English** · [Português (Brasil)](0014-a-reader-that-says-why.pt-BR.md) · [Español (Latinoamérica)](0014-a-reader-that-says-why.es-419.md)

**Accepted**, on 2026-12-23 · [All decisions](README.md)

## Context

Every Kafka message is read from bytes that came from the network. The proofs have to say that a decoder ends, never panics and never reads past the end, whatever the bytes are, and that a size from the network cannot make it ask for memory. The codec writes no log, but the consumer of Phase 5 will, so an error has to say what went wrong. `rattle/wire` is the base that the codec stands on, so its shape is hard to change later.

## Options

- **A reader struct with a position.** Each function needs an invariant about the position, and the proofs talk about indices.
- **A function per value on `&mut &[u8]`**, that moves the slice past what it read. Rattle's zlib example reads the same way, and its library proves `split_first_chunk` and `split_at_checked`. It can give an `Option`, or a `Result` with an error type.
- **For the varints, Kafka's exact behavior**, which drops the bits above 32 or 64 in the last byte, or **refusing those bits**.

## Decision

- Each reader takes `&mut &[u8]` and gives `Result<T, Error>`. Its contract is a parser in AnTT: `result leaving input.new ≡ spec input.old`, so the spec also says which error comes, with which values.
- `Error` has one case for each failure: `Short` with the bytes needed and the bytes left, `VarintTooLong`, and `VarintTooLarge` with the bits. No case says only "invalid". The caller knows where its input started, so it adds the position, and the codec adds the field.
- `read_bytes` gives a part of the input and copies nothing. A size from the network larger than what is left is `Short`, and costs no memory.
- Each writer adds to a `Vec<u8>`, which grows as needed, so there is no end to pass. Requests are small.
- A varint with bits above 32 (64 for a varlong) is refused. No value that Kafka writes has them, so this refuses only bytes that no Kafka sends.
- The round trips are lemmas in `rattle/wire/lemmas/`, so the codec can use them.

## Consequences

- The contracts of `wire` needed no answer by hand, with `Option` and then with `Error`. The default tactic proves them, with three lemmas added.
- The codec turns a `wire` error into its own, with the position and the field, such as an expected and a computed CRC.
- Our decoder refuses a few byte strings that Kafka's own decoder accepts. A test shows one.
- A writer can run out of memory, as any `Vec` can, and nothing proves otherwise.
