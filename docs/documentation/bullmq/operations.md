---
template: main.html
title: BullMQ operations, retries and testing
description: >-
  Running @typeix/resty-bullmq in production: shutdown, health, the producer, interceptors, retries,
  @OnJobError, telemetry and the MemoryQueueTransport test double.
---
# BullMQ operations, retries and testing

## Lifecycle

```ts
const queue = await pipeBullMQ(Application);

process.on("SIGTERM", async () => {
  await queue.stop();
  process.exit(0);
});
```

| Member | Behaviour |
|---|---|
| `start()` | start every worker; idempotent, and a no-op after `stop()` |
| `stop()` | stop workers, wait for in-flight jobs, destroy held instances, detach the producer and disconnect the transport; idempotent |
| `health()` | `{status: "up" \| "down", queues, checkedAt}` |
| `moduleInjector` | the module injector the controllers resolve from |
| `workers` | one `BullMQWorker` per queue |
| `producer` | the attached `QueueProducer` |

`autoStart: false` starts nothing until `handle.start()`, which is useful behind a readiness gate or
in a test that inspects the waiting state first.

A second `pipeBullMQ` call for the same root module logs a warning and returns the existing handle, so
a duplicate mount cannot double-start workers.

### Readiness

Each queue entry in `health().queues` reports `queue`, `running`, `handlers` and `concurrency`. The
`BullMQHealth` class also exposes `ready()` as `{ready, snapshot}`, where `status: "up"` maps to
`ready: true` and the snapshot stays available for logging why a queue is not running.

## Producer

`QueueProducer` is published on the shared injector by `pipeBullMQ`, so any provider in any module
injects it:

```ts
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

| Method | Behaviour |
|---|---|
| `add(queue, name, data?, options?)` | add one job; returns `{id, queue, name}`; `data` defaults to `{}` |
| `addBulk(queue, jobs)` | add several jobs; uses the transport's `addBulk` when present, otherwise one `add` per entry |
| `getJob(queue, id)` | a snapshot (`state`, `attemptsMade`, `progress`, `returnvalue`, `failedReason`) or `undefined` |
| `counts(queue)` | counts per job state |

Options merge as `{...defaultJobOptions, ...perJobOptions}`. Calling the producer before `pipeBullMQ`
attached a transport throws a `BullMQError` with `retryable: false`, and an empty queue name or job
name is refused the same way.

## Interceptors

```ts
import {BullMQError, BullMQInterceptor} from "@typeix/resty-bullmq";

export const audit: BullMQInterceptor = {
  async intercept(context, next) {
    if (context.queue === "emails" && context.data?.blocked === true) {
      throw new BullMQError("blocked recipient", false);
    }
    return await next();
  }
};
```

The interceptor context carries `path` (`/queue`), `queue`, `jobName`, `jobId`, `attempt` and `data`.
`next()` returns the handler's value, so an interceptor may wrap or replace it. Application
interceptors from `pipeBullMQ({interceptors})` run first, then the controller's own. A throw refuses the
job; `BullMQError(message, false)` stops retries.

## Errors and retries

`new BullMQError(message, retryable = true)` marks a failure. `retryable: false` fails the job on the
current attempt; the real transport converts it to BullMQ's `UnrecoverableError`. An error whose
`name` is `"UnrecoverableError"` is treated the same way.

A handler throw fails the job and lets BullMQ apply the job's `attempts` and `backoff`.

`@OnJobError()` observes a job that permanently failed — the last allowed attempt, or an
unrecoverable error. It runs once, not on intermediate retries:

```ts
@BullMQController({queue: "emails"})
export class EmailsController {
  @Job("send-email")
  async send(@JobData() payload: SendEmail): Promise<void> {
    await this.mailer.send(payload);
  }

  @OnJobError()
  async failed(@JobFailure() error: Error, @JobData() payload: SendEmail): Promise<void> {
    await this.alerts.report(error, payload);
  }
}
```

A throw from the hook is logged and swallowed; it never replaces the job failure or stops the worker.

## Telemetry

When a telemetry provider is published under the `TELEMETRY` token, each job yields a
`bullmq.process <queue>` span (kind `internal`) with `messaging.system: "bullmq"`,
`messaging.destination.name`, `bullmq.job.name`, `bullmq.job.id`, `bullmq.attempt` and
`typeix.bullmq.controller`. The span wraps the interceptor chain and the handler; a thrown error is
recorded and rethrown unchanged, and the span always ends. A child span from `@TracedMethod` or a
cache decorator inside the handler nests under it. Without a provider no span is created.

## Testing with the in-memory transport

```ts
import {MemoryQueueTransport, pipeBullMQ} from "@typeix/resty-bullmq";

const transport = new MemoryQueueTransport();
const queue = await pipeBullMQ(Application, {transport, autoStart: false});
const {id} = await queue.producer.add("emails", "send-email", {to: "a@example.com"});
await queue.start();
const job = await queue.producer.getJob("emails", id);
const snapshots = transport.jobs("emails");
```

Use `autoStart: false` when a test needs to assert the waiting state before consumption.
`MemoryQueueTransport.jobs(queueName?)` returns snapshots for assertions. Its retries are scheduled
in-process after `backoff.delay`; there is no Redis and no persistence. The transport seam is
`BullMQTransport`; `BullMQJsTransport` accepts a fake `bullmq` client through its second constructor
argument for mapping tests that must not connect to Redis.

## Delivery semantics

**At-least-once is a promise with conditions.** BullMQ retries a job whose handler threw; a crash
after the side effect and before BullMQ records completion can run the handler again. Use the job id
or your own idempotency key for side effects that must happen once.

## Limits

| Not supported in v1 | Why |
|---|---|
| repeatable/cron jobs | schedule from a dedicated job or an external scheduler; workers still handle the jobs |
| BullMQ flows and job dependencies | the handler contract is one job at a time |
| queue events, rate limiting, dynamic prioritisation | use BullMQ's own API on the client |
| pausing/draining queues | `QueueProducer` is for enqueue and inspection |
| a durable in-memory queue | `MemoryQueueTransport` is a test double |

## Next

- [Quick start](quick-start.md)
- [Usage](usage.md)
- [Controllers](controllers.md)
- [Configuration](configuration.md)
