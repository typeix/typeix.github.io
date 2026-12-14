---
template: main.html
title: BullMQ usage
description: >-
  How @typeix/resty-bullmq works: queue controllers, @Job handlers, per-job scopes, job parameters,
  the injectable producer, interceptors, retries and telemetry.
---
# BullMQ usage

A `@BullMQController` is a queue consumer. `bullmq` owns the queue on Redis — waiting, active,
completed and failed jobs, retries and concurrency — and this package owns the integration into the
module graph: discovery, a child injector per job, job values, interceptors and a producer.

## Wiring

```ts
import {RootModule} from "@typeix/resty";
import {BullMQConfiguration, pipeBullMQ} from "@typeix/resty-bullmq";

@BullMQConfiguration({connection: {host: "localhost", port: 6379}})
@RootModule({
  shared_providers: [Database],
  controllers: [EmailsController, ReportsController]
})
class Application {}

const queue = await pipeBullMQ(Application);
```

`pipeBullMQ` calls `createModuleInjector`, which reuses the graph `pipeServer` built when the process
also serves HTTP, or builds it when the process is worker-only. It returns a `BullMQHandle`:

| Member | Purpose |
|---|---|
| `moduleInjector` | the module injector the controllers resolve from |
| `workers` | one `BullMQWorker` per queue |
| `producer` | the attached `QueueProducer` |
| `start()` | start consuming; idempotent, and a no-op after `stop()` |
| `stop()` | stop workers, wait for in-flight jobs, destroy held instances and close the transport |
| `health()` | the `BullMQHealthSnapshot` of every queue worker |

One worker runs per **queue**, not per controller. Controllers sharing a queue must agree on its
`concurrency` and must not claim the same job name.

## Controllers and handlers

```ts
@BullMQController({queue: "reports", concurrency: 2})
export class ReportsController {
  @Job("daily")
  async daily(@JobData() payload: {day: string}): Promise<void> {
    await this.reports.build(payload.day);
  }

  @Job("*")
  async any(@JobName() name: string, @JobData() payload: unknown): Promise<void> {
    this.logger.warn({name, payload});
  }
}
```

`@Job(name)` marks the handler for a job name. `@Job("*")` receives names that have no exact handler
on the same queue; an exact handler wins over the catch-all even when they live on different
controllers. A job that matches neither fails with a non-retryable error.

Validation runs in `pipeBullMQ` before any worker starts:

- a controller with no `@Job` handler,
- two handlers for the same job name on the same queue,
- two controllers on one queue declaring different `concurrency`,
- a missing `connection` without a `transport`,

all throw with the controller, queue and job named. See [Controllers](controllers.md) for the full
option list.

## Parameters

| Parameter | Injects |
|---|---|
| `@JobData()` | the job payload |
| `@JobName()` | the job name |
| `@JobId()` | the job id |
| `@JobQueue()` | the queue name |
| `@JobAttempt()` | the current attempt, starting at 1 |
| `@JobTimestamp()` | the creation timestamp, epoch milliseconds |
| `@JobContext()` | a `BullMQJobContext`: ids, attempt, `opts`, `updateProgress()`, `log()` |
| `@JobFailure()` | the error on an `@OnJobError()` hook |

```ts
@Job("send-email")
async send(
  @JobData() payload: SendEmail,
  @JobContext() context: BullMQJobContext
): Promise<{sent: string}> {
  await context.updateProgress({percent: 10});
  await context.log("sending");
  return {sent: payload.to};
}
```

The handler's return value becomes the job's return value. A throw fails the job and lets BullMQ apply
its `attempts` and `backoff`.

## Scopes

| Scope | Controllers and providers | Use when |
|---|---|---|
| `"job"` *(default)* | a fresh child injector per job, destroyed when the job finishes | the default; tenant or request state must not leak between jobs |
| `"worker"` | one instance per queue worker, built on the first job, destroyed on `stop()` | expensive per-worker clients reused across jobs |
| `"singleton"` | one instance for the process | stateless or explicitly shared services |

For `scope: "job"` the job tokens are also published on the child injector, so a provider can read
them with property injection:

```ts
@Injectable()
export class PayloadReader {
  @Inject(JOB_DATA) payload: SendEmail;
  @Inject(JOB_ID) id: string;
  @Inject(JOB_ATTEMPT) attempt: number;
}
```

Use property injection for these string tokens. A `worker` or `singleton` instance outlives one job
and is built without job values; take job values on handler parameters instead.

## Producer

`QueueProducer` is published on the shared injector by `pipeBullMQ`, so any module can inject it.

```ts
await queue.add("emails", "send-email", {to: "a@example.com"}, {attempts: 3});
await queue.addBulk("emails", [
  {name: "send-email", data: {to: "a@example.com"}},
  {name: "audit", data: {orderId: 1}, opts: {delay: 5000}}
]);
const job = await queue.getJob("emails", id);
const counts = await queue.counts("emails");
```

| Method | Behaviour |
|---|---|
| `add(queue, name, data?, options?)` | add one job; returns `{id, queue, name}`; `data` defaults to `{}` |
| `addBulk(queue, jobs)` | add several; uses the transport's `addBulk` when present, otherwise one `add` per entry |
| `getJob(queue, id)` | a snapshot (`state`, `attemptsMade`, `progress`, `returnvalue`, `failedReason`) or `undefined` |
| `counts(queue)` | counts per job state |
| `attach(transport, defaults?)` / `detach()` | called by the pipe; using the producer before `pipeBullMQ` throws a non-retryable `BullMQError` |

Options merge as `{...defaultJobOptions, ...perJobOptions}`.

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

The context carries `path` (`/queue`), `queue`, `jobName`, `jobId`, `attempt` and `data`. `next()`
returns the handler's value, so an interceptor may wrap or replace it. Application interceptors from
`pipeBullMQ({interceptors})` run before the controller's own. A throw refuses the job; use
`BullMQError(message, false)` when another attempt cannot help.

## Errors and retries

`new BullMQError(message, retryable = true)` marks a failure. `retryable: false` stops the retry loop
and fails the job on the current attempt; the real transport maps it to BullMQ's `UnrecoverableError`.
An error whose `name` is `"UnrecoverableError"` is treated the same way.

`@OnJobError()` observes a job that permanently failed — the last allowed attempt failed, or an
unrecoverable error was thrown. It runs once, not on intermediate retries, with `@JobFailure()` and the
other job parameters still available. A throw from the hook is logged and swallowed.

## Telemetry

When a telemetry provider is published under the `TELEMETRY` token, each job produces a
`bullmq.process <queue>` span (kind `internal`) with `messaging.system: "bullmq"`,
`messaging.destination.name`, `bullmq.job.name`, `bullmq.job.id`, `bullmq.attempt` and
`typeix.bullmq.controller`. The span wraps the interceptor chain and the handler; a thrown error is
recorded and rethrown unchanged, and the span always ends. No provider means no spans.

## Next

- [Quick start](quick-start.md)
- [Controllers and handlers](controllers.md)
- [Configuration](configuration.md)
- [Operations](operations.md) — health, shutdown, retries and testing
