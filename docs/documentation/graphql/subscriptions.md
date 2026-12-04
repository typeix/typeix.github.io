---
template: main.html
title: GraphQL - Subscriptions
description: >-
  GraphQL subscriptions are not implemented in @typeix/resty-graphql yet: what the endpoint does and what to use instead.
---
# Subscriptions

Subscriptions are **not implemented** in `@typeix/resty-graphql` yet.

They require the `graphql-ws` protocol on top of `@typeix/resty-ws`, which has a different lifecycle than an HTTP
request: a long-lived connection, an operation id per subscription, and server-side cleanup on disconnect. The current
adapter mounts HTTP handlers only.

The endpoint answers `405` when a subscription operation is sent over `GET`, and `POST` returns a validation error
because the schema has no `Subscription` root type.

## Alternatives

- Poll a query on an interval from the client.
- Use [`@typeix/resty-ws`](../../packages/resty-ws.md) or [`@typeix/resty-socket-io`](../../packages/resty-socket-io.md)
  for push events, and fetch the current state with a normal GraphQL query after each event.
- Keep subscriptions in a separate service until the adapter supports `graphql-ws`.

Track the feature in the [roadmap](../../roadmap.md).
