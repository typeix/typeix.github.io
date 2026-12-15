---
template: main.html
title: Packages
description: >-
  @typeix is 22 TypeScript packages on one dependency graph: DI, modules, router, logger, resty, GraphQL, OpenAPI, security, gRPC, Kafka, BullMQ, caching, AI, observe, WebSockets, STOMP and Lambda.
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
| [`@typeix/resty-stomp`](packages/resty-stomp.md) | STOMP 1.2 over WebSockets, in process or relayed to a broker. |
| [`@typeix/resty-swagger`](packages/resty-swagger.md) | OpenAPI 3.1 document generation and a docs UI, generated from the live routes. |
| [`@typeix/resty-graphql`](packages/resty-graphql.md) | Code-first GraphQL schema, `pipeGraphQL`, resolver scoping, query limits. |
| [`@typeix/resty-security`](packages/resty-security.md) | Identity and access rules: one guard chain over every route, login, tokens and JWT. |
| [`@typeix/resty-grpc`](packages/resty-grpc.md) | gRPC services from a `.proto`, with DI, decorators and per-call injectors. |
| [`@typeix/resty-kafka`](packages/resty-kafka.md) | Kafka consumers and a producer, with one worker per partition assignment and a dead-letter topic. |
| [`@typeix/resty-bullmq`](packages/resty-bullmq.md) | BullMQ queue controllers, a producer and a per-job child injector. |
| [`@typeix/resty-caching`](packages/resty-caching.md) | Declarative caching as method interceptors, keyed for Redis Cluster or held in process. Ships no Redis client. |
| [`@typeix/resty-ai`](packages/resty-ai.md) | AI endpoints on the Vercel AI SDK: models as providers, tools as request scoped services, streamed routes. |
| [`@typeix/resty-observe`](packages/resty-observe.md) | OpenTelemetry adapter and `@TracedRequest` / `@TracedMethod` spans over the typed telemetry contract. |
| [`@typeix/resty-aws-lambda`](packages/resty/aws-lambda-integration.md) | Runs a resty application as a Lambda handler. |
| [`@typeix/cli`](packages/cli.md) | Scaffolding and project maintenance. |
| [`@typeix/schematics`](packages/schematics.md) | Angular-style generators used by the CLI. |

That is twenty-two packages: twenty runtime libraries and two tooling packages. Six of them — `utils`, `metadata`,
`di`, `modules`, `router`, `logger` — have no dependency on the web framework and are useful in any TypeScript
project; `resty` is the framework, and the remaining thirteen extend it with another transport or another concern.

The monorepo also contains `@typeix/testing` (`packages/testing`), a **private, unpublished** workspace package
holding the cross-package verification suite — 23 suites and 134 specs plus stress, memory and benchmark scripts.
It is not an installable package and contributes no coverage output; see [Testing](documentation/testing/index.md).

`resty-caching` is the one addon that does **not** depend on `resty`. Its decorators are dependency injection
method interceptors, which see the arguments and the result of a method rather than a request, so it sits beside
`di` and `modules` in the graph below and works the same on a service, a controller, a gRPC handler or a Kafka
handler.

## How the packages fit together

```text
                          resty
        ┌───────────┬───────┼────────┬──────────┬───────────┐
     resty-ws   resty-stomp  │   resty-swagger  │      cli
   resty-socket-io            │   resty-graphql  │   schematics
                              │   resty-security │
                              │   resty-grpc     │
                              │   resty-kafka    │
                              │   resty-bullmq   │
                              │   resty-ai       │
                              │   resty-observe  │
                         resty-aws-lambda        │
                                                 │
                    router        modules      logger
                       │             │            │
                       └────────── di┘            │
                              │       │           │
                          metadata  caching       │
                              │       │           │
                            utils ────┴───────────┘
```

The bottom three layers are independent of HTTP: `utils` has no dependencies at all, `metadata` builds on it, and
`di` builds on `metadata`. `router` and `modules` each build on `di`, and `logger` is a leaf that every package above
may use. Everything from `resty` upwards needs the web framework.

`resty-caching` is the exception among the addons: it builds on `di`, `metadata`, `modules` and `utils` but **not** on
`resty`, which is why it hangs off `di` rather than off the framework row. Its decorators are method interceptors, so
they never see a request.
