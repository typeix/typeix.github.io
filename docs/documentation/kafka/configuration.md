---
template: main.html
title: Kafka configuration
description: >-
  Every @KafkaConfiguration option with its default, the pipe options, deserializers, and how
  validation fails at class definition.
---
# Kafka configuration

Configuration is declared once, on the root module, the way the other transports do it:

```ts
import {RootModule} from "@typeix/resty";
import {KafkaConfiguration} from "@typeix/resty-kafka";

@KafkaConfiguration({
  brokers: ["broker-1:9092", "broker-2:9092"],
  clientId: "orders-service",
  ssl: true,
  sasl: {mechanism: "scram-sha-512", username: process.env.KAFKA_USER!, password: process.env.KAFKA_PASS!},
  producer: {acks: -1, idempotent: true},
  consumer: {sessionTimeout: 30_000, heartbeatInterval: 3_000, maxBytesPerPartition: 1_048_576},
  commit: "after-success",
  retry: {attempts: 3, backoff: {initial: 200, max: 5_000, factor: 2}},
  deadLetter: true,
  deserializer: "json",
  autoStart: true
})
@RootModule({shared_providers: [], controllers: [OrdersController]})
class Application {}
```

Values are checked when the decorator is applied, so an empty broker list, a broker without a port, an
unknown commit strategy or a negative retry count throws at class definition with the option named —
before the process has a chance to look healthy.

## Options

| Option | Type | Default | Notes |
|---|---|---|---|
| `brokers` | `Array<string>` | **required** | `host:port` entries |
| `clientId` | `string` | – | the name the broker shows in metrics |
| `ssl` | `boolean` | `false` | TLS to the broker |
| `sasl` | `{mechanism, username, password}` | – | `plain`, `scram-sha-256`, `scram-sha-512` |
| `producer` | `{acks?, idempotent?, timeout?}` | – | `acks: -1` waits for all in-sync replicas |
| `consumer` | `{sessionTimeout?, heartbeatInterval?, maxBytesPerPartition?, partitionsConsumedConcurrently?}` | kafkajs defaults | |
| `commit` | `"after-success" \| "batch-end" \| "manual"` | `"after-success"` | see [Delivery](delivery.md) |
| `retry` | `{attempts?, backoff?}` | 3 retries, 200 → 5000 ms | `attempts` counts retries, not tries |
| `deadLetter` | `boolean \| string` | `true` | `true` → `<topic>.dlt` |
| `deserializer` | `"json" \| "buffer" \| function` | `"json"` | a throw is permanent |
| `autoStart` | `boolean` | `true` | `false` leaves the groups stopped until `start()` |

### `producer`

| Key | Meaning |
|---|---|
| `acks` | `-1` (all in-sync replicas), `1` (the leader), `0` (fire and forget) |
| `idempotent` | the client's own dedupe of retried publishes; on by default in kafkajs |
| `timeout` | milliseconds to wait for an ack |

### `consumer`

| Key | Meaning |
|---|---|
| `sessionTimeout` | how long the group waits before declaring a member dead |
| `heartbeatInterval` | how often a member proves it is alive; keep it under a third of the session timeout |
| `maxBytesPerPartition` | the fetch size per partition |
| `partitionsConsumedConcurrently` | partitions this member processes in parallel |

Raising `partitionsConsumedConcurrently` raises throughput and lowers ordering guarantees **within a
member** — a partition is still processed one batch at a time, but two partitions of the same instance
may interleave.

## Deserializers

| Value | Body a handler receives |
|---|---|
| `"json"` *(default)* | the parsed value; `null` for a tombstone |
| `"buffer"` | the raw `Buffer` |
| `(value, message) => unknown` | whatever you return |

```ts
@KafkaConfiguration({
  brokers: ["localhost:9092"],
  deserializer: (value, message) =>
    value === null ? null : JSON.parse(value.toString("utf8")).payload
})
```

A throw from a deserializer is treated as permanent — the same bytes fail again — so the record goes to
the dead-letter topic without a retry.

## The pipe

`pipeKafka` accepts the same keys and wins per key. `retry` and `consumer` merge per key, so an override
that only widens `attempts` keeps the declared backoff. Three options describe the process rather than
the application:

```ts
import {MemoryBroker, pipeKafka} from "@typeix/resty-kafka";

const kafka = await pipeKafka(Application, {
  transport: new MemoryBroker().transport(),   // skip kafkajs entirely
  interceptors: [tracing],
  logger: {debug: console.log, error: console.error}
});
```

| Option | Purpose |
|---|---|
| `transport` | the client seam; a test uses the in-memory one, and `brokers` becomes optional |
| `interceptors` | application-wide interceptors, run before any controller's own |
| `logger` | the log sink, defaults to the application's `Logger` |

## Two configuration styles

Both are supported and they compose:

```ts
/** declared: the whole application, including a pipe called without options */
@KafkaConfiguration({brokers: ["localhost:9092"]})
@RootModule({shared_providers: [], controllers: [OrdersController]})
class Application {}

/** explicit: one process, one environment */
const kafka = await pipeKafka(Application, {clientId: process.env.HOSTNAME});
```

`mergeKafkaConfiguration(declared, explicit)` is exported if you need the effective object for a log
line or a diagnostic endpoint.

## The native alternative

The client is behind a `KafkaTransport` seam, and `KafkaJsTransport` is the implementation shipped. A
confluent client — for its librdkafka failover and performance — is an adapter over the same interface,
not a rewrite of the controllers:

```ts
import {KafkaTransport, pipeKafka} from "@typeix/resty-kafka";

const kafka = await pipeKafka(Application, {transport: myConfluentTransport});
```

The seam is small on purpose: `producer()`, `consumer({groupId, fromBeginning})`, `topics()`,
`disconnect()`.

## Next

- [Operations](operations.md) — health, shutdown, a broker for the tests
- [Security](security.md) — topic rules from `@typeix/resty-security`
