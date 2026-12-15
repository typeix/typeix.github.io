---
template: main.html
title: "@typeix/resty-observe"
description: >-
  The @typeix/resty-observe package: tracing decorators and the OpenTelemetry adapter for the
  dependency-free TELEMETRY contract of @typeix/resty.
---
# @typeix/resty-observe

Tracing decorators and the OpenTelemetry adapter for the dependency-free telemetry contract in
[resty](resty.md).

`@typeix/resty` publishes a server span for every HTTP request (`HTTP <method> <path>`) and every
transport package wraps its own dispatch in a nested span. That only happens when a provider is
published under the `TELEMETRY` token on the shared injector; without one the request path is a
no-op. This package turns an OpenTelemetry tracer into that provider and ships two span decorators:
`@TracedRequest(...)` for route handlers and `@TracedMethod(...)` for injector-built methods.

!!! info "Release"

    `@typeix/resty-observe` arrived in **Typeix 9.8.0** and is current at **10.2.0**.

## Requirements

- Node.js `^26.0.0`
- `@typeix/resty` `^10.2.0`
- `@opentelemetry/api` `^1.9.0` — optional, loaded lazily when no tracer or API is passed

## Install

```bash
npm install @typeix/resty-observe
# optional: the OpenTelemetry API, or pass a tracer/tracerProvider explicitly
npm install @opentelemetry/api
```

`@opentelemetry/api` is an optional peer dependency and is required lazily, so an application that
passes its own tracer or tracer provider does not need to install it.

## Quick start

```ts
import {RootModule} from "@typeix/resty";
import {ObserveConfiguration} from "@typeix/resty-observe";
import {NodeTracerProvider} from "@opentelemetry/sdk-trace-node";

const provider = new NodeTracerProvider();
provider.register();

@ObserveConfiguration({serviceName: "orders-api", tracerProvider: provider})
@RootModule({shared_providers: [], controllers: [OrdersController]})
class Application {}
```

Or pass a tracer directly:

```ts
@ObserveConfiguration({tracer})
@RootModule({shared_providers: [], controllers: [OrdersController]})
class Application {}
```

Annotate a route handler and a service method:

```ts
import {Controller, GET, Injectable, PathParam} from "@typeix/resty";
import {TracedMethod, TracedRequest} from "@typeix/resty-observe";

@Injectable()
export class OrdersService {
  @TracedMethod("orders.find", {attributes: method => ({"order.id": method.methodArgs[0]})})
  async find(id: string): Promise<Order> {
    return this.repository.find(id);
  }
}

@Controller({path: "/orders"})
export class OrdersController {
  @GET("/<id>")
  @TracedRequest("orders.get", {
    attributes: request => ({"order.id": request.route.params.id}),
    resultAttributes: () => ({"order.found": true})
  })
  async get(@PathParam("id") id: string): Promise<Order> {
    return this.orders.find(id);
  }
}
```

## How it works

```text
  @ObserveConfiguration({tracerProvider})
          │  after-graph bootstrap contributor
          ▼
   shared injector: TELEMETRY → OpenTelemetryProvider
          │
          ▼
   resty global middleware (internal, before routing)
     runInTelemetrySpan → server span, context in AsyncLocalStorage
          ├─ @TracedRequest   → child span around the route handler
          ├─ @TracedMethod    → child span around a service method
          ├─ resty-ai         → ai.chat / ai.complete + tool spans
          ├─ resty-graphql    → graphql.operation + field spans
          ├─ resty-grpc       → grpc <service>/<method>
          ├─ resty-kafka      → kafka.process <topic>
          ├─ resty-bullmq     → bullmq.process <queue>
          ├─ resty-stomp      → stomp connection / frame spans
          ├─ resty-socket-io  → connection / middleware / event spans
          ├─ resty-ws         → connection / event spans
          └─ resty-caching    → cache.read / write / drop spans
```

The framework owns an `AsyncLocalStorage` for the active span context. `runInTelemetrySpan` starts a
span and makes its context active for the callback; a nested call receives that context as its
parent, and `OpenTelemetryProvider` passes it explicitly to `tracer.startSpan(name, options, parent)`.
Nesting therefore works even when `NodeTracerProvider.register()` was not called and the global
OpenTelemetry context manager is a no-op.

## Configuration

| Option | Meaning |
|---|---|
| `serviceName` | tracer name when `tracerName` is not given |
| `tracerName` | explicit tracer name, defaults to `serviceName` then `"typeix"` |
| `version` | version passed to `getTracer` |
| `tracer` | a pre-built OpenTelemetry tracer; wins over every lookup |
| `tracerProvider` | an object with `getTracer(name, version)` |
| `api` | an OpenTelemetry API object, when not using the lazy `@opentelemetry/api` lookup |

The decorator contributes the provider in the `after-graph` bootstrap phase. When no tracer can be
resolved — no tracer supplied and `@opentelemetry/api` not installed — it publishes nothing and the
application runs with telemetry disabled instead of failing to boot.

## Span decorators

### `@TracedRequest`

A resty **request interceptor** for a route handler. Options: `name`, `kind`, `attributes`,
`resultAttributes`, `errorAttributes`. `attributes` runs before `@Body()` / `@Query()` are resolved, so
it reads path parameters, query and headers; values derived from the payload belong in
`resultAttributes` / `errorAttributes`.

```ts
@GET("/<id>")
@TracedRequest("orders.find", {
  attributes: request => ({"order.id": request.route.params.id}),
  resultAttributes: () => ({"order.found": true}),
  errorAttributes: () => ({"order.found": false})
})
async find(@PathParam("id") id: string): Promise<Order> { ... }
```

One `@TracedRequest` per method: a second annotation throws at definition time, because the request
interceptor chain stops at the first interceptor that returns a defined result.

