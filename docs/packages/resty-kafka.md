---
template: main.html
title: "@typeix/resty-kafka"
description: >-
  The @typeix/resty-kafka package: Kafka consumers and a producer for resty, with one worker per
  partition assignment, explicit commit strategies and a dead-letter topic.
---
# @typeix/resty-kafka

Kafka for the [resty](resty.md) framework.

Write a controller and decorate a method with the topic it consumes. `kafkajs` owns the protocol —
connections, group membership, fetch and commit — and this package owns the integration: controllers
discovered from the module graph, one worker per **partition assignment**, commit strategies you can
reason about, and a dead-letter topic for records that cannot be handled.

!!! info "Release"

    `@typeix/resty-kafka` ships with **Typeix 9.5.0**.

## Requirements

- Node.js `^26.0.0`
- `@typeix/resty` `^10.2.0`

## Install

```bash
npm i @typeix/resty-kafka
```

`kafkajs` comes with it, and so does `@typeix/resty-security` for the topic guard. The client is behind
a seam, so a different implementation is a transport choice rather than a rewrite.

## Quick start

```ts
import {KafkaBody, KafkaController, KafkaKey, Topic} from "@typeix/resty-kafka";

@KafkaController({groupId: "orders-worker"})
export class OrdersController {
  constructor(private readonly orders: OrdersService) {}

  @Topic("orders.created")
  async created(@KafkaBody() order: OrderCreated, @KafkaKey() key: string): Promise<void> {
    await this.orders.handle(order, {idempotencyKey: key});
  }
}
```

```ts
import {RootModule} from "@typeix/resty";
import {KafkaConfiguration, pipeKafka} from "@typeix/resty-kafka";

@KafkaConfiguration({brokers: ["localhost:9092"], clientId: "orders-service"})
@RootModule({shared_providers: [OrdersService], controllers: [OrdersController]})
class Application {}

const kafka = await pipeKafka(Application);
process.on("SIGTERM", () => void kafka.stop());
```

Publishing is a service away:

```ts
const publisher = new OrderPublisher(kafka.producer);
await publisher.created(order);
```

## How it works

```text
  producer ──▶ KafkaProducer (injectable)
                  │  JSON · UTF-8 · bytes · tombstone
                  ▼
              ── broker ──
                  ▼  one fetch batch per partition
          KafkaGroup (one per groupId)
                  │  assignment diffed on GROUP_JOIN / REBALANCING
                  ▼
          worker per partition  ← created on assign, destroyed on revoke
                  │  decode · interceptors · handler
                  ▼
          commit per strategy · dead letter on failure
```

Three properties follow from that shape:

- **The unit of isolation is the assignment, not the call.** A rebalance destroys the worker that lost
  a partition, so per-partition state cannot follow records to another member.
- **Commits are explicit.** The client's `autoCommit` would commit before the handler returns, which
  is at-most-once; this package always commits after success, at the end of a batch, or when the
  handler says so.
- **A failure has a destination.** After the retry budget the record goes to `<topic>.dlt` with its
  key, its headers and the reason, and the partition moves on.

## What it decides for you

| Decision | Default | Change it with |
|---|---|---|
| instance lifetime | per partition assignment | `scope: "message" \| "singleton"` |
| commit timing | after the handler returned | `commit: "batch-end" \| "manual"` |
| retries | 3, exponential 200 → 5000 ms | `retry: {attempts, backoff}` |
| failure destination | `<topic>.dlt` | `deadLetter: "topic" \| false` |
| decoding | JSON | `deserializer: "buffer" \| fn` |
| start on boot | yes | `autoStart: false` |

## Guides

- [Quick start](../documentation/kafka/quick-start.md)
- [Usage](../documentation/kafka/usage.md) — lifetime, topics, parameters, batches
- [Delivery](../documentation/kafka/delivery.md) — commits, retries, dead letters
- [Configuration](../documentation/kafka/configuration.md)
- [Operations](../documentation/kafka/operations.md) — health, shutdown, testing
- [Security](../documentation/kafka/security.md) — topic rules

## API reference

### Entry points

| Export | Kind | Purpose |
|---|---|---|
| `pipeKafka(Class, options?)` | function | join every group, returns a `KafkaHandle` |
| `KafkaHandle` | type | `start()`, `stop()`, `health()`, `producer`, `groups`, `moduleInjector` |
| `PipeKafkaOptions` | type | `KafkaConfig` plus `transport`, `interceptors`, `logger` |
| `KafkaGroup` | class | one consumer per `groupId`; useful only when wiring a transport yourself |
| `KafkaGroupDependencies`, `KafkaGroupLogger` | type | what `new KafkaGroup(...)` needs |
| `KafkaHealth` | class | `snapshot()` and `ready()` over a set of groups |
| `KafkaHealthSnapshot`, `KafkaGroupHealth`, `KafkaPartitionHealth` | type | the shape those methods return |

