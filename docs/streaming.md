# Replaying the daily changes through Kafka

Grumble works in batches. Each day it stores a copy of the CFPB's bulk file, and the warehouse
records what changed since the copy before: complaints added, changed and removed
(`silver.stg_complaint_changes`). Many teams receive the same kind of data as a stream instead. A
change-data-capture tool such as Debezium turns each change in a database into an event on a
Kafka topic, and streaming jobs keep their answers up to date as events arrive.

This card (#68) replays Grumble's changes that way. Each copy's changes are published as events to
a Kafka topic. A streaming job keeps a running count of complaints per company from them, and the
counts are checked against the batch answer for every copy.

## How it works

```
warehouse (changes per copy) ──publish──▶ topic "complaint-changes" ──count──▶ counts per company
                                          (Redpanda, Kafka API)                  │
silver.complaints_as_of(day) ─────────────────────────── check ◀────────────────┘
```

1. **The broker.** [Redpanda](https://redpanda.com) speaks the Kafka protocol, so any Kafka
   client works with it. `scripts/stream-install.sh` downloads its package from Redpanda's
   repository, checks it against a pinned checksum, and unpacks it into a folder for this user
   (no root, no Docker). `grumble stream up` starts it on 127.0.0.1 with one core and 1 GB of
   memory, and creates the topic.
2. **The events.** `grumble stream publish` sends every copy the topic doesn't hold yet, oldest
   first. Each change becomes one event keyed by complaint id, carrying the company before and
   after the change, as a change-data-capture event does:

   ```json
   {"copy": "2026-12-09", "complaint_id": 1234567, "change": "changed",
    "company": "Rex Bank", "previous_company": "Acme Bank"}
   ```

   A `copy_end` event closes each copy and gives the number of complaints the copy holds.
3. **The streaming job.** `grumble stream count` reads the topic and applies each event to the
   counts. An added complaint adds one to its company. A removed complaint takes one away from the
   company it had. A changed complaint moves between companies only if its company changed. At a
   `copy_end` event the job checks that its total equals the copy's, then saves the counts for
   that copy. `--follow` keeps it running and waiting for new events.
4. **The check.** `grumble stream check` compares the counts saved at each copy with the batch
   answer for that copy: the count per company in `silver.complaints_as_of(day)`. Any company
   whose count differs, in either direction, is a difference.

`grumble stream top` shows the live counts, and `grumble stream down` stops the broker.

## What the design guarantees

- **Whole copies only.** Each copy is published in one Kafka transaction, and the job reads
  committed messages only. A publish that dies halfway leaves nothing a reader can see. This
  happened during development: the first full-size publish failed in the middle of the first copy
  (the client's send queue filled up), and the topic showed no copies afterwards. The retry
  published all four.
- **No double counting.** The job keeps its counts and the offset it has read up to in one DuckDB
  file, and saves both in the same transaction after every batch of 50,000 messages. Stopped at any
  point, the next run starts from the saved offset, so no event is counted twice or missed. A test
  stops the job halfway through a copy and checks that the finished counts still match.
- **Publishing is safe to repeat.** The producer reads the topic's `copy_end` events first, and
  sends only newer copies.

## Results on the dev lake

The dev lake holds four copies of the bulk file. On this machine:

| Step | Result |
|---|---|
| Change events published | 22,125,642 (12,311,715 for the first copy, then 5,871,121; 2,109,774; 1,833,032) |
| Time to publish | 88.5 s in all (48.1 s for the first copy) |
| Topic size on disk | 390 MB (zstd-compressed) |
| Streaming job | all 22,125,646 messages (the events and 4 `copy_end` events) in 3 min 49 s, about 96,000 a second, peak memory 0.77 GB |
| Check | all four copies match the batch counts exactly: 0 differences, from 7,793 companies and 12,311,715 complaints in the first copy to 8,259 and 19,739,532 in the last |

The previous company matters even though it rarely changes. Of the 544,212 complaints changed in
the Dec 9 copy, 19 moved to another company. Without the company before the change, the job would
have to remember every complaint's company itself: about 20 million entries.

CI runs the same steps on the two small fixture copies on every change (the `stream` job), against
a broker of the tests' own.

## What it leaves out

- **One partition.** Every event goes to one partition, so the job sees them in order and a
  `copy_end` event marks the end of its copy. To scale out, the topic would be partitioned by
  company: each job would own its companies' counts, and a complaint that moves company would
  become two events, one for each partition.
- **Not part of the daily run.** The replay runs on demand, on the dev lake and in CI. The daily
  run stays a batch pipeline ([D47](decisions.md)).

## The licence

Redpanda isn't open source. Its Community Edition is under Redpanda's own licence: free to use,
including for this, but not to redistribute or modify. So the repository never includes it. The
install script downloads it from Redpanda. Publishing and counting use only the Kafka protocol,
through [confluent-kafka](https://github.com/confluentinc/confluent-kafka-python) (Apache 2.0);
only starting and stopping the broker is specific to Redpanda. So Apache Kafka (Apache 2.0) should
be able to take its place, but that hasn't been tried. Apache Kafka needs Java, which this machine
doesn't have (D43).
