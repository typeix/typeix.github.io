---
template: main.html
title: Kafka usage
description: >-
  Using @typeix/resty-kafka: the partition-assignment lifetime, topics and patterns, parameters, batch
  handlers, the producer, interceptors and boot errors.
---
# Kafka usage

A `@KafkaController` is a consumer, not a request handler. The unit of work is a partition, the unit of
isolation is an **assignment**, and the loop is owned by the client.

## Wiring

```ts
import {RootModule, pipeServer} from "@typeix/resty";
import {KafkaConfiguration, KafkaProducer, pipeKafka} from "@typeix/resty-kafka";

@KafkaConfiguration({brokers: ["localhost:9092"], clientId: "orders-service"})
@RootModule({
  shared_providers: [Database],
  controllers: [OrdersController, ArchiveController]
})
class Application {}

const kafka = await pipeKafka(Application);
const {status} = kafka.health();
```

`pipeKafka` returns a handle, not a server:

| Member | Purpose |
|---|---|
| `start()` | join the groups; idempotent, a no-op with `autoStart: false` |
| `stop()` | revoke every worker, flush the producer, leave the group |
| `health()` | assignments, high watermarks, lag |
| `producer` | the same `KafkaProducer` the injector publishes |
| `groups` | one per `groupId` |

One consumer per **group**, not per controller: two controllers that declare the same `groupId` share
one subscription and one assignment.

## Controller options

```ts
@KafkaController({groupId: "orders-worker", scope: "partition", fromBeginning: false})
export class OrdersController {}
```

| Option | Type | Default | Meaning |
|---|---|---|---|
| `groupId` | `string` | **required** | the consumer group; one consumer per group |
| `providers` | `Array<any>` | `[]` | resolved in the child injector next to the record |
| `interceptors` | `Array<any>` | `[]` | applied to every record of this controller |
| `scope` | `"partition" \| "message" \| "singleton"` | `"partition"` | instance lifetime, see below |
| `fromBeginning` | `boolean` | `false` | read a partition from offset `0` when the group has no committed offset |

`fromBeginning` has two properties that surprise people, and both are worth knowing before you use it:

- **It is a group setting.** The group reader takes it from **any** controller of the group
  (`some(fromBeginning)`), so one `true` switches the whole subscription. Two controllers of one group
  cannot disagree.
- **It only applies where the group has no committed offset.** A partition that already has a commit
  resumes there; `fromBeginning` fills the gaps, it does not rewind. To actually replay, use a new
  `groupId` or `@KafkaContextParam().seek(offset)`.

A `@Topic` handler takes one option:

| Option | Type | Default | Meaning |
|---|---|---|---|
| `batch` | `boolean` | `false` | receive the whole partition batch through `@KafkaBatch()` instead of one record |

The two are checked against each other at boot: `@KafkaBatch()` on a topic without `{batch: true}`, or
`@KafkaBody()` on one with it, fails the process with the handler named.

## Lifetime: one worker per partition assignment

This is the decision everything else follows from.

| Scope | Instance lifetime | Use it when |
|---|---|---|
| `"partition"` *(default)* | created on assign, destroyed on revoke | the handler keeps per-partition state |
| `"message"` | one instance per record | perfect isolation matters more than allocation |
| `"singleton"` | one instance per process | the handler is stateless |

```ts
@KafkaController({groupId: "orders-worker", scope: "singleton"})
export class OrdersController {}
```

A rebalance moves partitions between instances. With the default scope the worker that loses a
partition is **destroyed**, so the buffered state it accumulated for that partition cannot follow the
records to another member. That is the failure mode a process-wide controller has.

A partition can arrive before its worker exists — the broker wakes the consumer as soon as it
assigns — so the first batch of a partition builds the worker. Creation is memoised per
`topic/partition`, which matters because two fetches can overlap.

### Releasing resources

typeix has `IAfterConstruct` and no destroy hook. The end of an assignment is the one place a Kafka
controller needs one, so this package declares it:

