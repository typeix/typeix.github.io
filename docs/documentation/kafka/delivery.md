---
template: main.html
title: Kafka delivery
description: >-
  Delivery semantics of @typeix/resty-kafka: commit strategies, in-memory retries, the dead-letter
  topic, and @OnKafkaError.
---
# Kafka delivery

The three questions every consumer answers are: when is an offset committed, what happens when a
handler throws, and what happens when a record can never be handled. This page answers them with the
defaults first.

## The defaults

| Concern | Default | Consequence |
|---|---|---|
| commit | after the handler returned | at-least-once: a crash replays rather than drops |
| retry | 3 retries, 200 ms doubling to 5 s | a transient failure recovers without a rebalance |
| after retries | republished to `<topic>.dlt`, then committed | the partition moves on and the record is kept |
| undecodable payload | straight to the dead-letter topic | the same bytes fail again |
| ordering | per partition only | related records belong under one key |
| idempotency | the application's job | the package gives you the key and the dead letter, not a dedupe store |

`kafkajs` commits **before** the handler returns when `autoCommit` is on. That single default would
turn every strategy below into at-most-once, so this package always passes `autoCommit: false` and
commits explicitly.

## Commit strategies

```ts
@KafkaConfiguration({
  brokers: ["localhost:9092"],
  commit: "after-success"          // | "batch-end" | "manual"
})
```

| `commit` | Commit happens | Guarantee | Cost |
|---|---|---|---|
| `"after-success"` *(default)* | after each record's handler returned | at-least-once, per record | one commit per record |
| `"batch-end"` | once, after the whole fetched batch | at-least-once, coarser | one commit per fetch |
| `"manual"` | only when the handler calls `commitOffsets()` | whatever the handler guarantees | the handler's responsibility |

For a batch handler, `"after-success"` and `"batch-end"` are the same thing: the batch is one unit, and
the last record's offset stands for all of it.

### Manual commits

```ts
@Topic("orders.created", {batch: true})
async archived(@KafkaBatch() batch: KafkaBatchPayload, @KafkaContextParam() context: KafkaContext): Promise<void> {
  await this.orders.archiveAll(batch.messages);
  await context.commitOffsets();
}
```

A manual commit is at-most-once if it happens before the work: the offset is gone and the records are
not. Commit after the side effect and the guarantee is the same as `"after-success"`, with the control
in your hands.

A record that was dead-lettered is committed **whatever** the strategy. A record that fails forever
would otherwise block its partition forever.

### The commit is not the cursor

A commit and a *resolve* are two different movements, and only one of them is visible in lag:

| | What moves | Who moves it |
|---|---|---|
| commit | the group's committed offset, on the broker | the commit strategy |
| resolve | this consumer's **fetch cursor**, in memory | the group, once per handled batch |

The client runs with `eachBatchAutoResolve: false`, which means it never moves its own cursor — so a
group that commits without resolving keeps its cursor where it was and **re-fetches the same records**.
Committing still reaches the broker, so `CURRENT-OFFSET` advances, `LAG` reads `0` and nothing is logged
while every record is handled again. This package resolves the last handled record on **every** strategy,
including `manual`: the handler owns the commit, not the cursor.

## Retries

```ts
@KafkaConfiguration({
  brokers: ["localhost:9092"],
  retry: {attempts: 3, backoff: {initial: 200, max: 5_000, factor: 2}}
})
```

`attempts` counts **retries after the first try**, so `3` means up to four tries and `0` means one.
That naming is deliberate: `attempts: 0` reading as "no attempts at all" would be a trap.

This is an in-memory retry, not a broker retry. It does not block a partition beyond the backoff and it
does not reset the consumer; it gives a lock contention or a 503 a chance to clear.

```text
try 1 → fail → 200 ms → try 2 → fail → 400 ms → try 3 → fail → 800 ms → try 4 → fail → dead letter
```

### Permanent failures

A `KafkaError` with `retryable: false` skips the retries entirely:

```ts
import {KafkaError} from "@typeix/resty-kafka";

if (!isKnownEvent(payload)) {
  throw new KafkaError("unknown event type", false);
}
```

The same reasoning applies to a deserialization failure: the same bytes fail again, so a payload that
cannot be decoded never reaches the handler and never consumes the retry budget.

## Dead letters

```ts
@KafkaConfiguration({
  brokers: ["localhost:9092"],
  deadLetter: true                 // `<topic>.dlt`, the default
})
```

| Value | Behaviour |
|---|---|
| `true` *(default)* | republished to `<topic>.dlt` |
| `"failures"` | republished to one named triage topic |
| `false` | no republish: the batch fails, the consumer stops, the offset is **not** committed |

`deadLetter: false` is a deliberate choice to stop instead of move aside. Dropping a record silently is
worse than a stalled partition, because a stalled partition is visible.

A dead letter keeps the key and the original headers, and adds what triage needs:

| Header | Value |
|---|---|
| `kafka-dlt-original-topic` | the topic it came from |
| `kafka-dlt-original-partition` | the partition |
| `kafka-dlt-original-offset` | the offset |
| `kafka-dlt-error` | the message |
| `kafka-dlt-error-class` | the error class name |
| `kafka-dlt-failed-at` | epoch milliseconds |

A publish that fails is logged and the offset is committed anyway. Retrying a publish into the same
dead end is how one poison record stalls a partition forever — the failure mode the dead-letter topic
exists to avoid.

Replaying is a consumer on the dead-letter topic:

```ts
@KafkaController({groupId: "orders-replay"})
export class ReplayController {
  @Topic("orders.created.dlt")
  async replay(
    @KafkaBody() body: OrderCreated,
    @KafkaHeader("kafka-dlt-original-topic") topic: string
  ): Promise<void> {
    await this.publisher.send(topic, body);
  }
}
```

Be aware of what that does: a replay that fails again produces a dead letter of a dead letter unless
the topic you publish to is not itself watched by the same controller.

## Observing failures

```ts
import {KafkaFailure, KafkaMessage, OnKafkaError} from "@typeix/resty-kafka";

@KafkaController({groupId: "orders-worker"})
export class OrdersController {
  @Topic("orders.created")
  async created(@KafkaBody() order: OrderCreated): Promise<void> {
    // ...
  }

  @OnKafkaError()
  async failed(
    @KafkaFailure() error: Error,
    @KafkaMessage() record: KafkaRecord
  ): Promise<void> {
    this.metrics.count("kafka.failed", {topic: record.topic, error: error.name});
    this.logger.warn(`orders/${record.partition}@${record.offset}: ${error.message}`);
  }
}
```

The hook runs **after** the record is on its way to the dead-letter topic, so it observes rather than
intervenes. A throw from it is logged and swallowed: a broken metric must not stop the group from
moving on.

## Idempotency

At-least-once means a record can be delivered twice. The windows are real:

| Window | Why |
|---|---|
| a crash between the handler and the commit | the offset was never written |
| a rebalance in the middle of a batch | the next owner replays from the last commit |
| a producer retry | the broker may have written it before the ack was lost |

The package narrows the window; it cannot close it. So a handler that writes should be idempotent, and
the key is the natural idempotency key because the producer chose it and the broker preserved it:

```ts
@Topic("orders.created")
async created(@KafkaBody() order: OrderCreated, @KafkaKey() key: string): Promise<void> {
  await this.orders.create({...order, idempotencyKey: key});
}
```

A dedupe table keyed by `(topic, partition, offset)` is the stricter option, and it belongs in the
application: the package does not own your storage.

## Next

- [Configuration](configuration.md) — every option and its default
- [Operations](operations.md) — health, shutdown, a broker for the tests
