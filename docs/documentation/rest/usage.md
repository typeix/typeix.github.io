---
template: main.html
title: Resty usage
description: >-
  Using @typeix/resty: what pipeServer does at boot, the lifecycle of a request through the router,
  the injector and the handler, and where an extension package plugs in.
---
# Resty usage

A resty application is a graph of **modules**. Each module declares the **controllers** that answer
requests and the **providers** they depend on. Decorators attach that metadata, the injector builds the
graph at boot, and `pipeServer` exposes it over HTTP.

Everything else in the framework — GraphQL, OpenAPI, security, gRPC, Kafka, AI — hangs off that one
boot, which is why the lifecycle below is worth learning once.

## Wiring

```ts
import {createServer} from "http";
import {Controller, GET, Inject, Injectable, Module, Post, RootModule, pipeServer} from "@typeix/resty";

@Injectable()
export class Articles {
  async list(): Promise<Array<object>> {
    return [{id: 1, title: "hello"}];
  }
}

@Controller({path: "/articles"})
export class ArticlesController {
  @Inject() private readonly articles: Articles;

  @GET()
  async list(): Promise<object> {
    return {articles: await this.articles.list()};
  }

  @POST()
  async create(): Promise<object> {
    return {created: true};
  }
}

@Module({providers: [Articles], controllers: [ArticlesController]})
export class ArticlesModule {}

@RootModule({shared_providers: [], controllers: [], imports: [ArticlesModule]})
export class Application {}

async function bootstrap() {
  const server = createServer();
  await pipeServer(server, Application);
  server.listen(3000);
}

bootstrap();
```

`pipeServer` is asynchronous and **stores the module injector on the root module class**, which is the
one piece of state every extension package reads. That is why the order is mandatory: `pipeGraphQL`,
`pipeSwagger`, `pipeStomp` and `pipeAI` all run after it and all fail with a clear message when it has
not.

| `pipeServer` does | Why it matters |
|---|---|
| builds the module graph | every controller and provider is constructed once, in dependency order |
| reads the decorators off the classes | routes are metadata, not a hand kept list |
| registers each route on the router | one `RouteDefinition` per method, with the module that declares it |
| builds a **fresh injector per request** | a controller instance and its providers are per request |
| stores the injector on the root module | the seam every extension package uses |

Calling `pipeServer` twice on one server does not merge applications; each call pipes its own router and
the one that does not match ends the response with a 404. Keep every module in one graph and use module
`path` for versioning.

## The request lifecycle

```text
  request
    │
    ▼
  Router#parseRequest ── method index, then the path rules
    │                        │ no match ──▶ RouterError 404
    ▼ match
  a fresh request injector, with the request and the response on it
    │
    ▼
  createRouteHandler
    │  1. the controller instance, from the module injector
    │  2. global interceptors   ← ServerConfig.interceptors, the security guard chain
    │  3. controller interceptors
    │  4. method interceptors   ← @Guard() and friends
    │  5. prepare: @Body() parameters resolved here
    │  6. the handler, with its arguments mapped
    ▼
  the return value is serialised, or the handler wrote the response itself
```

Four things about that order are load-bearing:

- **The router matches methods strictly.** An `OPTIONS` against a `GET`-only route finds no rule and
  404s *before any interceptor runs* — which is why a CORS preflight has to be answered inside the
  chain, not after it.
- **`@Body()` is resolved at prepare, not as an interceptor.** `InterceptedRequest.handler` calls the
  *final* handler, so a chain step could be skipped by any interceptor that calls it; prepare cannot.
  The payload is therefore read after every gating interceptor and before the arguments are mapped.
- **The controller is per request.** A singleton provider injected into a controller is still a
  singleton — the injector delegates unresolved tokens to its parent.
- **An interceptor that returns a value ends the chain,** and `undefined` continues it. That is the
  whole gating protocol.

!!! warning "`method.handler()` skips the rest of the chain"

    `InterceptedRequest.handler` is bound to the **final** handler, not to the next step. An interceptor
    that calls it bypasses every interceptor registered after it. That matches "first return wins" and
    is not a bug — but it means a transform that must run cannot be a chain step.

## Where an extension package plugs in

| package | seam it uses |
|---|---|
| [`@typeix/resty-graphql`](../graphql/usage.md) | the module injector, after `pipeServer` |
| [`@typeix/resty-swagger`](../../packages/resty-swagger.md) | the route definitions, and its own `/docs` routes through the pipeline |
| [`@typeix/resty-security`](../security/usage.md) | `ServerConfig.interceptors`, so the chain covers every route |
| [`@typeix/resty-ai`](../ai/usage.md) | `createRouteDefinition` + `createRouteHandler`, so the chain covers it |
| [`@typeix/resty-ws`](../../packages/resty-ws.md), [`resty-stomp`](../stomp/usage.md), [`resty-socket-io`](../../packages/resty-socket-io.md) | the same `http.Server`, taking the `upgrade` event |
| [`@typeix/resty-grpc`](../grpc/usage.md) | its own port, off the same module injector |

The pattern is always the same: read the injector `pipeServer` left behind, and register through the
router rather than beside it.

## What it decides for you

| decision | default | change it with |
|---|---|---|
| a controller's lifetime | per request | a provider's scope, see [Providers](providers.md) |
| a returned value | serialised as JSON | write `response` yourself and return `undefined` |
| a thrown error | the error route; without one the original error status (`RouterError` code or 500) | `@OnError()`, or an interceptor |
| an unmatched route | 404 | `@RootModule({path})` for a prefix, or an `@OPTIONS` catch-all |
| the interceptor chain | empty | `ServerConfig.interceptors` |

## Guides

- [Quick Start](quick-start.md) — scaffold a project and boot it
- [Controllers](controllers.md) — routing, the request object, path params, status codes
- [Modules](modules.md) — feature modules, sharing providers, dynamic modules
- [Providers](providers.md) — scopes, injection points, `createProvider`
- [Interceptors](interceptors.md) — request and method interceptors
- [Request body](request-body.md) — `@Body()`, its options and its status codes
- [Testing](testing/index.md) — unit and integration
- [Fundamentals](../fundamentals/modules-and-dependency-graph.md) — how the layers fit
- [`@typeix/resty`](../../packages/resty.md) — the API reference