```ts
import {IAfterConstruct} from "@typeix/resty";
import {KafkaController, IKafkaLifecycle, Topic} from "@typeix/resty-kafka";

@KafkaController({groupId: "orders-worker"})
export class OrdersController implements IAfterConstruct, IKafkaLifecycle {
  private buffer: WriteBuffer;

  afterConstruct(): void {
    this.buffer = new WriteBuffer();
  }

  async afterRevoke(): Promise<void> {
    await this.buffer.flush();
  }

  @Topic("orders.created")
  async created(@KafkaBody() order: OrderCreated): Promise<void> {
    this.buffer.add(order);
  }
}
```

`afterRevoke` runs on a rebalance **and** on `stop()`, before `injector.destroy()`. A throw from it is
logged and the injector is destroyed anyway.

## Topics and patterns

A topic is exact, `"orders.created"`, or a prefix, `"orders.*"`:

```ts
@Topic("orders.created")
@Topic("orders.*")        // orders.created, orders.archived, orders.cancelled
@Topic("order.*")         // nothing, when the topics are orders.*
```

Kafka has no deep wildcard in a consumer subscription, so a pattern is expanded against the topics the
broker reports at boot and the group subscribes to the exact list. The boundary is a **dot**:
`"orders.*"` does not cover `orders`, and `"order.*"` does not cover `orders.created`.

A pattern that matches nothing fails the boot. Subscribing to a typo would consume nothing and look
healthy — which is the expensive version of the mistake.

When a controller declares both, the exact handler wins:

```ts
@Topic("orders.created")   // owns orders.created
async created(@KafkaBody() order: OrderCreated): Promise<void> {}

@Topic("orders.*")         // owns everything else under orders.
async other(@KafkaBody() body: unknown): Promise<void> {}
```

## Parameters

| Decorator | Value |
|---|---|
| `@KafkaBody()` | the decoded payload, `null` for a tombstone |
| `@KafkaBatch()` | the whole fetched batch, for `{batch: true}` |
| `@KafkaMessage()` | the record as received, bytes included |
| `@KafkaKey()` | the key as a string, `undefined` when there is none |
| `@KafkaHeaders()` | every header, first value winning for a repeated one |
| `@KafkaHeader(name)` | one header, `undefined` when absent |
| `@KafkaPartition()` | the partition number |
| `@KafkaOffset()` | the offset, as a string because offsets exceed 2^53 |
| `@KafkaTimestamp()` | the broker timestamp, epoch milliseconds |
| `@KafkaContextParam()` | commit, pause, resume, seek |
| `@KafkaFailure()` | the failure, inside `@OnKafkaError()` |

An undecorated parameter resolves from the partition injector, so a service is injected the usual way:

```ts
@KafkaController({groupId: "workers"})
export class OrdersController {
  constructor(private readonly orders: OrdersService) {}
}
```

The record values themselves are not built by an injector — they are plain numbers and strings passed
to the argument list. That is why a Kafka controller costs one injector per partition and not one per
record.

## The context

```ts
interface KafkaContext {
  topic: string;
  partition: number;
  offset: string;
  attempt: number;
  commitOffsets(): Promise<void>;
  pause(partitions?: Array<number>): void;
  resume(): void;
  seek(offset: string): void;
}
```

`attempt` counts **deliveries**, not tries: an in-memory retry is still one delivery.

`pause()` and `seek()` are for a handler that knows better than the loop — a downstream outage, or a
repair job that has to reread a partition from a known-good offset:

```ts
@Topic("orders.created")
async created(@KafkaBody() order: OrderCreated, @KafkaContextParam() context: KafkaContext): Promise<void> {
  if (await this.database.isDown()) {
    /**
     * Stop fetching this partition while the dependency recovers. The batch stays in flight, so
     * nothing is committed until this method returns.
     */
    context.pause();
    await this.database.untilAvailable();
    context.resume();
  }
  await this.orders.handle(order);
}
```

Throwing instead is the other honest answer: a retryable error is retried, and a record that still
fails after the budget goes to the dead-letter topic (see [Delivery](delivery.md)).

## Batch handlers

`@Topic(topic, {batch: true})` hands over one fetch response for one partition:

```ts
import {KafkaBatch, KafkaBatchPayload, KafkaContext, KafkaContextParam} from "@typeix/resty-kafka";

@Topic("orders.archived", {batch: true})
async archived(@KafkaBatch() batch: KafkaBatchPayload, @KafkaContextParam() context: KafkaContext): Promise<void> {
  await this.orders.archiveAll(batch.messages.map(item => item.value));
  await context.commitOffsets();      // honoured with commit: "manual"
}
```

