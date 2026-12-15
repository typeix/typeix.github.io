---
template: main.html
title: "@typeix/resty-bullmq"
description: >-
  The @typeix/resty-bullmq package: BullMQ queue controllers, a producer and a per-job child
  injector for resty, with decorators discovered from the module graph.
---
# @typeix/resty-bullmq

BullMQ queues for the [resty](resty.md) framework.

Write a controller and decorate a method with the job it handles. `bullmq` owns the queue on Redis —
waiting, active, completed and failed jobs, retries and concurrency — and this package owns the
integration: controllers discovered from the module graph, **a child injector per job** by default,
job values injected as parameters, interceptors and a producer published on the shared injector.

!!! info "Release"

    `@typeix/resty-bullmq` arrived in **Typeix 9.8.0** and is current at **10.0.0**.

## Requirements

- Node.js `^26.0.0`
- `@typeix/resty` `^10.0.0`
- a BullMQ-supported Redis driver (`ioredis`, or another driver BullMQ accepts) to talk to a real queue

## Install

```bash
npm i @typeix/resty-bullmq bullmq ioredis
```

`bullmq` comes as a dependency. `ioredis` is an optional peer: install it when BullMQ connects with
connection options or a URL, or pass an already built Redis client as `connection`.

## Quick start

```ts
import {BullMQController, Job, JobAttempt, JobData, JobId} from "@typeix/resty-bullmq";

@BullMQController({queue: "emails"})
export class EmailsController {
  constructor(private readonly mailer: MailerService) {}

  @Job("send-email")
  async send(
    @JobData() payload: {to: string; subject: string},
    @JobId() id: string,
    @JobAttempt() attempt: number
  ): Promise<void> {
    await this.mailer.send(payload.to, payload.subject, {idempotencyKey: id, attempt});
  }
}
```

```ts
import {RootModule} from "@typeix/resty";
import {BullMQConfiguration, pipeBullMQ} from "@typeix/resty-bullmq";

@BullMQConfiguration({
  connection: {host: "localhost", port: 6379},
  prefix: "orders"
})
@RootModule({
  shared_providers: [MailerService],
  controllers: [EmailsController]
})
class Application {}

const queue = await pipeBullMQ(Application);
process.on("SIGTERM", () => void queue.stop());
```

Enqueue from anywhere the injector reaches:

```ts
import {Injectable} from "@typeix/resty";
import {QueueProducer} from "@typeix/resty-bullmq";

@Injectable()
export class OrderPublisher {
  constructor(private readonly queue: QueueProducer) {}

  async created(order: CreatedOrder): Promise<void> {
    await this.queue.add(
      "emails",
      "send-email",
      {to: order.email, subject: `Order ${order.id}`},
      {attempts: 3, backoff: {type: "fixed", delay: 1000}}
    );
  }
}
```

`pipeBullMQ` calls `createModuleInjector`, which reuses the graph `pipeServer` built, so a process
can serve HTTP and consume queues in the same application. A worker-only process needs no HTTP
server.

## How it works

```text
  QueueProducer.add("emails", "send-email", payload)
          │
          ▼
      ── Redis / BullMQ ──
          │
          ▼  one worker per queue
      BullMQWorker
          ├─ resolve the job name → exact @Job, then @Job("*")
          ├─ scope: "job" → child injector per job | "worker" | "singleton"
          ├─ interceptors → handler
          └─ throw → retry to attempts, @OnJobError on the final failure
```

Four properties follow from that shape:

- **The default scope gives a job the isolation of a request.** `scope: "job"` builds a fresh child
  injector per job and destroys it afterwards, so tenant or job state cannot leak between jobs.
- **One worker per queue.** Controllers that declare the same queue share a worker and must agree on
  its `concurrency`; a job name is claimed once per queue.
- **Boot validation over surprises.** A controller with no `@Job`, two handlers for one name on one
  queue, or conflicting concurrency fails `pipeBullMQ` with the controller named.
- **The producer is a shared service.** `QueueProducer` is published on the shared injector, so a
  provider in any module injects it without a special bootstrap.

## Configuration

Declare defaults on the root module; `pipeBullMQ(Class, options)` wins per key.

| Option | Default | Meaning |
|---|---|---|
| `connection` | required without a transport | connection options, a Redis URL or a Redis client |
| `prefix` | BullMQ default | key prefix shared by every queue and worker |
| `defaultJobOptions` | `{}` | merged into every `QueueProducer.add` / `addBulk` |
| `concurrency` | `1` | worker concurrency when a controller declares none |
| `autoStart` | `true` | start consuming when the pipe runs; `false` waits for `handle.start()` |

`pipeBullMQ` also takes `transport` (a `BullMQTransport`), `interceptors` (application wide) and
`logger`. `mergeBullMQConfiguration` and `bullmqConfigurationOf` compose and read declarations.
See [Configuration](../documentation/bullmq/configuration.md) for every field and validation rule.

## Controllers, handlers and scopes

`@BullMQController({queue, providers?, interceptors?, scope?, concurrency?})` declares a controller
in `@RootModule({controllers})`. `@Job(name)` marks a handler; `@Job("*")` is the catch-all for a
queue, and an exact match wins over it.

| Scope | Instance lifetime |
|---|---|
| `"job"` *(default)* | a child injector per job, destroyed when the job finishes |
| `"worker"` | one instance per queue worker, destroyed on `stop()` |
| `"singleton"` | one instance for the process |

Job values are available as parameters (`@JobData`, `@JobName`, `@JobId`, `@JobQueue`,
`@JobAttempt`, `@JobTimestamp`, `@JobContext`, `@JobFailure`) and, for a `scope: "job"` controller,
as property-injected tokens (`JOB_DATA`, `JOB_ID`, ...) in providers built for the job. See
[Controllers and handlers](../documentation/bullmq/controllers.md).