### Decorators

| Export | Kind | Purpose |
|---|---|---|
| `@KafkaController({groupId, providers?, interceptors?, scope?, fromBeginning?})` | decorator | a consumer controller |
| `KafkaControllerOptions`, `KafkaScope`, `KAFKA_CONTROLLER`, `kafkaControllerOf` | types / const / function | its options and metadata |
| `@Topic(pattern, {batch?})`, `TopicOptions`, `KafkaHandlerMetadata` | decorator / types | bind a handler to a topic |
| `@OnKafkaError()` | decorator | observe a failed record |
| `@KafkaBody`, `@KafkaBatch`, `@KafkaMessage`, `@KafkaKey`, `@KafkaHeaders`, `@KafkaHeader`, `@KafkaPartition`, `@KafkaOffset`, `@KafkaTimestamp`, `@KafkaContextParam`, `@KafkaFailure` | decorator | handler parameters |
| `KafkaContext` | type | `commitOffsets`, `pause`, `resume`, `seek` |
| `@KafkaConfiguration(config)`, `KafkaConfig`, `CommitStrategy`, `Deserializer`, `RetryPolicy`, `KAFKA_CONFIGURATION`, `kafkaConfigurationOf`, `mergeKafkaConfiguration` | decorator / types / function | transport configuration |

### Transport

| Export | Kind | Purpose |
|---|---|---|
| `KafkaTransport`, `KafkaConsumerSeam`, `KafkaProducerSeam` | type | the seam; implement it to use another client |
| `KafkaJsTransport`, `KafkaJsTransportConfig` | class / type | the shipped `kafkajs` implementation |
| `KafkaError` | class | a failure, with `retryable` deciding whether a retry could help |
| `KafkaRecord` | type | the record as received; `KafkaMessage` is the same type |
| `KafkaBatchPayload` | type | the batch handed to `@KafkaBatch()` |
| `GroupAssignment`, `TopicPartitionOffset`, `ConsumerRunOptions` | type | assignment map, an offset, and what `run()` accepts |
| `MemoryBroker`, `MemoryBrokerOptions` | class / type | the in-memory broker, for tests only |

### Producer

| Export | Kind | Purpose |
|---|---|---|
| `KafkaProducer` | class | the injectable producer |
| `PublishOptions` | type | `key`, `headers`, `partition` |

### Interceptors and security

| Export | Kind | Purpose |
|---|---|---|
| `KafkaInterceptor`, `KafkaInterceptorContext`, `applyInterceptors` | type / function | the per-record chain |
| `guard`, `guardsFrom`, `buildGuard`, `credentialOf`, `guardScope` | function | rules from `@typeix/resty-security` |
| `GuardOptions` | type | `tokenHeader`, `tokenPrefix`, `authenticator` |
| `IKafkaLifecycle` | type | `afterRevoke`, called before the injector is destroyed |

### Helpers

| Export | Kind | Purpose |
|---|---|---|
| `getKafkaDefinitions`, `KafkaDefinition`, `KafkaHandler` | function / types | what discovery produces |
| `validateDefinitions`, `validateHandlerShape`, `expandTopics`, `matchesTopic` | function | boot validation and pattern matching |
| `decode`, `deserializerOf` | function | payload decoding |
| `withRetry`, `isPermanent`, `DEFAULT_RETRY`, `RetryOutcome` | function / const / type | the retry policy |
| `deadLetterTopicOf`, `deadLetterHeaders`, `publishDeadLetter`, `DEAD_LETTER_SUFFIX` | function / const | the dead-letter contract, for triage tooling |

## Relation to other packages

| Package | Relation |
|---|---|
| [`@typeix/resty`](resty.md) | `pipeKafka` reuses its module injector, or builds it |
| [`@typeix/resty-security`](resty-security.md) | `guard` reads its rules; a rule covers a topic the way it covers a route |
| [`@typeix/resty-grpc`](resty-grpc.md) | the other worker transport: per call instead of per partition |
| [`@typeix/resty-ws`](resty-ws.md) | per connection; the contrast that makes the lifetime table matter |
| [`@typeix/di`](di.md) | the partition injector, `IAfterConstruct`, provider scoping |

## Not in v1

| Not supported | Why |
|---|---|
| request/reply over Kafka | it hides a queue behind an rpc shape, and most teams should not |
| exactly-once (transactions) | needs `read_committed` consumers and a documented producer id |
| schema registry (Avro / Protobuf) | a `Deserializer` implementation, not core |
| Kafka Streams / ksqlDB | a different product |
| a dedupe store | idempotency is the application's; the package gives it the key |

**At-least-once is a promise with conditions.** A rebalance during a batch, a crash between the
handler and the commit, or a producer retry can deliver a record twice. The package makes the window
small and the record recoverable; it cannot make a handler idempotent for you.