The batch carries `topic`, `partition`, `messages`, `highWatermark`, `commitOffsetsIfNecessary()` and
`resolveOffset(offset)`.

`resolveOffset` moves this consumer's **fetch cursor** — it is not a commit, and you do not call it
yourself: the group resolves the last handled record on every strategy. The distinction matters
because the group runs with `eachBatchAutoResolve: false`, so the client re-fetches the same records
until something resolves. A missing resolve is silent: commits still reach the broker, so the committed
offset advances and lag reads `0` while every record is handled again.
The value type is exported as `KafkaBatchPayload`, because `KafkaBatch` in this package is the decorator:

```ts
import {KafkaBatch, KafkaBatchPayload} from "@typeix/resty-kafka";
```

The two shapes are checked at boot: `@KafkaBatch()` on a single-record topic, or `@KafkaBody()` on a
batch topic, fails the process with the handler named. Getting it wrong reads a batch as one record,
which is the kind of mistake that only shows up in production.

## The producer

```ts
await this.kafka.send("orders.created", order, {
  key: order.id,
  headers: {"x-trace-id": traceId()}
});
```

| Body | Sent as |
|---|---|
| `Buffer` | unchanged |
| `string` | UTF-8 |
| `null` | a tombstone — a delete under log compaction |
| `undefined` | refused: a missing body is a bug, and a tombstone deletes the key |
| anything else | JSON |

`key` is the only lever that preserves order: every record with the same key lands on the same
partition, and a partition is ordered. A record without a key is spread round-robin and has no
ordering guarantee relative to anything.

`partition` overrides the key and is rarely what you want.

The producer is one instance for the process on purpose: a Kafka producer batches across records and
topics, and one per request would defeat it.

## Interceptors

```ts
import {KafkaInterceptor} from "@typeix/resty-kafka";

const tracing: KafkaInterceptor = {
  async intercept(context, next) {
    await runWithTrace(context.headers["x-trace-id"], next);
  }
};

@KafkaController({groupId: "workers", interceptors: [tracing]})
export class OrdersController {}
```

The context mirrors an http request: `path` is `/<topic>`, `method` is `"CONSUME"`, `headers` are the
record headers, `key` and `attempt` are there too.

Application-wide interceptors go through the pipe and run first:

```ts
const kafka = await pipeKafka(Application, {interceptors: [tracing]});
```

The chain runs **inside** the retry, so an interceptor that throws a transient error is retried with
the handler, while a refusal that cannot succeed throws a `KafkaError` with `retryable: false` and goes
straight to the dead-letter topic.

## A complete example

A consumer, a producer, a dead-letter topic, a guard and a readiness probe, in one process.

`src/orders.controller.ts`

```ts
import {Injectable} from "@typeix/resty";
import {
  IKafkaLifecycle, KafkaBatch, KafkaBatchPayload, KafkaBody, KafkaController, KafkaFailure,
  KafkaKey, KafkaMessage, KafkaProducer, KafkaRecord, OnKafkaError, Topic, guard
} from "@typeix/resty-kafka";

export interface OrderCreated {
  id: string;
  total: number;
}

export interface OrderLine {
  sku: string;
  quantity: number;
}

@Injectable()
export class OrderService {
  async save(order: OrderCreated, idempotencyKey: string): Promise<void> {
    /** the key is the producer's, so a replay writes once */
  }

  async archiveAll(lines: Array<OrderLine>): Promise<void> {
    /** one bulk write for the whole batch */
  }
}

@Injectable()
export class Metrics {
  count(name: string, tags: Record<string, string>): void {
    void name;
    void tags;
  }
}

@KafkaController({
  groupId: "orders-worker",
  scope: "partition",
  interceptors: [guard("may('orders:write')")]
})
export class OrdersController implements IKafkaLifecycle {
  constructor(
    private readonly orders: OrderService,
    private readonly metrics: Metrics,
    private readonly kafka: KafkaProducer
  ) {}

  /** one record at a time, committed after the handler returned */
  @Topic("orders.created")
  async created(@KafkaBody() order: OrderCreated, @KafkaKey() key: string): Promise<void> {
    await this.orders.save(order, key);
  }

  /** the whole partition batch, then a summary published through the injected producer */
  @Topic("orders.archive-requested", {batch: true})
  async archive(@KafkaBatch() batch: KafkaBatchPayload): Promise<void> {
    const lines: Array<OrderLine> = batch.messages.map(message => JSON.parse(String(message.value)));
    await this.orders.archiveAll(lines);
    await this.kafka.send("orders.archived", {count: lines.length}, {key: "summary"});
  }

  /** observes; the record is already on its way to <topic>.dlt */
  @OnKafkaError()
  async failed(@KafkaFailure() error: Error, @KafkaMessage() record: KafkaRecord): Promise<void> {
    this.metrics.count("kafka.failed", {topic: record.topic, error: error.name});
  }

  /** runs before the injector is destroyed, on rebalance and on stop */
  async afterRevoke(): Promise<void> {
    /** flush anything buffered for the partition this instance is losing */
  }
}
```

