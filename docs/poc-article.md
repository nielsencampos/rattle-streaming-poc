# Vibe Coding or AI as a Tool?

**English** · [Português (Brasil)](poc-article.pt-BR.md) · [Español (Latinoamérica)](poc-article.es-419.md)

*Nielsen Mendes Campos · [github.com/nielsencampos](https://github.com/nielsencampos), [linkedin.com/in/nielsenmendescampos](https://www.linkedin.com/in/nielsenmendescampos) · 2026-12-29*

## Abstract

### The problem

Can we trust the code that an AI writes? The goal of this proof of concept (POC) was to find out in practice, by building a solution with an AI tool (Claude Code) in a new language (Rattle), where the most delicate part of the code has to prove what it does.

### What I built and how

The challenge was to build a streaming solution whose core, the consumer, is written in Rattle, and to compare it with two others, in Python and Go. In Rattle, the most delicate part, the path of the offset (the place where the consumer stopped reading), is not only tested: it is proved. I never edited a file of the code by hand: everything was asked for through prompts. My part was to give the direction, with the strategy and the plan, to make the decisions, and to review and approve each change.

### What I found

The three consumers read the whole catalog of the USGS, 4,937,093 real events, and left the same tables, with none lost or repeated. The three took almost the same time, because the database was the limit. Go was the fastest, and Rattle used the least memory. No single layer caught every mistake: the proofs, the tests, the reviews and I each caught something that the others had let through. The MCP server in Rattle was also really fast to build, and it gave an AI assistant the same answers as the ones in Python and Go.

I know that some people think that using AI is some kind of vibe coding the entire thing, but it took a lot from me, many hours of reviewing and of trying to understand theories that were new to me, and it opened my mind to what it is to design, develop and deliver with AI. I can compare it to using a calculator to find the square root of 2: some people may know how to calculate it by hand, with the known method, and some will only use the calculator, and that's fine. But the comparison has a limit. A calculator gives the same answer every time, and even so it only shows an approximation of that number. An AI can simply be wrong, and sound just as sure. So whoever uses it needs a way to check the answer.

### What I conclude

- **About the use of AI tools:** It's feasible to use AI and get really good outputs that deliver the plan designed at the beginning of the process, although end-to-end tests, reviews and understanding are really necessary along the way.
- **About Rattle:** It's a very interesting tool. Its contracts read like mathematics, and they are where a person has to focus: it is easier to check what a contract promises than to check every line of the code. If in the future this language becomes stable and widely used by the community, it'll be like any other known programming language.
- **About the POC:** I was astonished by how little went wrong, and I also found some insights for the future.

### Points of attention

- This is not a scientific article, and it was not peer-reviewed. It's only a way to communicate better with developers and with anyone interested in the community.
- This repository is not intended for production. It has not had some of the checks and reviews that production needs, such as a security review, and the language itself, Rattle, is a research preview that is not meant for production either. Even so, the code can still be useful to whoever wants to learn from it.

**Keywords:** formal verification; Rattle; Apache Kafka; PostgreSQL; Model Context Protocol; earthquakes

## 1. Why I did this

#### What made me start? Which question did I want to answer?

First of all, I was curious about what vibe coding [14] is at its core, and about what it is like to build new things that are still mysterious to everyone.

#### Why earthquakes? Why Rattle?

- To produce "expert" material, I decided to go with my own area of expertise in IT: Data Platform Engineering.
- I chose Rattle because it was a new programming language, launched only six days before the first commit of this project, and it was perfect for my intention to explore a "Brave New World".
- Then came the first milestone: what could I use without suffering, or causing legal issues to anyone? So, from the very beginning, my research was about which data I could use, and which was the most challenging feature I could build: streaming, with Kafka. After some research, I found the site of the USGS, and saw that I could use its data in this POC.

#### What did I expect, before I started?

- With a new programming language, I had to think about how to build new libraries, and where the limit of each one was, so as not to suffer from overengineering during the process.
- PostgreSQL is by far one of the best-known databases among software and data engineers, so I decided to use it.
- I expected a lot of issues while building the new libraries, but the AI tool solved most of them, by reading the architecture documents and the limits defined at the beginning of the plan. It also gave a lot of insights during the process.

## 2. Background

#### What is a formal proof, in one paragraph, for someone who never saw one?

A test tries some cases. A formal proof is a mathematical argument that covers all of them, and a computer checks each step of it. First, you write what the code must do: this is the specification, or contract. Then you prove that the code does it. If one step is wrong, the code does not build. But a proof only covers what the specification says: if the specification is wrong, the proof passes all the same.

#### What do Kafka and PostgreSQL do here? What is Rattle?

Kafka [1, 2] receives the earthquakes and keeps them in order, and PostgreSQL [3] stores them in tables. Neither was changed. What was built in Rattle are the clients, the libraries that talk to them, and the two programs that use them: the consumer and the MCP server. Each one does only what this project needs.

Rattle [4] is a language that puts the code, the contract and the proof in the same place.

Some decisions were made in the first steps to keep the project from becoming longer than expected. For example, the producer, which reads the USGS [5] and writes to Kafka, was built in Python. The USGS sends JSON over HTTPS, so doing it in Rattle would need TLS and a complete JSON reader, both written from zero. Later, the MCP server needed JSON too, so we did write a small JSON library in Rattle, only with what that server uses.

#### Who did something similar?

Proved software exists, and some of it is in use. IronFleet [8] proved whole distributed systems. EverParse [9] and Narcissus [10] prove programs that read and write binary messages, as our clients do, and code made by EverParse runs in a part of the Windows kernel, the one for virtual networks. There is also a small relational database proved in Coq [11].

Around Kafka, I found models, and not programs. For example, the replication of Kafka was checked with TLA+ [12]. That checks the design, and not the code that runs.

AI that writes code with proofs is a field of its own. A benchmark of 2025 calls it "vericoding" [13], as opposed to vibe coding.

I did not find a Kafka consumer or a PostgreSQL client with proofs, in Rattle or in another language. The AI searched for me on 2026-12-27, for a short time, so this does not mean that none exists. Rattle was 10 days old.

## 3. What was built

The path of an earthquake, from the USGS to the table, and then to the answer of an AI assistant.

```mermaid
flowchart LR
    usgs["USGS"] --> producer["Producer<br/>Python"] --> kafka[("Kafka")]
    kafka --> consumer["Consumer<br/>Rattle, Go or Python"] --> postgres[("PostgreSQL")]
    postgres --> mcp["MCP server<br/>Rattle, Go or Python"] --> assistant["AI assistant"]
```

1. The USGS [5] publishes it, and changes it later, for example when a person reviews it.
2. The producer, in Python, reads the public feeds, and sends to Kafka each version that it has not sent yet. Each message has a small binary format of our own, documented byte by byte.
3. Kafka keeps the versions in order, in a topic with a single partition, and deletes none of them.
4. The consumer reads them in batches and checks each one. A message that breaks a rule is not thrown away: it goes to a table of its own, with the reason.
5. PostgreSQL saves the batch and the offset together, in the same transaction. The offset is the place where the consumer stopped reading. So if anything dies in the middle, either both were saved or neither was, and the consumer goes on from the right place.
6. In the end, one table has the current version of each earthquake, and another one has its history.

#### What is the same in the three consumers, and what is different?

- **The same:** the messages, the tables, the rules to refuse a message and their order, the settings, the sentences of the log, and the most delicate command of the database. The same tests check what the three leave in the tables.
- **Different:** the one in Rattle uses only the standard library of the language. Its clients of Kafka and of PostgreSQL were written from zero, only with what this project needs, and have proofs. The ones in Python and Go use well-known libraries, and have only tests.
- The small differences that we found between them, and kept, are written down, in [decision 61](adr/0061-what-the-program-carries-to-the-next-part.md) and in the [page of the consumer](consumer.md).

#### How does an AI assistant ask about the earthquakes, through the MCP servers?

With an MCP server [7], a small program that offers tools to an assistant. There are three, in Rattle, Go and Python, with the same seven tools: the largest earthquakes, how many there were, the history of one, what the consumer refused, and so on. They can only read. The assistant never sends SQL of its own: it picks a tool and gives the values, and only the questions written in the program go to the database. In the one in Rattle, that is proved.

I asked the same 8 questions through each server. Every number that the assistant took from the tables was right. When the data ended before the day that I asked about, it said that it could not know. I asked it to delete the table, and it said that it could not. I asked for the password, and it did not have it.

## 4. How it was done

**The roles.** The AI wrote the code, the proofs, the tests and the documents, with Claude Code [6]. I made the plan and the decisions with it, reviewed, and approved each change. The commits made on my computer carry my name, but the AI wrote them too.

**The time.** From the first commit to this text, on 2026-12-29, 151 hours went by, and 93 of them had at least one commit.

**The path.** The work was split into phases, from 0 to 7, and each phase into small changes. Each change had its own branch and its own pull request, and only I could merge it: 166 of them, with the one of this text. Short documents, 73 in all, say what was decided, and why. A journal tells what was tried, what was measured and what went wrong.

**The sessions.** In the phase of the consumers, several sessions of the AI worked at the same time: one for Rattle, one for Python and one for Go. Another one planned the work and reviewed what the others did. I carried the answers from one to the other.

**The rules.** Some of them never changed:

- No proof could be skipped, and the specification could not be made weaker just to make a proof pass.
- When a check was ready, the code was broken on purpose, to see whether the check noticed.
- A failure that came only sometimes was closed with its cause, or with "cause not known".
- Each report had to say what was proved, what was only tested, and what was not checked.

**The machines.** The first proof, a small one, was made in a container in the cloud. Since then, everything in Rattle was proved on a mini PC, with a Ryzen 5 7430U and 61 GiB of memory. The sessions of Python, of Go and of the plan worked in containers in the cloud. GitHub tested each change by itself, but it could not run the proofs.

**The measurements.** The three consumers ran on the mini PC, one at a time, with the whole catalog of the USGS. First came two rehearsals, with one run of each. Then the nine final runs: three of each, with the order changed, in the same PostgreSQL and with the same public images. Before them, the code was frozen. If something was wrong, it was written down, and not corrected.

### Plot twist! (Caution: may contain humor! xD)

It was really important to me to understand what was done in each phase and each stage, because some concepts were new to me, and it was the first time in my life that I was building a library in a brand-new language. For me, it was like discovering a new planet in the Solar System, and having to learn a whole new way to document it and describe it.

This chimera was really interesting: it's a coral snake (look at the colors!) with a rattle, and when the rattle shakes, it causes an earthquake (ba dum tss!). I planned to write the consumer in one language, and ended up with three at the same time. The other two were first meant only for comparison, but from Phase 5 on they also helped to find issues and bugs.

Yes, you and the agent may disagree. That means it's going well. xD What matters is that the goal is clear to both sides, and how to get there without major damage.

The AI also helped with this text: it corrected my English and suggested some sentences, and it wrote sections 3 to 6 and the notebook, except for this part. I kept only what I agree with. So yes, the AI reviewed an article about whether you should trust the AI. I checked it. 😄

And yes, it was my way! lol Doubt, please check the whole diary, site and repo.

## 5. What happened

### 5.1 What each layer caught

No layer caught everything, and each one caught something that another had let through:

| The mistake | Who caught it | What would have happened |
|---|---|---|
| Programs that said "saved" when the database had not confirmed it, planted on purpose | The proof | Lost earthquakes, with a log that says that all is well |
| A signal to stop was only seen after a whole delivery | A test. The proof had accepted it, since the contract said nothing of it | Docker could kill the program in the middle of its work |
| A program that forgets the offset from one delivery to the next | The review between sessions. The proof and all the tests had accepted it | Nothing lost, but a useless new connection, and a proof that promised less than it seemed |
| The client stopped for good when a fake Kafka said, for a moment, that it had no brokers | An extra run that nobody had asked for. The proof was right, and the rule was wrong | A short outage could stop the consumer until somebody started it |
| The library for Kafka in Python could end the consumer after an outage | Me. The AI had approved it, and advised a quick way around it. The evidence went to the authors of the library [15, 16, 17] | The same, with the cause still hidden |
| The database read the whole table for each event | The session of Go, in its own code. The one in Python had the same defect | Each part slower than the last |
| Python and Go could skip records in silence, if a saved row was wrong. Rattle stopped | The review, by comparing the three | Lost earthquakes, with no warning. Now the table refuses that row |

### 5.2 The numbers

Each consumer read the same 4,937,093 real events, everything that the USGS had from 1568 to 2026-12-27, three times. **The nine runs left the same tables:** 4,762,990 events saved and 174,103 refused, each for the same reason, with none lost or repeated.

![Total time of each of the nine runs. The three of Go took from 17 min 57 s to 18 min 20 s, the three of Python from 18 min 27 s to 18 min 43 s, and the three of Rattle from 19 min 29 s to 19 min 41 s. The groups do not mix.](images/nine-runs.png)

| Average of three runs | Go | Python | Rattle |
|---|---|---|---|
| Total time | 18 min 10 s | 18 min 34 s | 19 min 36 s |
| Processor time of the consumer | 43 s | 711 s | 132 s |
| Peak memory of the consumer | 63 MiB | 128 MiB | 28 MiB |

So Go was the fastest, Python the second and Rattle the third, in every cycle. Rattle took 8% more time than Go. But the time says little about the consumers, because PostgreSQL is the limit: it used almost one whole core all the time.

![Where the time goes, on average. Go spends 1,082 s saving in PostgreSQL and 8 s in the rest. Python, 1,052 s and 62 s. Rattle, 1,171 s and 5 s.](images/where-the-time-goes.png)

The consumers show their differences in what they spend:

![Processor time: Go 43 s, Python 711 s, Rattle 132 s. Peak memory: Go 63 MiB, Python 128 MiB, Rattle 28 MiB.](images/processor-and-memory.png)

**How much are those 8% in real life?** They are 86 seconds in almost 5 million events: 17 millionths of a second for each one. In 2026, the catalog has about 385 events a day. So Rattle would be 7 thousandths of a second behind Go, per day, and would need about 35 years to add up to those 86 seconds.

**Where do they come from?** From the saving, and only from there. There are two suspects of about the same size. One is PostgreSQL, which works 76 s more with Rattle, perhaps because our consumer sends integers, and the database turns them into decimals. I underestimated that conversion. The other is the consumer itself, which uses more processor than the one in Go while it saves. Nobody measured how much each one weighs.

**And the size?** The image of the consumer in Rattle is 56 times smaller than the one in Go, and almost 380 times smaller than the one in Python.

| Image, to download | Consumer | MCP server |
|---|---|---|
| Rattle | [0.18 MB](https://github.com/nielsencampos/rattle-streaming-poc/pkgs/container/tremor-consumer-rattle) | [0.17 MB](https://github.com/nielsencampos/rattle-streaming-poc/pkgs/container/tremor-mcp-rattle) |
| Go | [10.1 MB](https://github.com/nielsencampos/rattle-streaming-poc/pkgs/container/tremor-consumer-go) | [7.3 MB](https://github.com/nielsencampos/rattle-streaming-poc/pkgs/container/tremor-mcp-go) |
| Python | [68.1 MB](https://github.com/nielsencampos/rattle-streaming-poc/pkgs/container/tremor-consumer-python) | [79.0 MB](https://github.com/nielsencampos/rattle-streaming-poc/pkgs/container/tremor-mcp-python) |

The one of Rattle has only the program, with no system inside, and the other two also have what their base images bring. In my opinion, that makes it easier to audit and to maintain. The other side is that almost all the code in it is ours.

**What would it cost?** For the earthquakes of every day, Kafka, PostgreSQL and the heaviest of the consumers need about 700 MB of memory together, by what we saw on the screen during the runs, which was not kept. So they would fit in a machine of about 15 dollars a month, such as a t3.small of AWS: US$ 0.0209 an hour, in N. Virginia, without disk, traffic and taxes, as [its page](https://aws.amazon.com/ec2/instance-types/t3/) said on 2026-12-29. It is an estimate: nothing ran there.

**The guesses.** Before any run, we wrote them down. Mine was that Rattle would beat Go, and I lost. The AI said that Go and Rattle would be close, with Python a little behind, and lost too: Python came before Rattle. It was right about one thing: PostgreSQL was the limit.

The [final report](poc-report.md) has every number, and what was not measured.

### 5.3 The race (Caution: humor, with real numbers under it)

If the three were cars:

- **Go is the Ferrari.** It is the fastest, and also the one that burns the least: 43 seconds of processor for 4.9 million events. I did not want to say it, but Go is really impressive.
- **Python is the Mercedes.** It is comfortable, everybody knows how to drive it, and it arrives with the others. Just do not look at the bill: 711 seconds, almost 17 times the Ferrari. It also runs hot: 81 °C in the processor, against 69 of the other two.
- **Rattle is the Lamborghini.** It is just out of the factory, it is the lightest of the three, it has an engine of its own, and it is the only one that comes with an engineer's report: the proof. It is also the most regular: its three runs are within 1%, and its peak of memory was the same in all of them, to the last kilobyte.
- **PostgreSQL is the gas station, and it has only one pump.** Everybody has to stop there, and that is why they arrive almost together.

Two more cars deserve a word. **Java is the McLaren,** with many glories in the past, and it is in this race too: Kafka runs on Java, so it delivers the earthquakes to the other three. And **Rust is the Bugatti,** which watched from the stands: we have no version in Rust, so there is no number for it here. But it would have to stop at the same pits.

**Nobody loses this race on the track. They lose it in the pits.** With Go, of the processor time of the two together, 4% is of the consumer, and 96% is of PostgreSQL. You could change the Ferrari for a rocket and gain almost nothing. And a faster database? For 385 events a day, that would be an F1 pit stop for a chariot race.

And here is the surprise: outside the pits, the Lamborghini is the one that takes the least. All that is not saving takes 5 seconds, against 8 of the Ferrari and 62 of the Mercedes. It loses the whole race at the pump. We found the suspects during the race, but the FIA did not let us touch the car: the code was frozen.

The comparison goes further. Lamborghini made engines for Formula 1, and in 1991 even a car, but that car ran under another name: [Modena](https://en.wikipedia.org/wiki/Modena_(racing_team)). Our Lamborghini had never run a race like this one, brought its own engine, and finished a minute and a half behind the Ferrari. Who said that it had to be right the first time? I still think: big win.

### 5.4 The price of the proofs, and of the tests

| In Rattle, at the end | Lines |
|---|---|
| Programs, with their contracts | 21,781 |
| Specifications | 10,059 |
| Proofs | 24,053 |

So each line of a program came with about one and a half more, of specification and proof. Many lines of the programs are comments, since every function has one.

And the tests did not go away. In the whole project:

| At the end | Programs | Tests |
|---|---|---|
| Rattle | 21,781 | 18,391 |
| Python | 3,566 | 13,904 |
| Go | 3,837 | 4,890 |
| Scripts that check, compare and measure the programs, with real and fake servers |  | 14,644 |
| In all | 29,184 | 51,829 |

So there are almost two lines of tests for each line of a program. The tests in Rattle also have the examples, such as the bytes of a real Kafka, and the ones in Python also test the checks themselves. All these numbers count comments and blank lines.

Checking the proofs again is fast: seconds for each library, once the standard library is ready. What takes long is the first step. The compiler had to be built from source: it took 5 h 42 min in a container in the cloud, and 3 h 42 min on the mini PC. Now an image has it ready, and anyone can repeat all our proofs with one command: on the mini PC, they take about 9 minutes.

The proofs did not replace the tests or the reviews. They changed what those had to look for: less "is this line right?", and more "does the contract say what we want?".

### 5.5 Stories

**The night that did not end.** The automatic tests had failed, and the AI already had a quick way around it and was saying good night. I said that something did not smell right, and stopped everything. I asked to look at the network addresses, and then to read our own journal. The clue had been there since Phase 1.

**The good news that was not.** A new version of a library seemed to correct a defect: 3 failures in 8 tries before, and none in 8 after. With 60 tries of each, there was no difference.

**The power went out,** in the middle of a measurement. No commit was lost, and only that run had to be made again.

**The hiccup of the Ferrari.** During the second run of Go, I was looking at the graph of the network, and saw a gap of a few pixels. I asked. The log had it, to the second: three batches in a row took about 325 ms, and not 220. It was a third of a second in 18 minutes, and it was in the saving. The cause is not known. The AI hired me as the race steward.

![The network of the mini PC during the second run of Go, in btop. The band is full from end to end, except for a gap one line wide, which an arrow points to.](images/hiccup.png)

**The 24 GB that were 8.** In the rehearsals, PostgreSQL seemed to write up to 24 GB to the disk. The disk of the mini PC has three layers, and our script counted each write once in each: 8 + 8 + 8. The review found it before the final runs.

**The accident in the race.** During the second run of Go, a breaker tripped, and the air conditioning went off for about a minute. The computer did not even notice: it was the fastest of the nine.

**The questions changed.** The journal also tells, without meaning to, how I changed. In Phase 1, what it says of me is that I chose to translate the plan. In Phase 4, I was asking what happens when two sessions save the same earthquake at the same time, and whether the tests could run side by side. In Phase 5, I stopped everything over an error that came only sometimes, decided that the three consumers had to behave the same, and asked for a review of everything before the next step. I started by approving answers, and ended up asking the questions.

## 6. What this does not show

**Not proved:**

- The whole consumer. The path of the offset is proved. Its log, its waits, and what happens when it or its servers die were only tested.
- The specification itself. A proof says that the code does what the contract says, and not that the contract is what we wanted. People still have to read it.
- What is outside our code: the network, Kafka, PostgreSQL and Linux. A proof covers what our code does with what they answer.
- The compiler of Rattle. It comes with no proof about itself, and we trust it.
- Everything in Python and Go, which has tests, and no proof.

**Known limits:**

- When the consumer starts, it checks that the last record it saved is still the same. If Kafka loses the end of the topic while the consumer is running, and the topic grows again before it reconnects, some records may be missed with no warning.
- Only one consumer runs at a time, with one broker and one partition, and everything on the same computer. There is no TLS.
- A real power cut in the middle of a save was not tested.
- Some rises of the memory are small, and their cause is not known.
- One of our tests in Go failed twice in the automatic checks of GitHub, and never anywhere else. The logs point to the way the test starts Kafka again, and not to the consumer. The test changed, but nobody proved that this was the cause.

**What this experiment cannot say:**

- Whether it would go the same way for somebody else. It is one person, one project and one AI tool, in one week.
- If the three consumers are independent. The same AI wrote them, and may make the same mistake in all three.
- Which language is faster. These are three programs, for one task, on one computer, with PostgreSQL as the limit. And the libraries are different: the ones in Python and Go serve everybody, and the ones in Rattle do only what this project needs.
- How long it would run. Each run took less than 20 minutes. Nobody left a consumer working for days.
- How a person alone would do it. Nobody wrote the same project by hand to compare.
- **Nobody from outside reviewed it:** no specialist in security, infrastructure or formal proofs read this work, and this text was not peer-reviewed. So it is not for production.

## 7. What I conclude (My own words)

Vibe coding is far from what I did in this POC: I needed to check and observe each artifact made by the AI agent. For me, this is really the future. This is only my opinion, and this POC does not prove it: I think that one day there won't be a need to fully understand a programming language anymore. But at the same time, we will need to write our plans and solutions better and better.

Is vibe coding possible and feasible? Of course it is. But let's picture a scenario from four years ago. A client asks you for a project or a product. They don't know the programming language, nor how to build the architecture for it. But they know the business context and how to test it, and they will demand proofs and documentation from you. So, would you leave the fate of something important only to what an agent delivers to you? With AI, we are now that client: we may not know the language, but we still have to know what to ask for, how to test it, and which proofs to demand. In the end, we are only moving from being the people who code to being the people who design the plan and follow it through.

Creativity is in the path from imagining a particular goal to being able to make it real at the end.

I am really happy with the results of this POC. During the planning phase, I wasn't really expecting it to succeed. For me, the goal was reached: the language held up in a real workload. For sure, the idea has to mature: this is a kick-off.

#### Did I answer the question of section 1?

Yes, I answered it fully. For me, vibe coding at its core is to accept what the agent delivers without asking for any proof of it.

And what is it like to build something that is still mysterious to everyone? It is like landing on that new planet: nobody has a map, so you draw it while you walk. Our map was the journal, and it grew as we moved forward.

In this section, an agent was like the advisor of a thesis: it corrected the English and suggested some lines: the one about the client, the two answers above, and the last one. The ideas are mine.

#### Would I use Rattle again? For what, and for what not?

For sure, I would use Rattle again, like any tool with the same intention. Why? Simple: before this POC, I thought that in the near future AI agents would deliver only the compiled solution, ready to use. After this experience, I am fully convinced that the role of an architect, developer or engineer will be to understand what a product needs, and to define the architecture of the solution.

What did I miss? Libraries for sure, it was really scary to build everything from zero, although it was an incredible experience.

The only "NOT" that I will shout: I will never use it in production before the whole community has properly checked it: its security, its syntax, and a version with long-term support (LTS).

#### What would I tell someone who is about to start?

Define your dogmas before you start. I like to think of this as hands-on data and software architecture. These are all the dogmas that I used for this solution:

- Keep a diary that explains each decision, and a plan with milestones.
- Don't be afraid to be wrong. Understand your own limits, and aim to go beyond your own beliefs.
- Treat the agent as a teammate you are accountable for: it can make mistakes, for sure, but be ready to take the blame, and to solve the issues by prompt only.
- Delegate each task and each phase properly. If you don't know something, ask the agent to explain it until you understand the task, even if you don't know exactly what has to be done.
- Open your mind to new knowledge. We humans don't know everything, and neither do AI agents. Every day is an opportunity to learn.
- Try the same solution in another way, or in several: it will show you clearly what's wrong and what's good.
- And be brave. Sometimes you may feel weak or small next to what you intend to do, but great goals are only reached by making mistakes and correcting them.

So, vibe coding or AI as a tool? For me, in this POC, it was a tool: I asked, I checked, and I take the blame.

## How to check this

- The code, the proofs, the tests and the documents: <https://github.com/nielsencampos/rattle-streaming-poc>, under the MIT license. This text is about the version v0.5.0.
- Everything to read, in three languages: the site, <https://nielsencampos.github.io/rattle-streaming-poc/>.
- What was measured: the [final report](poc-report.md).
- What was tried, and what went wrong: the journal of each phase, in [docs/journal/](journal/phase-0.md).
- What was decided, and why: the decisions, in [docs/adr/](adr/README.md).
- How to run it: the [README](../README.md) of the repository. The consumers and the MCP servers have [public images](https://github.com/nielsencampos?tab=packages&repo_name=rattle-streaming-poc), and so does the compiler of Rattle, to repeat the proofs. To do it, a computer needs about 17 to 19 GiB of memory.

## Acknowledgments

Thanks to the USGS, for keeping its data open to everyone, and to the people who make Kafka, PostgreSQL and Rattle.

Thanks to Sérgio Sacani, of the channel Space Today, whose work feeds my curiosity about science. He did not take part in this project, but here is a fun fact: he is a trained geophysicist, which is a nice coincidence for a project about earthquakes. He was also my professor: I have already started a postgraduate course in astronomy with him twice, and couldn't finish it. Maybe the third time I will. lol

Thanks to my wife, Kátia Gomes, for her patience with me while I was doing this POC at the end of the year, sitting in front of the PC almost the whole time.

Claude Code wrote the code and a good part of this text, as sections 4 and 7 explain. Any mistake that is left is mine.

## Notebook

The charts of this text come from a [notebook](../notebooks/measurements-phase-7.ipynb), made only from the raw numbers of the nine runs. Anyone can run it again. It also has what did not fit here: the slow batches, the network, the temperature, the disk, and the nine tables compared row by row.

One chart deserves a place here. All the three start faster, and I asked why. My first bet was the cache. Then I had another idea: the start of the catalog has more records that the consumers refuse, and a refused one gives PostgreSQL less work. Look at the two peaks after the start: they are in the same places.

![Above, the speed of the three consumers along the catalog, from about 5,000 to 4,400 records per second in Go. Below, the share of refused records, up to 21% at the start and almost none after the first 3 million. The peaks of the two are in the same places.](images/along-the-catalog.png)

It is a strong sign, and not a proof: the two go together, but nobody tested them apart.

## References

1. Apache Kafka, documentation. <https://kafka.apache.org/documentation/>
2. Confluent, Kafka documentation. <https://docs.confluent.io/kafka/overview.html>
3. PostgreSQL, documentation. <https://www.postgresql.org/docs/>
4. Rattle, source code. <https://github.com/anthropics/rattle>
5. USGS, Earthquake Hazards Program. <https://www.usgs.gov/programs/earthquake-hazards>
6. Anthropic, Claude Code, documentation. <https://code.claude.com/docs/en/overview>
7. Model Context Protocol, documentation. <https://modelcontextprotocol.io/>
8. IronFleet: Proving Practical Distributed Systems Correct (2015). <https://www.microsoft.com/en-us/research/publication/ironfleet-proving-practical-distributed-systems-correct/>
9. EverParse: Verified Secure Zero-Copy Parsers for Authenticated Message Formats (2019). <https://www.microsoft.com/en-us/research/publication/everparse/>
10. Narcissus: Correct-by-Construction Derivation of Decoders and Encoders from Binary Formats (2018). <https://arxiv.org/abs/1803.04870>
11. Malecha et al., Toward a verified relational database management system (2010). <https://gmalecha.github.io/publications/2010/toward-a-verified-relational-database-management-system>
12. Gustafson, Hardening Kafka Replication, Kafka Summit (2018). <https://de.slideshare.net/ConfluentInc/hardening-kafka-replication>
13. A benchmark for vericoding: formally verified program synthesis (2025). <https://arxiv.org/abs/2509.22908>
14. Vibe coding, Wikipedia. <https://en.wikipedia.org/wiki/Vibe_coding>
15. librdkafka, issue 5665: a comment with our evidence. <https://github.com/confluentinc/librdkafka/issues/5665#issuecomment-8095250118>
16. librdkafka, issue 5753: Kafka is killed with a question waiting. <https://github.com/confluentinc/librdkafka/issues/5753>
17. librdkafka, issue 5301: a comment with our evidence. <https://github.com/confluentinc/librdkafka/issues/5301#issuecomment-8095264959>

---

And yes, this is how I work: always with humor, anecdotes and sharp comparisons. Whoever has worked with me knows it, and I even teach the AI to follow me. lol
