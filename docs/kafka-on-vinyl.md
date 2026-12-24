# Kafka on a vinyl record

**English** · [Português (Brasil)](kafka-on-vinyl.pt-BR.md) · [Español (Latinoamérica)](kafka-on-vinyl.es-419.md)

For people who never worked in IT. The maintainer of this project explains Kafka this way.

## Side A: how it works

**The problem.** Imagine a band that never stops playing, and many people who want to listen. Some arrive late, some go out for lunch, some want to listen again. The band cannot stop and repeat for each one. The answer is to record: it plays once, and each person listens at their own pace.

**The needle that records.** Think of a blank record and a needle that cuts the groove. It only writes at the tip, never goes back and never erases. If the band played a wrong note, nobody can scrape the record: it plays the right part further on. The one that records is called the *producer*.

**The needle that listens.** It is the one of the record player. It can start from the beginning, land right on track 2, or go to the end and wait for the next song. It just cannot pass the needle that records, because there is no sound there yet. The one that listens is called the *consumer*.

**Where does the needle land the first time?** Whoever arrives without knowing where they stopped has to choose:

- **At the start of the record.** You listen to everything that is still recorded, from the first song, until you catch up with the band. It takes longer, but you miss nothing of what is there. In Kafka, this is called *earliest*.
- **Where the band is now.** You skip what was already played and listen only to what comes from here on. It is like turning on the radio in the middle of the show. In Kafka, this is called *latest*.

Neither is the right one: it depends on what you want. To build the whole collection, *earliest*. To know only what is happening now, *latest*.

**Listening does not wear out the record.** Ten record players can play the same vinyl, each at its own point. One may be on the first track and another near the end, and neither disturbs the other. The band does not even know how many there are.

**Being behind is normal.** The distance between the two needles is the delay. If the listener stopped for an hour, they go on from where they were and catch up. Nothing was lost: it was recorded.

**The record is not infinite.** When it is time to make room, the start is thrown away so that new music fits. Whoever took too long missed that part. That is why how long to keep it is decided in advance.

**When one record is not enough.** If the band plays too fast, several records are cut at the same time, and several people share the listening. The price is the order: inside each record it is right, but between one record and another it is not.

## Side B: what if the power goes out?

**The note.** Each listener has a piece of paper next to the record player: "I stopped here". When the power comes back, they just put the needle at that point. The note belongs to the listener, and not to the record.

Whoever has a note does not have to choose between *earliest* and *latest*: they go on from where they stopped. The exception is a note so old that it points to a part that was already thrown away. Then they have to choose again.

**The danger.** Imagine that you copy each song into a notebook. That is two tasks: to copy it and to update the note. And the power may go out right in the middle:

- If you **updated the note before** copying, you will go on from the next song. That one **was lost**.
- If you **copied before** updating the note, you will copy the same one again. It **was repeated**.

**The way out.** Write the note on the same page as the song, and only count the page as done when both are there. If the power goes out before that, throw away the whole page and do it again. Either both, or neither.

## Bonus track: this project

The music here comes from the earthquakes of the world. One needle records each one that the USGS, the geological survey of the United States, publishes. The other will listen and copy them into an organized archive, the database, with the note on the same page. Our record throws nothing away: there are few earthquakes, and all of them fit.

Sometimes the USGS reviews an earthquake: the magnitude was 5.1, and it became 5.3. Since nobody can scrape the record, the corrected version is recorded further on, and the listener will update their copy.

And there is something new: the needle that listens is being built with a **mathematical proof** of parts of what it does. It is not "we tested it, and it looks fine". It is a guarantee, checked by a machine, that those parts follow the rules that were written.

## The sleeve: the real names

| On vinyl | In Kafka |
|---|---|
| The record | partition |
| All the records of the same band | topic |
| The shop that keeps the records | broker |
| The needle that records | producer |
| The needle that listens | consumer |
| The point in the groove | offset |
| To start from the first song that still exists | earliest |
| To start where the band is now | latest |
| The distance between the needles | lag |
| How long the record is kept | retention |
| The note "I stopped here" | committed offset |

The [architecture](architecture.md) shows how these parts fit together in this project.