### `@TracedMethod`

A `@typeix/di` **method interceptor** for any injector-built class method — a controller action or a
service method, including outside HTTP (jobs, Kafka records, gRPC calls, background work). The method
must return a `Promise`; a synchronous method is refused at decoration time because the DI executor
does not await a synchronous chain.

```ts
@Injectable()
export class OrdersService {
  @TracedMethod("orders.find", {
    attributes: method => ({"order.id": method.methodArgs[0]}),
    resultAttributes: order => ({"order.status": order.status})
  })
  async find(id: string): Promise<Order> { ... }
}
```

See [Decorators](../documentation/observe/decorators.md) for every option and constraint.

## Span catalog

| Package | Spans |
|---|---|
| `@typeix/resty` | `HTTP <METHOD> <path>` (server), including 404s and `OPTIONS` preflights |
| `@typeix/resty-observe` | the span named by `@TracedRequest` / `@TracedMethod` |
| `@typeix/resty-ai` | `ai.chat` / `ai.complete <path>`, `tool <name>` |
| `@typeix/resty-graphql` | `graphql.operation <name>`, `graphql <Type>.<field>` |
| `@typeix/resty-grpc` | `grpc <service>/<method>` |
| `@typeix/resty-kafka` | `kafka.process <topic>` |
| `@typeix/resty-bullmq` | `bullmq.process <queue>` |
| `@typeix/resty-stomp` | `stomp connection`, `stomp <COMMAND>` |
| `@typeix/resty-socket-io` | `socket.io connection`, `socket.io.middleware <Name>`, `socket.io.event <event>` |
| `@typeix/resty-ws` | `ws connection`, `ws.event <event>` |
| `@typeix/resty-caching` | `cache.read <policy>`, `cache.write <policy>`, `cache.drop <policy>` |

Attributes and per-package details are in [Spans](../documentation/observe/spans.md).

## Telemetry contract

A custom provider only has to implement the contract exported by `@typeix/resty`:

```ts
interface Telemetry {
  startSpan(name: string, options?: TelemetrySpanOptions): TelemetrySpan;
}

interface TelemetrySpan {
  setAttribute(key: string, value: any): void;
  recordException(error: unknown): void;
  setStatus(status: {code: "ok" | "error"; message?: string}): void;
  end(): void;
  context?(): TelemetryContext;
}
```

`runInTelemetrySpan(telemetry, name, options, fn)` runs work inside a span and publishes its context;
`getTelemetry(injector)`, `currentTelemetry()` and `currentTelemetryContext()` read it. All telemetry
calls are wrapped so a throwing tracer, attribute resolver or span method never changes a response or
an exception.

Server-wide middleware is an **internal typeix API**: application code cannot register middleware of
its own. Use `@ObserveConfiguration`, `@TracedRequest` and `@TracedMethod`.

## Guides

- [Quick start](../documentation/observe/quick-start.md)
- [Usage](../documentation/observe/usage.md) — how spans are created, nested and read
- [Decorators](../documentation/observe/decorators.md) — `@TracedRequest` and `@TracedMethod`
- [Configuration](../documentation/observe/configuration.md) — every `@ObserveConfiguration` option
- [Spans](../documentation/observe/spans.md) — the full span and attribute reference
- [Testing](../documentation/observe/testing.md) — asserting spans with a fake provider

## API reference

| Export | Kind | Purpose |
|---|---|---|
| `@ObserveConfiguration(config)` | class decorator | declare and publish the telemetry provider |
| `OpenTelemetryProvider` | class | adapts an OpenTelemetry tracer to the `Telemetry` contract |
| `createObserveTelemetry(config)` | function | build the provider, or `undefined` when no tracer resolves |
| `resolveTracer(config)`, `resolveObserveApi(config)` | function | tracer and API resolution order |
| `OBSERVE_CONFIGURATION` | const | metadata key of the declaration |
| `ObserveConfig`, `ObserveTracerProvider` | interface | configuration shape |
| `@TracedRequest(name, options?)` | method decorator | request-interceptor span around a route handler |
| `TracedInterceptor` | class | the interceptor behind `@TracedRequest` |
| `TracedKind`, `TracedAttributes`, `TracedOptions` | types | route span options |
| `@TracedMethod(name, options?)` | method decorator | DI method-interceptor span around any method |
| `TracedMethodInterceptor` | class | the interceptor behind `@TracedMethod` |
| `TracedMethodAttributes`, `TracedMethodOptions` | types | method span options |

## Relation to other packages

| Package | Relation |
|---|---|
| [`@typeix/resty`](resty.md) | the `TELEMETRY` contract, `runInTelemetrySpan`, and the internal global middleware that starts the HTTP span |
| [`@typeix/modules`](modules.md) | the `after-graph` bootstrap contributor that publishes the provider |
| [`@typeix/di`](di.md) | the method interceptor behind `@TracedMethod` |
| [`@typeix/resty-ai`](resty-ai.md) | AI route and tool spans consume the same active context |
| every transport package | wraps its dispatch in `runInTelemetrySpan`, so its spans nest under the active trace |

## Limits

| Limit | Why |
|---|---|
| no bundled OpenTelemetry SDK or exporter | the SDK, sampler, processor and exporter are the application's choice |
| no automatic AI SDK model middleware spans | configure model spans yourself or wrap the SDK call; route and tool spans are automatic |
| spans only exist when a provider is published | without `TELEMETRY` the framework does not instrument or allocate spans |
| server-wide middleware is internal | only typeix core packages can register middleware; applications use the decorators |
| `@TracedMethod` needs a Promise-returning method | the DI executor does not await a synchronous interceptor chain |
| one `@TracedRequest` per route method | the request interceptor chain stops at the first interceptor returning a result |
