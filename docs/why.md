# Why this project

**English** · [Português (Brasil)](why.pt-BR.md) · [Español (Latinoamérica)](why.es-419.md)

This page is an opinion: the bet behind the project, and not a result of it.

## The bet

The languages of today were made for people to write and to read. When an AI writes most of the code, the question changes. It stops being "is this easy to write?" and becomes "how do I trust what was written?". An agent can write a thousand lines faster than a person can review ten.

A language with contracts and proofs has an answer. The contract says what must happen, the AI writes the code and the proof, and the compiler refuses one that does not hold. The person reviews the intention, and not each line.

This is good for people who write code too. A contract is a specification that cannot grow old in silence, since the code has to agree with it each time it is built.

The maintainer puts it this way:

> I trust it, as long as there is code and docs, and I can check them.

## Why Rattle

Rattle puts the code, the contract and the proof in the same language, and takes the proof down to the executable. It is a research preview, with no maintenance, and it may never become a product. The bet is on the idea, and not on this language. If the idea comes to Rust, to Python or to a language that does not exist yet, knowing how to write a contract will still be useful.

## The symbols

The proofs have symbols that no keyboard has, such as `ℕ`, `≡` and `⊥`. For most programming languages this was a bad trade: a symbol is read many times, but somebody has to type it first, so code settled for what the keyboard has. When the AI types, that cost almost disappears, and what is left is how well it reads.

Two lines of our [first proof](../rattle/here/specs/Lib.antt), about the exit code 0:

```text
Exits zero [ _, _, _, reply ] = bytes_read reply ≡ greeting
Exits zero _ = ⊥
```

They say: to exit with 0, four calls were made, and the bytes that the last one read are equal (`≡`) to the greeting. To exit with 0 in any other way is impossible (`⊥`). The symbols still have to be learned, but they are few, and they are the same ones that mathematics uses.

## What could prove the bet wrong

- **The contract may be wrong.** A proof says that the code does what the contract says, and not that the contract is what we wanted. Somebody still has to read it.
- **The world is outside.** No proof covers the network, the disk, Kafka or PostgreSQL. It covers what our code does with what they answer.
- **The cost may be too high.** Building the compiler takes hours, and a proof may be much longer than the code. This project measures both.

This is a laboratory. There is no right or wrong here, only an experiment and what was observed. So the project does not try to show that the bet is right. It builds something real, with a stream of real data, and writes down what the proofs gave and what they cost. The [journal](journal/phase-0.md) has the story of each phase, and the [plan](plan-1.0.md) says what the proofs will and will not say.

## The motto

> In IT nothing is impossible. It only takes longer, and more workarounds.

A workaround, in the maintainer's formal definition, is "a technical artifice of deviation". Here each one that matters becomes a [decision](adr/README.md), with its reason and its price. From then on it is a documented architectural decision, under known constraints.
