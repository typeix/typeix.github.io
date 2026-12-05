---
template: main.html
title: Packages
description: >-
  @typeix is 15 TypeScript packages on one dependency graph: DI, modules, router, logger, resty, GraphQL, OpenAPI, security, WebSockets and Lambda.
---
# Introduction
Typeix is a fast, unopinionated, minimalist framework for building efficient and scalable applications and libraries.

In 2016, inspired by Angular, the first version of Typeix was born, providing an application architecture that allows
effortless creation of highly testable, scalable, loosely coupled and easily maintainable applications.

## Packages

Every package ships its own API reference. The dependency graph is strict — each package only depends on the layer
below it, so every one can be used on its own.

| Package | Adds |
|---|---|
| [`@typeix/utils`](packages/utils.md) | Type predicates, `uuid`, `flatten`, `isEqual`. Zero dependencies. |
| [`@typeix/metadata`](packages/metadata.md) | Decorator plumbing with namespaced keys, plus a cached, revision-validated scan of a class. |
| [`@typeix/di`](packages/di.md) | Dependency injection: `@Injectable`, `@Inject`, injector hierarchy, interceptors. |
| [`@typeix/modules`](packages/modules.md) | `@Module` / imports / exports and the module dependency graph. |
| [`@typeix/router`](packages/router.md) | http / https / http2 routing with `<param>` captures and per-route error handlers. |
| [`@typeix/logger`](packages/logger.md) | Pino wrapper with `debug` / `info` / … methods and `isLevelEnabled`. |
| [`@typeix/resty`](packages/resty.md) | The framework itself: controllers, REST decorators, interceptors, `pipeServer`. |
| [`@typeix/resty-ws`](packages/resty-ws.md) | WebSocket controllers (`@WebSocketController`) on the same injector. |
| [`@typeix/resty-socket-io`](packages/resty-socket-io.md) | Socket.IO adapter for resty. |
| [`@typeix/resty-swagger`](packages/resty-swagger.md) | OpenAPI 3.1 document generation and a docs UI, generated from the live routes. |
| [`@typeix/resty-graphql`](packages/resty-graphql.md) | Code-first GraphQL schema, `pipeGraphQL`, resolver scoping, query limits. |
| [`@typeix/resty-security`](packages/resty-security.md) | Identity and access rules: one guard chain over every route, login, tokens and JWT. |
| [`@typeix/resty-aws-lambda`](packages/resty/aws-lambda-integration.md) | Runs a resty application as a Lambda handler. |
| [`@typeix/cli`](packages/cli.md) | Scaffolding and project maintenance. |
| [`@typeix/schematics`](packages/schematics.md) | Angular-style generators used by the CLI. |

## How the packages fit together

```text
      resty           resty-ws        resty-socket-io
      resty-swagger   resty-graphql   resty-security
      resty-aws-lambda                cli   schematics
           │               │                 │
           └───────────────┴─────────────────┘
                        router   modules   logger
                             │        │
                             └───── di ┘
                                   │
                                metadata
                                   │
                                 utils
```