`src/main.ts`

```ts
import {createServer} from "http";
import {RootModule, pipeServer} from "@typeix/resty";
import {KafkaConfiguration, KafkaHealth, KafkaProducer, pipeKafka} from "@typeix/resty-kafka";

@KafkaConfiguration({
  brokers: [process.env.KAFKA_BROKER ?? "localhost:9092"],
  clientId: "orders-service",
  commit: "after-success",
  retry: {attempts: 3, backoff: {initial: 200, max: 5_000, factor: 2}},
  deadLetter: true
})
@RootModule({
  shared_providers: [OrderService, Metrics],
  controllers: [OrdersController]
})
class Application {}

async function bootstrap() {
  const http = createServer();
  await pipeServer(http, Application);
  const kafka = await pipeKafka(Application);
  http.listen(Number(process.env.PORT ?? 8080));

  /** lag is per member, so the readiness answer belongs here, not on one instance's endpoint */
  const health = new KafkaHealth(kafka.groups);
  setInterval(() => {
    const {ready, snapshot} = health.ready();
    if (!ready) {
      console.warn("kafka is not ready", snapshot);
    }
  }, 5_000).unref();

  process.on("SIGTERM", async () => {
    await kafka.stop();
    process.exit(0);
  });
}

bootstrap();
```

`KafkaProducer` is published on the root injector by `pipeKafka`, so a handler that publishes only
declares it in the constructor. The settings that decide behaviour — `commit`, `retry`, `deadLetter` —
are declared once, on the root module, and `guard` reads the rule list from `@typeix/resty-security`.

A publishing service, when the producer is needed outside a controller:

```ts
import {Injectable} from "@typeix/resty";
import {KafkaProducer} from "@typeix/resty-kafka";

@Injectable()
export class OrderPublisher {
  constructor(private readonly kafka: KafkaProducer) {}

  async created(order: OrderCreated): Promise<void> {
    await this.kafka.send("orders.created", order, {
      key: order.id,
      headers: {"x-trace-id": "…"}
    });
  }
}
```

## Boot errors

Everything below fails `pipeKafka`, with the controller and the topic named.

| Mistake | Error |
|---|---|
| no controller in the graph | `@KafkaController: no controller found …` |
| no `brokers` | `@KafkaConfiguration: brokers is required …` |
| pattern matches nothing | `@Topic("order.*") any on OrdersController: no topic starts with "order"` |
| one topic claimed twice in a group | `topic "orders.created" is claimed by … and … in group …` |
| `@KafkaBody()` on a batch topic | `@KafkaBody() archived on …: the topic is declared {batch: true}` |
| `@KafkaBatch()` on a single topic | `@KafkaBatch() created on …: the topic is not declared {batch: true}` |
| empty topic | `@Topic: a topic name is required` |
| malformed pattern | `@Topic("orders*"): a pattern must be an exact topic or end in ".*"` |

Two controllers of one group claiming one topic is refused because a group is a subscription: each
would receive every record, and the work would happen twice.

## Next

- [Delivery](delivery.md) — commit strategies, retries, dead letters
- [Configuration](configuration.md)
- [Operations](operations.md) — health, shutdown, a broker for tests
