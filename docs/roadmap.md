---
template: main.html
title: Typeix Roadmap
hide:
  - navigation
  - toc
description: >-
  What has shipped in @typeix 9 — resty, GraphQL, OpenAPI, security, WebSockets, STOMP, AI and Lambda — and what is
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

**10.2.0** is the current release and keeps the 10.x line on performance and hardening. The 10.1.0 and
10.2.0 changes are additive and require no application changes:

- **Route matching index (10.2.0).** The router groups rules by method and builds a segment-prefix trie
  from each plain `RouteRule`'s literal-safe leading path segments, merges candidates back in registration
  order, checks the HTTP method before running a pattern and uses one `RouteParser#match()` regex run per
  candidate. First-match-wins, inline regex templates, catch-alls, custom async `IRoute` and the full-scan
  fallback for methodless rules are unchanged. Measured on Node 26 with the target route registered last:
  51 routes 3.37 µs → 0.61 µs, 201 routes 14.28 µs → 0.60 µs, 401 routes 29.92 µs → 0.70 µs; a 404 over
  401 routes 33.73 µs → 1.21 µs. See [Router matching](packages/router.md#route-index) and
  `npm run bench:routing --workspace @typeix/router`.
- **Guard rule cache (10.1.0).** `IResolvedRoute` exposes the matched `rule` and `template`, and the
  security guard chain caches the selected guard rule per route rule, method and pathname
  (`GuardBuilder#allowsForRoute`), so warm requests evaluate only the winning rule instead of scanning the
  rule list. Measured with 50 rules: guard lookup 6.51 µs → 0.064 µs (~100x). `GuardBuilder#allows()` keeps
  the linear first-match walk.

**10.0.0** focused on runtime verification and hardening. The monorepo now
ships a private, unpublished verification suite in `packages/testing`: **23 suites and 134 specs**
covering every `resty-*` package plus DI, modules, metadata, router, utils and logger. Every runtime
test boots a real server or listener and drives it with real clients, every concurrency scenario
uses at least 20 concurrent users/requests/connections, and stress, memory and benchmark scripts are
reproducible from the repository root.

The verification work pinned and fixed nine framework defects: module provider/import ordering
(`M-1`), provider unbinding after a failed `AfterConstruct` (`L-1`), recursive `Injector.destroy()`
(`L-2`), handler error status when no `@OnError` route matches (`R-1`), expired identity enforcement
(`S-1`), throwing credential checker handling (`S-2`), GraphQL resolver `@Guard` request bindings
(`S-3`), `@CurrentIdentity()` on GraphQL resolver parameters (`S-4`), and Lambda decorator exports
(`A-1`). See [Testing](documentation/testing/index.md) and
[Verification Findings](documentation/testing/findings.md).

The release also builds with TypeScript 6 strict settings and `isolatedModules` on Node 26, with
type-only exports and imports split accordingly across the monorepo. See
[Upgrading to Typeix 10](documentation/upgrading-to-10.md) for the full behaviour-change list and checklist.

**9.8.0** added two packages, a telemetry system and several framework increments.

[`@typeix/resty-bullmq`](packages/resty-bullmq.md) brings BullMQ to resty: `@BullMQController` and
`@Job` declare queue workers from module metadata, a child injector is created **per job** by default,
`QueueProducer` is published on the shared injector, and a transport seam keeps the in-memory test
double separate from `bullmq` itself.

[`@typeix/resty-observe`](packages/resty-observe.md) adds OpenTelemetry and two span decorators:
`@TracedRequest` for a route handler and `@TracedMethod` for any injector-built method. A
dependency-free `TELEMETRY` contract in `@typeix/resty` carries the spans, and every transport —
HTTP, AI, GraphQL, gRPC, Kafka, BullMQ, STOMP, Socket.IO, WebSocket and caching — wraps its own
dispatch in `runInTelemetrySpan`, so spans nest under one trace without requiring
`NodeTracerProvider.register()`.

The release also adds Standard Schema validation (`@BodySchema`, `@Query`, `@QuerySchema`,
`@ResponseSchema`), native web `Response` and `ReadableStream` returns on resty routes, a protocol
route registry so `resty-ai` and `resty-graphql` routes can appear in `resty-swagger`, a reusable
`runInScope` runner for background work in `@typeix/modules`, and an internal global telemetry
middleware that covers unmatched routes and preflights.

**9.7.0** added [`@typeix/resty-caching`](packages/resty-caching.md): declarative caching as
dependency injection **method interceptors**, backed by Redis or an in-process store, and shipping no
Redis client of its own.

```ts
@Cached("user", {key: ([id]) => id, tags: ([id]) => [`user:${id}`]})
@GET("/users/<id>")
async find(@PathParam("id") id: string): Promise<User> {
  return this.users.find(id);
}
```

The decorators are method interceptors rather than request interceptors, so the same three lines cache
a service, a repository, a controller method, a gRPC handler or a Kafka handler: a method interceptor
sees the arguments and the result of a method, never a request.

**9.6.3** was a maintenance release — **9.6.2 was skipped**. Nothing was removed
and an application written against 9.6.0 or 9.6.1 needs no source change. The last functional change
before 9.7.0 is **9.6.1**, which moved three internals:

- `@typeix/resty-security` installs its guard chain through `@typeix/modules` **bootstrap contributors**
  rather than an `APPLICATION_INTERCEPTOR_FACTORIES` metadata key. `createModuleInjector` folds those
  contributions into `ServerConfig.interceptors`, ahead of the decorator-declared ones.
- `@typeix/resty-ai` publishes `AiModelRegistry`, `AiUsageTracker`, `AI_TOOLS` and `AiEngine` on the
  **shared** injector while the graph is built, so a controller in any module — not only the root — can
  inject them. `pipeAI` reads what was published and rebuilds only when the explicit argument makes the
  published registry wrong.
- `shared_providers` is declared by `@typeix/modules` since 9.6.1, so **any** module in the import graph
  may declare them, not only the root. The `@RootModule` declaration is kept so existing code
  type-checks unchanged.

**9.6.0** added [`@typeix/resty-ai`](packages/resty-ai.md): AI endpoints on the
[Vercel AI SDK](https://ai-sdk.dev), wired into the module graph rather than bolted onto it.

### `@typeix/resty-ai`

An AI endpoint is a controller method. Models are dependency injected providers built **once, at
boot**, tools are dependency injected services built **per request** from a child injector, and the
response is written as a stream by the package instead of serialised by the router:

```ts
@AIController({path: "/agent"})
class AgentController {
  @Chat({model: "cloud>gpt-5", tools: ["order.find"]})
  async support(@Messages() messages: Array<any>): Promise<void> {
  }
}
```

Routes go through `createRouteDefinition`, the same path an application controller takes, so the
interceptor chain — and with it `@typeix/resty-security`'s guard chain — covers an AI endpoint like
any other route instead of leaving one unauthenticated hole. Six provider families (`openai`,
`anthropic`, `google`, `openai-compatible`, `ollama`, `vllm`) plus a `factory` escape hatch,
`@AiToolset` and `@AiTool` with zod input schemas, per-route tool allowlists and approval, `ui` and
`text` wire formats, a middleware chain that wraps every model of every provider, and boot
diagnostics that turn an unknown model into an error. [AI usage](documentation/ai/usage.md).

## Shipped in the 9.x and 10.x lines

* [`@typeix/testing`](documentation/testing/index.md) — private, unpublished verification package: 23 suites, 134 specs,
  stress, memory and benchmark scripts (10.0.0)
* [`@typeix/router`](packages/router.md) — http/https/http2 routing, per-method segment-prefix route index and
  single-regex candidate matching (10.2.0), `IResolvedRoute.rule` / `template` (10.1.0)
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
* [`@typeix/resty-bullmq`](packages/resty-bullmq.md) — BullMQ queue workers, a producer and a per-job injector scope
* [`@typeix/resty-caching`](packages/resty-caching.md) — declarative caching as method interceptors, Redis or in-process
* [`@typeix/resty-ai`](packages/resty-ai.md) — AI endpoints on the Vercel AI SDK, models as providers and tools as services
* [`@typeix/resty-observe`](packages/resty-observe.md) — OpenTelemetry adapter and `@TracedRequest` / `@TracedMethod` spans
* [`@typeix/resty-ws`](packages/resty-ws.md) — websocket controllers
* [`@typeix/resty-stomp`](documentation/stomp/usage.md) — STOMP 1.2 transport, in process or relayed to a broker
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
