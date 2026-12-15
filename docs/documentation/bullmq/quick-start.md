---
template: main.html
title: BullMQ quick start
description: >-
  A BullMQ controller, a producer and the pipe call with @typeix/resty-bullmq: one decorator each,
  runs against Redis or the in-memory transport in tests.
---
# BullMQ quick start

A BullMQ application needs no HTTP server. `pipeBullMQ(Application)` builds the module graph, starts
one worker per queue and returns a handle for shutdown and health.

## Requirements

- Node.js `^26.0.0`
- `@typeix/resty` `^10.0.0`
- Redis for a real queue; the in-memory transport for tests

## Install

```bash
npm i @typeix/resty-bullmq ioredis
```

`bullmq` comes as a dependency; `ioredis` is an optional peer. Install it only when BullMQ connects
with connection options or a URL, or pass an already built Redis client as `connection`.

## The controller

```ts
import {BullMQController, Job, JobAttempt, JobData, JobId} from "@typeix/resty-bullmq";

export interface SendEmail {
  to: string;
  subject: string;
}

@BullMQController({queue: "emails"})
export class EmailsController {
  constructor(private readonly mailer: MailerService) {}

  @Job("send-email")
  async send(
    @JobData() payload: SendEmail,
    @JobId() id: string,
    @JobAttempt() attempt: number
  ): Promise<void> {
    await this.mailer.send(payload.to, payload.subject, {idempotencyKey: id, attempt});
  }
}
```

A `@BullMQController` listed in `@RootModule({controllers})` is discovered from module metadata. Each
`@Job(name)` handles jobs with that name; `@Job("*")` is the catch-all for the queue.

## The application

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

process.on("SIGTERM", async () => {
  await queue.stop();
  process.exit(0);
});
```

`@BullMQConfiguration` is optional; `pipeBullMQ(Application, {connection: ...})` works too and wins per
key. `pipeBullMQ` returns a `BullMQHandle`: `start()`, `stop()`, `health()`, `workers` and `producer`.

## Enqueue a job

`QueueProducer` is published on the shared injector, so any provider in any module injects it:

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

## Try it without Redis

```ts
import {MemoryQueueTransport, pipeBullMQ} from "@typeix/resty-bullmq";

const transport = new MemoryQueueTransport();
const queue = await pipeBullMQ(Application, {transport, autoStart: false});
const {id} = await queue.producer.add("emails", "send-email", {to: "a@example.com", subject: "Hi"});
await queue.start();
const job = await queue.producer.getJob("emails", id);
expect(job?.state).toBe("completed");
await queue.stop();
```

`MemoryQueueTransport` implements the same seam in-process, including states, `attempts`,
concurrency, `jobId` deduplication, `BullMQError` with `retryable: false`, progress, job logs and a
delayed retry backoff. Jobs do not survive the process.

## Next

- [Usage](usage.md) — the model, handlers, scopes, producer and interceptors
- [Controllers](controllers.md) — options, parameters and job tokens
- [Configuration](configuration.md) — every option and validation
- [Operations](operations.md) — shutdown, health, retries and testing
