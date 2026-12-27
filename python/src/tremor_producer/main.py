"""
The producer: reads the feeds in turns, for as long as it runs. In `python/`:

    uv run --env-file ../.env produce          # until Ctrl+C
    uv run --env-file ../.env produce --once   # each feed once

With a wrong setting it says which one, and leaves before it asks for anything.
"""

import argparse
import logging
import os
import signal
import time
from http.client import HTTPException
from threading import Event as Flag
from typing import Final

from tremor_producer.feed import explain, parse
from tremor_producer.publisher import Publisher
from tremor_producer.settings import BadSettings, Kafka, read_kafka
from tremor_producer.source import Source, usgs_sources

log: Final[logging.Logger] = logging.getLogger(__name__)


def read_once(source: Source, publisher: Publisher) -> bool:
    """
    Read a feed and publish what is new in it.

    The feed counts as read only when Kafka has all of it. Until then it is asked for in full, and
    not only if it changed.

    Args:
        source (Source): The feed.
        publisher (Publisher): Where the messages go.

    Returns:
        bool: True when Kafka has every event that could be read.

    Raises:
        KafkaException: If the producer cannot go on, and the program has to start again.
    """
    try:
        answer = source.fetch()

        if answer is None:
            log.info("%s: not changed", source.name)

            return True

        text, last_modified = answer
        records, malformed = parse(text)
    except (OSError, HTTPException, ValueError) as error:
        log.error("%s: could not be read: %s", source.name, explain(error))

        return False

    new: int = publisher.publish(records)
    is_complete: bool = publisher.has_all(records)
    source.last_modified = last_modified if is_complete else None
    log.info(
        "%s: %d events, %d new, %d malformed%s",
        source.name,
        len(records) + malformed,
        new,
        malformed,
        "" if is_complete else ", and Kafka does not have all of them yet",
    )

    return is_complete


def run(sources: list[Source], publisher: Publisher, stop: Flag) -> None:
    """
    Read each feed when its time comes, until somebody asks to stop.

    Args:
        sources (list[Source]): The feeds.
        publisher (Publisher): Where the messages go.
        stop (Flag): Set when it is time to stop.

    Raises:
        KafkaException: If the producer cannot go on, and the program has to start again.
    """
    while not stop.is_set():
        source: Source = min(sources, key=lambda one: one.due)

        if stop.wait(max(0, source.due - time.monotonic())):
            break

        succeeded: bool = read_once(source, publisher)
        source.schedule(time.monotonic(), failed=not succeeded)


def main(arguments: list[str] | None = None) -> int:
    """
    Run the producer.

    Args:
        arguments (list[str] | None): The options; None reads the command line.

    Returns:
        int: 0, also with a wrong setting, since starting again would not help (ADR 44). With
            `--once`, 1 if it could not read or publish everything, or if a setting is wrong.

    Raises:
        KafkaException: If the producer cannot go on, and the program has to start again.
    """
    parser = argparse.ArgumentParser(description="Publish the earthquakes of the USGS in Kafka.")
    parser.add_argument("--once", action="store_true", help="read each feed once and stop")
    options = parser.parse_args(arguments)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    try:
        kafka: Kafka = read_kafka(os.environ)
    except BadSettings as error:
        log.error("stopped: %s", error)

        return 1 if options.once else 0

    publisher: Publisher = Publisher(kafka.servers, kafka.topic)

    if options.once:
        return 0 if all([read_once(source, publisher) for source in usgs_sources()]) else 1

    stop: Flag = Flag()

    for number in (signal.SIGINT, signal.SIGTERM):
        signal.signal(number, lambda *_: stop.set())

    run(usgs_sources(), publisher, stop)

    return 0
