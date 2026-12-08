---
template: main.html
title: Kafka security
description: >-
  Topic rules for @typeix/resty-kafka: guard from @typeix/resty-security, what a rule sees on a record,
  and how a denial reaches the dead-letter topic.
---
# Kafka security

A record carries its own credential, in a header, and the rule decides whether this consumer may handle
it. The rules come from [`@typeix/resty-security`](../security/quick-start.md), so one rule list can
cover routes and topics.

## The rule

```ts
import {guard} from "@typeix/resty-kafka";

@KafkaController({
  groupId: "orders-worker",
  interceptors: [guard("may('orders:read')")]
})
export class OrdersController {
  @Topic("orders.created")
  async created(@KafkaBody() order: OrderCreated): Promise<void> {
    await this.orders.handle(order);
  }
}
```

The expression is parsed **once**, when the module loads, so a typo fails at boot instead of on the
first record.

## What a rule sees

| Field | Value |
|---|---|
| `path` | `/<topic>`, so `.match(["/orders.*"], …)` works as it does for a route |
| `method` | `"CONSUME"` — a consumer does not make a request |
| `headers` | the record headers |
| `identity` | resolved from the credential header |

Because `path` is built from the topic, the `match` patterns of a guard builder apply unchanged:

```ts
import {buildGuards} from "@typeix/resty-security";
import {guardsFrom} from "@typeix/resty-kafka";

const builder = buildGuards(guards => {
  guards.match(["/orders.*"], "may('orders:read')");
  guards.anyRequest("identified()");
});

@KafkaController({groupId: "orders-worker", interceptors: [guardsFrom(builder)]})
export class OrdersController {}
```

## The credential

The record header `authorization: Bearer <token>` by default, following the HTTP convention, because
that is what an upstream service already sends when it publishes on behalf of a caller.

```ts
guard("may('orders:read')", {
  tokenHeader: "x-service-token",
  tokenPrefix: "Token ",
  authenticator: () => container.get(DefaultAuthenticator)
})
```

| Option | Default | Meaning |
|---|---|---|
| `tokenHeader` | `authorization` | where the credential is read |
| `tokenPrefix` | `Bearer ` | what is stripped |
| `authenticator` | – | who resolves it; without one the caller is a guest |

Without an authenticator every record is a guest. A rule that only needs `allow()` or `open()` keeps
working; `identified()` answers false.

## A denial

A denial is a `KafkaError` with `retryable: false`:

- it is **not** retried, because the same record with the same headers gets the same answer
- it goes **straight** to the dead-letter topic, with `kafka-dlt-error` naming the rule
- the offset is committed, so the partition moves on

That is the topic equivalent of a 403, and the dead letter is the audit trail.

A record that cannot be identified at all is rejected the same way when the rule needs an identity; an
anonymous caller is not an error, it is an identity that holds no grants.

## Application-wide rules

An interceptor on the controller protects that controller. To protect everything, pass the same guard
to the pipe — application-wide interceptors run first:

```ts
const kafka = await pipeKafka(Application, {
  interceptors: [guard("identified()")]
});
```

Then a controller that needs more adds its own:

```ts
@KafkaController({groupId: "orders-worker", interceptors: [guard("may('orders:read')")]})
```

## What a rule cannot do

| Not possible | Why |
|---|---|
| see the decoded body | a veto that depends on the payload is the handler's decision |
| stop a partition for one caller | a partition is consumed by the group, not by a caller |
| per-record quotas | that is a rate limiter, not a guard |

Filter by payload inside the handler, and let a thrown `KafkaError` with `retryable: false` route the
record to the dead-letter topic when the body is unacceptable.

## Next

- [Delivery](delivery.md) — where a denial ends up, and what triage can read from it
- [`@typeix/resty-security` rules](../security/rules.md)
