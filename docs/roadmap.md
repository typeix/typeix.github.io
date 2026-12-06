---
template: main.html
title: Typeix Roadmap
hide:
  - navigation
  - toc
description: >-
  What shipped in @typeix 9 and what is planned next: GraphQL subscriptions, interfaces and unions, custom scalars, STOMP and more Lambda adapters.
---
# Roadmap
In 2016 the first Typeix version was born. I never created proper documentation or advertised the framework, so I'm
currently working in my spare time to deliver new features, proper documentation and free video courses.

## Current release

* `@typeix/resty` 9 with async bootstrap, request scoped controllers and interceptors
* [`@typeix/resty-graphql`](packages/resty-graphql.md) — code-first schema, query limits, error masking
* [`@typeix/resty-swagger`](packages/resty-swagger.md) — OpenAPI 3.1 document and docs UI, including multiple API versions
* [`@typeix/resty-security`](packages/resty-security.md) — identity and access rules, password login, tokens and a dependency-free JWT verifier, plus CORS, CSRF, cookies and security headers
* [`@typeix/resty-stomp`](documentation/websockets/stomp.md) — STOMP 1.2 transport, in process or relayed to a broker
* [`@typeix/resty-ws`](packages/resty-ws.md) — websocket controllers
* [`@typeix/resty-socket-io`](packages/resty-socket-io.md) — Socket.IO controllers and middleware
* [`@typeix/resty-aws-lambda`](packages/resty/aws-lambda-integration.md) — Lambda adapter
* [`@typeix/cli`](packages/cli.md) and [`@typeix/schematics`](packages/schematics.md) — project scaffolding
* Documentation for the core packages: DI, metadata, modules, router, logger, utils

## Documentation only

These integrations are not Typeix packages; they work with the framework as-is:

* [TypeORM](documentation/typeorm/rdbms.md) — relational database
* [MongoDB / Mongoose](documentation/typeorm/mongodb.md)
* Redis, Kafka and Keycloak/JWT — use the corresponding TypeScript client with the module injector

## Planned

* GraphQL subscriptions over `graphql-ws`
* GraphQL interfaces and unions
* Custom GraphQL scalars as field types
* STOMP adapter
* Azure and GCP Lambda adapters

You can request a feature via Twitter or GitHub; features that gather enough interest are added as separate packages.