## Producer, interceptors and errors

`QueueProducer` exposes `add`, `addBulk`, `getJob` and `counts`. `BullMQInterceptor` wraps a job like a
resty interceptor and may return a wrapped result or refuse the job. `new BullMQError(message, false)`
marks a failure that should not be retried; `@OnJobError()` observes a permanently failed job once.

`pipeBullMQ` returns a `BullMQHandle` with `start()`, `stop()`, `health()`, `worker` and `producer`.
See [Operations](../documentation/bullmq/operations.md) for shutdown, health, interceptors, retries
and the in-memory test transport.

## Telemetry

When a telemetry provider is published under the `TELEMETRY` token, each job runs inside a
`bullmq.process <queue>` span with `messaging.system: "bullmq"`, `messaging.destination.name`,
`bullmq.job.name`, `bullmq.job.id`, `bullmq.attempt` and `typeix.bullmq.controller`. A thrown error is
recorded and rethrown unchanged, and the span always ends. Without a provider no span is created.

## Guides

- [Quick start](../documentation/bullmq/quick-start.md)
- [Usage](../documentation/bullmq/usage.md) — the model, wiring, handlers, producer, interceptors
- [Controllers and handlers](../documentation/bullmq/controllers.md) — options, parameters, scopes, tokens
- [Configuration](../documentation/bullmq/configuration.md) — every option and validation
- [Operations](../documentation/bullmq/operations.md) — shutdown, health, retries, testing, telemetry

## API reference

### Decorators

| Export | Kind | Purpose |
|---|---|---|
| `@BullMQController(options)` | class decorator | declare a queue controller |
| `@Job(name)` | method decorator | the handler for a job name, or `"*"` |
| `@OnJobError()` | method decorator | observe a permanently failed job |
| `@BullMQConfiguration(config)` | class decorator | connection and worker defaults on the root module |
| `@JobData()`, `@JobName()`, `@JobId()`, `@JobQueue()`, `@JobAttempt()`, `@JobTimestamp()`, `@JobContext()`, `@JobFailure()` | parameter decorators | inject job values |

### Functions and classes

| Export | Purpose |
|---|---|
| `pipeBullMQ(Class, options?)` | start every queue worker and return a `BullMQHandle` |
| `QueueProducer` | the injectable producer: `add`, `addBulk`, `getJob`, `counts` |
| `BullMQError` | a failure, with `retryable` |
| `BullMQHealth` | `snapshot()` and `ready()` over the queue workers |
| `BullMQWorker` | one worker per queue |
| `BullMQJsTransport`, `MemoryQueueTransport` | the real seam and the in-process test transport |
| `mergeBullMQConfiguration(declared, explicit)`, `bullmqConfigurationOf(Class)` | configuration helpers |
| `getBullMQDefinitions(moduleInjector)`, `validateDefinitions(definitions)` | discovery and boot validation |
| `applyInterceptors`, `interceptorContextOf` | the interceptor chain |

### Types

| Export | Purpose |
|---|---|
| `BullMQConfig`, `PipeBullMQOptions`, `BullMQControllerOptions`, `BullMQScope` | configuration shapes |
| `BullMQHandle`, `EnqueuedJob`, `BulkJob` | pipe handle and producer results |
| `BullMQJobContext`, `BullMQJob`, `BullMQJobSnapshot`, `QueueCounts` | job views |
| `BullMQTransport`, `BullMQQueueSeam`, `BullMQWorkerSeam`, `BullMQProcessor`, `BullMQWorkerOptions` | transport seam |
| `BullMQInterceptor`, `BullMQInterceptorContext` | per-job interceptors |
| `BullMQHealthSnapshot`, `BullMQQueueHealth` | health shapes |
| `QueueJobOptions` | BullMQ `JobsOptions` |
| `JOB_DATA`, `JOB_NAME`, `JOB_ID`, `JOB_QUEUE`, `JOB_ATTEMPT`, `JOB_TIMESTAMP`, `JOB_CONTEXT`, `JOB_FAILURE` | injector tokens |

## Relation to other packages

| Package | Relation |
|---|---|
| [`@typeix/resty`](resty.md) | controllers, the module injector, `createModuleInjector` and the `TELEMETRY` contract |
| [`@typeix/di`](di.md) | the per-job child injector and provider resolution |
| [`@typeix/modules`](modules.md) | module metadata the controller is discovered from |
| [`@typeix/resty-observe`](resty-observe.md) | implements the telemetry provider that produces `bullmq.process` spans |
| [`@typeix/resty-caching`](resty-caching.md) | a method interceptor caches a job handler the same way it caches a controller method |

## Not in v1

| Not supported | Why |
|---|---|
| repeatable/cron jobs API | schedule from a dedicated job or the application's scheduler; workers still handle the jobs |
| BullMQ flows and job dependencies | the handler contract is one job at a time |
| queue events, rate limiting, dynamic prioritisation | direct BullMQ API on the client, not core decorators |
| pausing/draining queues | `QueueProducer` is for enqueue and inspection; use BullMQ's admin API |
| a durable in-memory queue | `MemoryQueueTransport` is a test double, not persistence |
| a security guard bridge | job payloads carry data; an interceptor or provider implements the check |
| keeping payloads in Redis unless configured | set `removeOnComplete` / `removeOnFail` in `defaultJobOptions` or per job |

**At-least-once is a promise with conditions.** BullMQ retries a job whose handler threw; a crash
after the side effect and before BullMQ records completion can run the handler again. Use the job id
or your own idempotency key for side effects that must happen once.
