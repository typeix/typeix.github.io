---
template: main.html
title: Tutorial - REST and Kafka
description: >-
  A deep dive into the kafka-resty starter: a REST endpoint publishing to Kafka and a Kafka listener
  consuming it, one worker per partition assignment, and the delivery semantics that make it
  at-least-once.
---

# REST and Kafka

Source: [`kafka-resty`](https://github.com/typeix/resty-starters/tree/master/kafka-resty)

A REST endpoint that **publishes** an event to Kafka, and a Kafka controller that **consumes** it — both
on one module graph. `OrdersService` sits in `shared_providers`, so the producer side and the consumer
resolve the same instance, which is what makes the round trip observable from HTTP.

It is the starter that shows the difference between the two models the framework already covers. REST and
GraphQL are request/response: a caller waits for an answer. Kafka is not. Nothing here waits for the
handler, and `POST /orders` answering **201** means *published*, not *processed*.

## What it demonstrates

| Concept | Where |
|---|---|
| Publishing from an injectable | `KafkaProducer` in `OrdersController` |
| Consuming with a group | `@KafkaController({groupId})` + `@Topic` |
| One worker per partition assignment | the default `scope: "partition"` |
| The record beyond its body | `@KafkaKey`, `@KafkaPartition`, `@KafkaOffset` |
| Failures that are observable | `@OnKafkaError` and the `<topic>.dlt` topic |
| A shared graph across transports | `pipeServer` then `pipeKafka` |
| Tests without a broker | `MemoryBroker` through `pipeKafka({transport})` |

## Project layout

```text
kafka-resty/
├── src/
│   ├── app.module.ts                    # @KafkaConfiguration beside @RootModule
│   ├── bootstrap.ts                     # ensureTopic, pipeServer, pipeKafka, pipeSwagger
│   ├── controllers/
│   │   ├── kafka/
│   │   │   └── orders.listener.ts       # @Topic handler + @OnKafkaError
│   │   └── rest/
│   │       └── orders.controller.ts     # publishes, and reads the ledger back
│   ├── services/
│   │   └── orders.service.ts            # published + consumed, the observable round trip
│   └── test/
│       └── orders.spec.ts               # 14 specs, in-memory broker
└── README.md
```

The service keeps two ledgers — what was published and what was consumed — so
`GET /orders/:id/consumed` closes the loop that a 201 cannot.

## Boot order

```ts
async function bootstrap() {
  const brokers = [process.env.KAFKA_BROKERS ?? "localhost:9092"];
  await ensureTopic(brokers, "kafka-resty-bootstrap");   // before the consumers subscribe

  const http = createServer();
  await pipeServer(http, AppModule);
  const kafka = await pipeKafka(AppModule);
  await pipeSwagger(http, AppModule, {path: "/docs", yaml: true});
  http.listen(8080);
}

bootstrap();
```

`pipeKafka` takes **no server and no port**, unlike `pipeGrpc`. Kafka has no inbound listener: the broker
fans records out to whoever joined the group, so there is nothing to bind. Consumers start in the
background and the returned handle is what a process needs to stop cleanly and to answer a probe.

### The topic has to exist first

A broker that has never seen the topic answers the consumer's metadata request with
`This server does not host this topic-partition`, and kafkajs rejects the promise and **takes the process
down**. It is reproducible after `docker compose down -v`, when the topic does not exist yet.

Broker auto-create would eventually make it, but only on the first *produce* — and a consumer that
subscribes first still races it. So `bootstrap.ts` creates the topic best-effort, before `pipeKafka`.

## The consumer

```ts
@KafkaController({groupId: "orders-worker", fromBeginning: false})
export class OrdersListenerController {
  @Inject() private orders: OrdersService;

  @Topic("orders.created")
  async created(
    @KafkaBody() body: OrderCreated,
    @KafkaKey() key: string,
    @KafkaPartition() partition: number,
    @KafkaOffset() offset: string
  ): Promise<void> {
    if (body === null || body === undefined) {
      return;
    }
    this.orders.rememberConsumed({topic: "orders.created", partition, offset, body, key: String(key)});
  }
}
```

`@KafkaController` takes a **consumer group**, not a port. The class is listed in
`@RootModule({controllers})` like any other controller, and one worker is created per **partition
assignment** — on assign, destroyed on revoke. That is the unit of isolation the package is built around:
partitions are reassigned on rebalance, so controller state cannot outlive an assignment.

Four parameters, and the offset detail is the one to remember: `@KafkaOffset()` is a **string**, because
Kafka offsets exceed 2^53.

The tombstone guard is not decoration. A compaction delete carries no body, and throwing would get it
retried forever into the dead-letter topic.

## One worker per partition assignment

| Kafka property | Consequence |
|---|---|
| records arrive in the thousands per partition | an injector per record is an allocation per record |
| partitions are **reassigned** on rebalance | controller state cannot outlive an assignment |
| one group is consumed by many instances | handlers must be idempotent, and the default commit is at-least-once |

So `scope` defaults to `"partition"`. `"singleton"` is cheaper and wrong for any handler holding
partition-scoped state, because a rebalance moves partitions between members.

## Delivery: at-least-once, and why that is a contract

`commit` defaults to `"after-success"` — the offset moves **after** the handler returned, so a crash
replays the record. The package always sets `autoCommit: false` itself, because kafkajs would otherwise
commit *before* the handler ran and turn every strategy into at-most-once.

The practical consequence: **handlers must be idempotent.** Two workers can see the same record, and a
restart can replay one.

### Committing and resolving are not the same thing

Worth stating plainly, because it is the subtlest thing in this starter.

The offset **commits to the broker**, and the in-process **fetch cursor** moves separately. kafkajs needs
the batch resolved explicitly (`eachBatchAutoResolve: false`, so the package controls when). If the cursor
never moves, the same batch is re-fetched and re-handled forever — **while every metric looks healthy**:
`CURRENT-OFFSET` advances, `LAG` stays `0`, one stable member, no errors, no dead-letter topic.

This shipped broken in `@typeix/resty-kafka` **9.5.0** and was fixed in **9.5.1**: one published record
produced **532 handler invocations** of a single offset. After the fix the same publish reports one
invocation.

The durable lesson is the diagnostic, not the bug: **count handler invocations against distinct offsets.**
Never trust `health()`, `lag`, or the absence of errors to prove single delivery.

## Failures

```ts
@OnKafkaError()
failed(error: Error, @KafkaMessage() record: any): void {
  console.error(`[orders-worker] record failed: ${error.message} ` +
    `(topic ${record?.topic} partition ${record?.partition} offset ${record?.offset})`);
}
```

A record whose handler throws is retried (`retry: {attempts: 3, backoff: {initial: 200, max: 2000}}`), then
moved to `orders.created.dlt`. The hook runs **after** the dead letter is published, so it is for alerting
rather than rescue.

`@KafkaMessage()` gives the **raw** record here, undecoded — which is what an operator needs when the
failure was a deserialization one, because the decoded body would not exist.

With `deadLetter: false` the failure is rethrown instead: the consumer stops and a restart replays from the
last commit. Dropping a record silently would be worse than stopping.

## Running it

```bash
docker compose up -d --wait kafka     # from the workspace root
npm install
npm run build
npm start
```

REST is on `8080` (`PORT` overrides) and the broker is `localhost:9092` (`KAFKA_BROKERS` overrides).

```bash
curl -s -X POST localhost:8080/orders -H 'content-type: application/json' \
     -d '{"total":4200,"customer":"ada"}'
# {"published":{"id":"order-1796764740392","total":4200,"customer":"ada"},"topic":"orders.created"}

curl -s localhost:8080/orders/order-1796764740392/consumed   # empty until the listener handles it
curl -s localhost:8080/orders/stats
```

## Tests

```bash
npm test        # 14 specs, no broker required
npm run test:cov
```

The suite runs against the package's **`MemoryBroker`**, which `pipeKafka` accepts through `transport` —
and which makes `brokers` optional. It proves the wiring: that a REST publish reaches the injected
producer, that the listener decodes and records, and that both sides share one ledger.

```ts
const broker = new MemoryBroker({partitions: 1});
broker.createTopic("orders.created");
const handle = await pipeKafka(AppModule, {transport: broker.transport()});
await handle.producer.send("orders.created", {id: "x", total: 1, customer: "a"}, {key: "x"});
```

These specs do **not** prove Kafka delivery semantics — group membership, rebalancing, commit ordering.
The `MemoryBroker` implements routing by key, offset order and group sharing; it is not a Kafka emulator
and not a production path.

## Pitfalls

**Routes match in declaration order.** A bare `<id>` placeholder is greedy, so `/orders/stats` and
`/orders/<id>/consumed` must be declared **before** it.

**resty uses `<id>`, not `:id`.** `@GET(":id")` never registers a route at all.

**`fromBeginning` defaults to the current end of the partition.** `true` re-reads the whole topic whenever
a *new* group starts, which fills the ledger with records already handled. For a deterministic in-memory
spec the opposite applies: `initialOffset` is recomputed from the log tail on every drain, so a record
appended to a non-empty log can be skipped — set `fromBeginning: true` there.

**`KAFKA_PORT` in `docker-compose.yml` only moves the published port.** The broker still advertises
`localhost:9092`, so a client aimed at another port bootstraps and then fails its first metadata request.

**A tombstone is not an empty object.** `null` is a delete under log compaction, and `undefined` is a bug —
the producer refuses to encode it rather than turning it into a silent delete.

## Where to go next

- [Kafka usage](../documentation/kafka/usage.md) — the transport, the producer and the lifecycle
- [Delivery](../documentation/kafka/delivery.md) — commit strategies, retry and the dead-letter topic
- [Configuration](../documentation/kafka/configuration.md) — brokers, SASL, TLS and consumer tuning
- [Chat system](chat-system.md) — the same shared-graph pattern, with a broker that fans out over STOMP
- [REST and gRPC](grpc-resty.md) — two protocols, one module graph