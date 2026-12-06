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

The current release hardens the HTTP layer of
[`@typeix/resty-security`](packages/resty-security.md):

* **CORS** — an origin policy and the matching `OPTIONS` preflight rule, registered on the router
* **CSRF** — a double-submit token plus `Origin`/`Referer` verification
* **Cookies** — `parseCookies` and `serializeCookie`, with no dependency added
* **Security headers** — a configurable set with `Vary` handling
* `@typeix/resty-stomp` controllers accept `socketOptions`, and
  `@typeix/metadata` no longer records `undefined` metadata entries

Both are documented — [CORS and CSRF](documentation/security/cors-and-csrf.md) walks through the options and the
client-side token flow.

## Shipped in the 9.x line

* [`@typeix/resty`](packages/resty.md) — async bootstrap, request scoped controllers and interceptors, HTTP, HTTPS and
  HTTP/2
* [`@typeix/resty-graphql`](packages/resty-graphql.md) — code-first schema, query depth and field limits, error
  masking
* [`@typeix/resty-swagger`](packages/resty-swagger.md) — OpenAPI 3.1 document and docs UI generated from the live
  routes, including multiple API versions
* [`@typeix/resty-security`](packages/resty-security.md) — identity and access rules, password login, tokens and a
  dependency-free JWT verifier, plus CORS, CSRF, cookies and security headers
* [`@typeix/resty-ws`](packages/resty-ws.md) — websocket controllers
* [`@typeix/resty-stomp`](documentation/websockets/stomp.md) — STOMP 1.2 transport, in process or relayed to a broker
* [`@typeix/resty-socket-io`](packages/resty-socket-io.md) — Socket.IO controllers and middleware
* [`@typeix/resty-aws-lambda`](packages/resty/aws-lambda-integration.md) — AWS Lambda adapter
* [`@typeix/cli`](packages/cli.md) and [`@typeix/schematics`](packages/schematics.md) — project scaffolding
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
