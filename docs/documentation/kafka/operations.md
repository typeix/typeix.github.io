---
template: main.html
title: Kafka operations
description: >-
  Running @typeix/resty-kafka: health and lag, graceful shutdown, a crashed consumer, a local broker,
  and how the suite stays hermetic.
---
# Kafka operations

A Kafka consumer is a long-running process whose health is not "the port is open" but "the group is
joined and the partitions are moving".

## Health

```ts
const kafka = await pipeKafka(Application);
const {status, groups} = kafka.health();
```

```json
{
  "status": "up",
  "groups": [
    {
      "groupId": "orders-worker",
      "topics": ["orders.created"],
      "running": true,
      "partitions": [
        {
          "topic": "orders.created",
          "partition": 0,
          "highWatermark": "9120",
          "handledOffset": "9114",
          "lag": 6
        }
      ]
    }
  ],
  "checkedAt": "1765200000000"
}
```

| Field | Meaning |
|---|---|
| `status` | `up` when every group is joined and has topics, `down` otherwise |
| `running` | the consumer has not been stopped |
| `highWatermark` | the last offset the broker reported in the most recent fetch |
| `handledOffset` | the last offset this member dispatched |
| `lag` | `highWatermark - handledOffset`, clamped at zero |

`kafka.health().status` is the readiness answer; the per-partition rows are the diagnosis.

No endpoint is registered, and that is deliberate. Lag is a property of the **group**: every member
subtracts its own progress from the broker's watermark, so one process can only speak for the
partitions it owns. An endpoint on one instance would report a fraction and look healthy while another
member is behind. Scrape every instance and sum.

```ts
import {KafkaHealth} from "@typeix/resty-kafka";

const health = new KafkaHealth(kafka.groups);

/** a readiness probe, or a timer that never leaves the process: your call */
setInterval(() => {
  const {ready, snapshot} = health.ready();
  if (!ready) {
    log.warn("kafka is not ready", snapshot);
  }
}, 5_000).unref();
```

## Shutdown

```ts
const kafka = await pipeKafka(Application);

process.on("SIGTERM", async () => {
  await kafka.stop();
  process.exit(0);
});
```

`stop()` is idempotent — a second signal is a no-op. What it does, in order:

1. stops fetching, for every group
2. revokes every worker, so `afterRevoke` runs before the injector is destroyed
3. flushes and disconnects the producer
4. leaves the group

Step 2 is the one a plain reconnect would not give you: a deployment that expects its buffers flushed
needs it, and a rebalance only provides it by accident.

There is no drain timeout to configure. A handler that has not returned when the process exits is a
handler that was not idempotent; the offset is not committed, and the restarted process replays it.

## A crashed consumer

A handler failure is handled in-process: retried, then dead-lettered (see [Delivery](delivery.md)). A
**consumer** failure is different — the client stops fetching for the whole group, and nothing else in
that group makes progress on this member.

`pipeKafka` reports it through the logger and through `KafkaGroupDependencies.onCrash` when a group is
constructed directly. In practice the right response is to exit and let the platform restart the
process: the offset was not committed, so the record is replayed.

## Several instances

Nothing to configure. Start the same image twice with the same `groupId` and the broker splits the
partitions; each instance builds one worker per partition it received. `scope: "partition"` is what
makes that safe — an instance that loses a partition destroys the worker that owned it.

```text
instance A: orders.created/0   orders.created/2
instance B: orders.created/1   orders.created/3
```

A rebalance moves some of those between instances. The worker follows the partition, not the process.

## A local broker

```bash
docker run -d --name kafka -p 9092:9092 apache/kafka:latest
```

Create a topic and watch it:

```bash
docker exec -it kafka /opt/kafka/bin/kafka-topics.sh \
  --bootstrap-server localhost:9092 --create --topic orders.created --partitions 4

docker exec -it kafka /opt/kafka/bin/kafka-console-consumer.sh \
  --bootstrap-server localhost:9092 --topic orders.created --property print.key=true
```

Run the suite against it:

```bash
KAFKA_BROKERS=localhost:9092 npm test
```

## Testing without a broker

The transport is a seam and one implementation lives in memory, so a suite consumes hermetic and
deterministic:

```ts
import {MemoryBroker, pipeKafka} from "@typeix/resty-kafka";

const broker = new MemoryBroker({partitions: 4});
broker.createTopic("orders.created");

const kafka = await pipeKafka(Application, {transport: broker.transport()});
await kafka.producer.send("orders.created", {id: "ada"}, {key: "ada"});

expect(broker.records("orders.created")).toHaveLength(1);
await kafka.stop();
```

`MemoryBroker` implements what the package depends on — partitions, routing by key, offset order, a
group that shares partitions, assignment notifications — and nothing else. It is not a Kafka emulator
and is not part of the production path.

Two useful assertions it makes possible:

```ts
/** the dead-letter contract, without a cluster */
broker.records("orders.created.dlt");
broker.read("orders.created.dlt", 0, BigInt("0"))[0].headers["kafka-dlt-error"];

/** a rebalance, by adding a member to the same group */
const other = await broker.transport().consumer({groupId: "orders-worker"});
```

## What is not covered

| Concern | Where it belongs |
|---|---|
| broker health, ISR, under-replicated partitions | your Kafka monitoring |
| lag across instances | sum `kafka.health()` per process |
| consumer group tooling (`reset-offsets`, `delete-groups`) | `kafka-consumer-groups.sh` |
| schema compatibility | the schema registry, when you add one |

## Next

- [Configuration](configuration.md)
- [Security](security.md)
