---
template: main.html
title: BullMQ configuration
description: >-
  Every @BullMQConfiguration option with its default, the pipe options, merging helpers and the
  connection forms accepted by @typeix/resty-bullmq.
---
# BullMQ configuration

Declare defaults once on the root module with `@BullMQConfiguration(config)`. `pipeBullMQ(Class,
options)` accepts the same fields and wins per key; `defaultJobOptions` merge one level.

```ts
import {RootModule} from "@typeix/resty";
import {BullMQConfiguration} from "@typeix/resty-bullmq";

@BullMQConfiguration({
  connection: {host: "localhost", port: 6379, password: process.env.REDIS_PASSWORD},
  prefix: "orders",
  concurrency: 4,
  autoStart: true,
  defaultJobOptions: {attempts: 3, backoff: {type: "exponential", delay: 500}}
})
@RootModule({shared_providers: [], controllers: [EmailsController]})
class Application {}
```

Values are validated when the decorator is applied, so a missing `connection`, a non-object
connection, an empty `prefix`, a non-positive integer `concurrency` or a non-boolean `autoStart` fails
at class definition with the option named.

## Options

| Option | Type | Default | Meaning |
|---|---|---|---|
| `connection` | object \| string \| Redis client | required without a transport | how BullMQ reaches Redis |
| `prefix` | `string` | BullMQ default | key prefix shared by every queue and worker |
| `defaultJobOptions` | `JobsOptions` | `{}` | merged into every `QueueProducer.add` / `addBulk` call |
| `concurrency` | `number` | `1` | worker concurrency when a controller declares none |
| `autoStart` | `boolean` | `true` | start consuming when the pipe runs; `false` waits for `handle.start()` |

### `connection`

Three forms are accepted and passed through to `bullmq`:

```ts
// options
connection: {host: "localhost", port: 6379, password: "secret", db: 0, tls: {}}
// URL string
connection: "redis://localhost:6379"
// an already built Redis client
connection: myRedisClient
```

`ioredis` is an optional peer of the package. Install it when BullMQ connects with options or a URL,
or pass a client you already own. A connection of any other shape fails validation.

### `defaultJobOptions`

Merged one level under per-job options:

```ts
defaultJobOptions: {attempts: 3, backoff: {type: "exponential", delay: 500}}
```

`QueueProducer.add(queue, name, data, {attempts: 5})` produces `{attempts: 5, backoff: ...}`. Set
`removeOnComplete` / `removeOnFail` here if completed jobs should not stay in Redis.

## Pipe options

`pipeBullMQ(Class, options?)` takes `Partial<BullMQConfig>` plus three process-level options:

| Option | Meaning |
|---|---|
| `transport` | a `BullMQTransport`; supplying one skips the `bullmq` client, makes `connection` optional and is how tests use `MemoryQueueTransport` |
| `interceptors` | application-wide `BullMQInterceptor`s, run before any controller's own |
| `logger` | log sink, defaults to the application's `Logger` |

```ts
const queue = await pipeBullMQ(Application, {
  transport: new MemoryQueueTransport(),
  autoStart: false,
  interceptors: [audit],
  logger
});
```

When a transport is supplied, `connection` is not required. Without one, `pipeBullMQ` builds a
`BullMQJsTransport` from the configuration and the `bullmq` module is loaded lazily on first use.

## Merging helpers

`mergeBullMQConfiguration(declared, explicit)` combines the decorator declaration with the pipe
options, the explicit value winning per key. `defaultJobOptions` merge one level, so an override that
only sets `attempts` keeps the declared `backoff`. `bullmqConfigurationOf(Class)` reads the
declaration back as a copy.

```ts
import {mergeBullMQConfiguration, bullmqConfigurationOf} from "@typeix/resty-bullmq";

const effective = mergeBullMQConfiguration(
  bullmqConfigurationOf(Application),
  {concurrency: 8}
);
```

## Transport seam

`BullMQTransport` is the client contract: `queue(name)` returns a queue seam (`add`, `addBulk?`,
`getJob`, `counts`, `close`) and `worker(options, process)` starts a worker seam. Two implementations
ship with the package:

| Class | Purpose |
|---|---|
| `BullMQJsTransport` | the `bullmq` client; the only file that loads `bullmq`, and its second constructor argument accepts a fake client |
| `MemoryQueueTransport` | an in-process transport for tests and queue applications without Redis |

`MemoryQueueTransport` models waiting/active/completed/failed states, concurrency, `attempts`,
`jobId` deduplication, `BullMQError` with `retryable: false`, progress, job logs and a delayed retry
backoff (scheduled in-process after `backoff.delay`). It is not a durability layer and jobs do not
survive the process.

## Next

- [Quick start](quick-start.md)
- [Usage](usage.md)
- [Controllers](controllers.md)
- [Operations](operations.md)
