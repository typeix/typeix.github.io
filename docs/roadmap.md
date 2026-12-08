---
template: main.html
title: Typeix Roadmap
hide:
  - navigation
  - toc
description: >-
  What has shipped in @typeix 9 — resty, GraphQL, OpenAPI, security, WebSockets, STOMP and Lambda — and what is
  planned next: GraphQL subscriptions, interfaces and unions, custom scalars, and more Lambda adapters.
---
# Roadmap

In 2016 the first Typeix version was born. For a long time the framework had no proper documentation and no
advertising, so most of the work went into the packages themselves. That has changed: the core packages now have an
API reference each, the starters have walkthroughs, and this site is generated from the same repository that ships
the releases.

This page is the honest state of the project — what exists today, what is deliberately outside the framework, and
what is not built yet. Everything listed as planned is a real gap, not a teaser; nothing here has a release date.

## Latest release

**9.5.1** adds typed request bodies, a Kafka transport and a working generator set.

### `@Body()` in `@typeix/resty`

The request side of what the framework already did for responses — a handler returns an object and the
router serialises it, so a handler now declares an object and the payload is decoded for it:

```ts
@POST("/orders")
create(@Body() order: OrderDto): Promise<Order> {}
```

`order` is an instance of `OrderDto`, so `instanceof` holds and a class default the payload omitted
survives. Options cover `type`, `transform`, `validate`, `required`, `raw`, `contentType` and `limit`,
and the failures are real statuses — **400** for a malformed payload, **415** for a rejected content
type, never a 404. In `@typeix/resty-swagger` the same declaration documents the request body, so no
`@ApiBody` is needed. [Request body](documentation/rest/request-body.md).

### `@typeix/resty-kafka`

Produce and consume with one worker per **partition assignment** — created on assign, destroyed on
revoke — so a rebalance cannot carry state to a partition the instance no longer owns. Commit
strategies (`after-success`, `batch-end`, `manual`), in-memory retry, a `<topic>.dlt` dead-letter
topic, `@OnKafkaError`, a `guard` bridge to `@typeix/resty-security`, and lag in `health()`.
[`@typeix/resty-kafka`](packages/resty-kafka.md).

### Generators

`typeix generate` works again, and the collection ships eleven generators: `application`, `sub-app`,
`library`, `angular-app`, `module`, `controller`, `service`, `provider`, `interceptor`, `class` and
`decorator`. `sub-app` and `library` register themselves in `typeix-cli.json` under `projects`.
[Schematics](packages/schematics.md).

### Fixes

* Kafka: the consumer now **resolves the fetch cursor**, not only the committed offset. Without it a
  group re-fetched and reprocessed every record while reporting lag `0` and no errors.
* Kafka: `@KafkaBatch()` is importable from the package root; the batch payload type is
  `KafkaBatchPayload`.
* CLI: `typeix generate` no longer fails with `Unknown argument sourceRoot`.
* Interceptors: the generated templates import `Injector`, so a scaffolded interceptor compiles.

## Shipped in the 9.x line

* [`@typeix/resty`](packages/resty.md) — async bootstrap, request scoped controllers and interceptors, HTTP, HTTPS and
  HTTP/2
* [`@typeix/resty-graphql`](packages/resty-graphql.md) — code-first schema, query depth and field limits, error
  masking
* [`@typeix/resty-swagger`](packages/resty-swagger.md) — OpenAPI 3.1 document and docs UI generated from the live
  routes, including multiple API versions
* [`@typeix/resty-security`](packages/resty-security.md) — identity and access rules, password login, tokens and a
  dependency-free JWT verifier, plus CORS, CSRF, cookies and security headers
* [`@typeix/resty-grpc`](packages/resty-grpc.md) — gRPC services from a `.proto`, one injector per call
* [`@typeix/resty-kafka`](packages/resty-kafka.md) — Kafka consumers and a producer, one worker per partition
* [`@typeix/resty-ws`](packages/resty-ws.md) — websocket controllers
* [`@typeix/resty-stomp`](documentation/websockets/stomp.md) — STOMP 1.2 transport, in process or relayed to a broker
* [`@typeix/resty-socket-io`](packages/resty-socket-io.md) — Socket.IO controllers and middleware
* [`@typeix/resty-aws-lambda`](packages/resty/aws-lambda-integration.md) — AWS Lambda adapter
* [`@typeix/cli`](packages/cli.md) and [`@typeix/schematics`](packages/schematics.md) — scaffolding and eleven generators
* The base layers, usable without the web framework:
  [`@typeix/di`](packages/di.md), [`@typeix/metadata`](packages/metadata.md),
  [`@typeix/modules`](packages/modules.md), [`@typeix/router`](packages/router.md),
  [`@typeix/logger`](packages/logger.md), [`@typeix/utils`](packages/utils.md)

## Outside the framework

These are not Typeix packages and are not planned to become any. They work with the framework as-is:

* [TypeORM](documentation/typeorm/rdbms.md) — relational database
* [MongoDB / Mongoose](documentation/typeorm/mongodb.md)
* Redis, Kafka and Keycloak/JWT — use the corresponding TypeScript client with the module injector

The reasoning is deliberate: a framework that owns your database layer has to version it alongside everything else.
Typeix provides the injector, the module graph and the request lifecycle, and leaves libraries to do what they are
good at.

## Planned

* **GraphQL subscriptions** over `graphql-ws`, which needs a long-lived connection rather than the request-based
  pipeline the adapter mounts today
* **GraphQL interfaces and unions**; only object and input types are generated now, so a polymorphic result needs a
  discriminator field
* **Custom GraphQL scalars as field types**; the mapping is driven by the declared type today, so a user-defined
  `GraphQLScalarType` is rejected
* **Azure and GCP Lambda adapters**, alongside the existing AWS one
* **GraphQL query cost analysis** — `maxDepth` and `maxFieldCount` are structural guards, not a real cost model

The current limits are documented rather than hidden, so you can check before you build on them:
[subscriptions](documentation/graphql/subscriptions.md),
[unions and enums](documentation/graphql/unions-and-enums.md),
[scalars](documentation/graphql/scalars.md).

## Getting a feature in

Request features through [GitHub issues](https://github.com/typeix/typeix/issues). Something that turns out to be a
separate concern becomes a separate package — that is how `resty-graphql`, `resty-swagger` and `resty-security` came
about, rather than growing the core.
