---
template: main.html
title: BullMQ controllers and handlers
description: >-
  @BullMQController options, @Job handlers, the catch-all, job parameters, injector tokens and the
  job, worker and singleton scopes of @typeix/resty-bullmq.
---
# BullMQ controllers and handlers

A controller is declared by `@BullMQController(options)` and listed in
`@RootModule({controllers})`. `pipeBullMQ` discovers it from module metadata, validates every
controller and starts one worker per queue.

## Controller options

```ts
@BullMQController({queue: "reports", concurrency: 2, scope: "worker"})
export class ReportsController {}
```

| Option | Type | Default | Meaning |
|---|---|---|---|
| `queue` | `string` | **required** | the queue to consume |
| `providers` | `Array<IProvider \| Function>` | `[]` | providers built in the controller's child injector |
| `interceptors` | `Array<BullMQInterceptor>` | `[]` | applied to every job of this controller |
| `scope` | `"job" \| "worker" \| "singleton"` | `"job"` | instance lifetime, see below |
| `concurrency` | `number` | config `concurrency`, then `1` | worker concurrency for the queue |

An empty `queue`, an unknown `scope` or a non-positive `concurrency` throws at class definition.

## Handlers and job names

```ts
@BullMQController({queue: "emails"})
export class EmailsController {
  @Job("send-email")
  async send(@JobData() payload: SendEmail): Promise<void> {
    // ...
  }

  @Job("*")
  async fallback(@JobName() name: string): Promise<void> {
    // ...
  }

  @OnJobError()
  async failed(@JobFailure() error: Error, @JobData() payload: SendEmail): Promise<void> {
    // ...
  }
}
```

`@Job(name)` requires a non-empty name. `@Job("*")` is the catch-all for a queue: it receives names
that have no exact handler on the same queue. A controller may declare at most one handler per name
and one catch-all.

Validation runs before any worker starts and names the offending controller and queue:

- a controller with no `@Job` handler,
- a job name claimed by two controllers on one queue,
- two controllers on one queue declaring different `concurrency`,
- a second catch-all on one queue.

An exact handler wins over a catch-all even when they live on different controllers.

## Parameters

| Parameter | Injects |
|---|---|
| `@JobData()` | the job payload |
| `@JobName()` | the job name |
| `@JobId()` | the job id |
| `@JobQueue()` | the queue name |
| `@JobAttempt()` | the current attempt, starting at 1 |
| `@JobTimestamp()` | the creation timestamp, epoch milliseconds |
| `@JobContext()` | `BullMQJobContext`: `id`, `name`, `queue`, `attempt`, `attempts`, `timestamp`, `data`, `opts`, `updateProgress()`, `log()` |
| `@JobFailure()` | the error on an `@OnJobError()` hook |

```ts
@Job("send-email")
async send(
  @JobData() payload: SendEmail,
  @JobContext() context: BullMQJobContext
): Promise<{sent: string}> {
  await context.updateProgress({percent: 25});
  await context.log(`sending to ${payload.to}`);
  return {sent: payload.to};
}
```

## Job tokens in providers

For a `scope: "job"` controller the same values are published on the child injector as tokens, so a
provider built for the job can inject them with property injection:

```ts
import {Inject, Injectable} from "@typeix/resty";
import {JOB_ATTEMPT, JOB_DATA, JOB_ID} from "@typeix/resty-bullmq";

@Injectable()
export class PayloadReader {
  @Inject(JOB_DATA) payload: SendEmail;
  @Inject(JOB_ID) id: string;
  @Inject(JOB_ATTEMPT) attempt: number;
}
```

| Token | Value |
|---|---|
| `JOB_DATA` | the job payload |
| `JOB_NAME` | the job name |
| `JOB_ID` | the job id |
| `JOB_QUEUE` | the queue name |
| `JOB_ATTEMPT` | the current attempt |
| `JOB_TIMESTAMP` | the creation timestamp |
| `JOB_CONTEXT` | the `BullMQJobContext` |
| `JOB_FAILURE` | the failure on `@OnJobError()` |

Use property injection for these string tokens. A `worker` or `singleton` scoped instance outlives a
single job and is built without job values; inject them into a `scope: "job"` provider or take them on
the handler parameters.

## Scopes

| Scope | Controller and providers | Destroyed |
|---|---|---|
| `"job"` *(default)* | a fresh child injector per job | when the job finishes |
| `"worker"` | one instance per queue worker | on `stop()` |
| `"singleton"` | one instance for the process | with the graph |

`scope: "job"` gives a job the same isolation an HTTP request has. Two jobs on the same queue never
share a controller instance or a provider built for that controller, so a tenant stored on a
job-scoped service cannot leak into the next job.

`scope: "worker"` builds the controller lazily on the first job of the queue and reuses it for every
job of that worker, which suits an expensive client that is safe to share. `scope: "singleton"` holds
one instance for the process.

## Providers

`providers` are resolved in the controller's child injector next to the controller, so a
`scope: "job"` provider sees the job tokens. A service in `shared_providers` is resolved from the
shared injector as usual and is not rebuilt per job.

```ts
@BullMQController({
  queue: "emails",
  providers: [PayloadReader],
  scope: "job"
})
export class EmailsController {
  constructor(private readonly reader: PayloadReader) {}
}
```

## Next

- [Usage](usage.md)
- [Configuration](configuration.md)
- [Operations](operations.md)
