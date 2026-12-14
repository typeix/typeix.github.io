---
template: main.html
title: Observe usage
description: >-
  How telemetry works in @typeix/resty-observe: the TELEMETRY contract, automatic spans on every
  transport, nesting through runInTelemetrySpan, custom providers and failure isolation.
---
# Observe usage

`@typeix/resty` defines a small, dependency-free telemetry contract. A provider is published under
the `TELEMETRY` token on the shared injector; every instrumented package reads it and runs its work
inside `runInTelemetrySpan`. Nothing in the core depends on OpenTelemetry.

`@typeix/resty-observe` supplies an OpenTelemetry implementation of that contract and the two span
decorators.

## What is traced automatically

Once a provider is published, these packages emit spans without any per-route configuration:

| Package | Spans |
|---|---|
| `@typeix/resty` | `HTTP <METHOD> <path>` for every request, including unmatched routes and `OPTIONS` preflights |
| `@typeix/resty-ai` | `ai.chat` / `ai.complete <path>` and `tool <name>` |
| `@typeix/resty-graphql` | `graphql.operation <name>` and `graphql <Type>.<field>` |
| `@typeix/resty-grpc` | `grpc <service>/<method>` |
| `@typeix/resty-kafka` | `kafka.process <topic>` |
| `@typeix/resty-bullmq` | `bullmq.process <queue>` |
| `@typeix/resty-stomp` | `stomp connection` and `stomp <COMMAND> [destination]` |
| `@typeix/resty-socket-io` | connection, middleware and event spans |
| `@typeix/resty-ws` | connection and event spans |
| `@typeix/resty-caching` | `cache.read`, `cache.write`, `cache.drop <policy>` |

The server span is started by a typeix-**internal** global middleware, before the router matches a
route — which is why a 404 and a preflight are included — and ends after the response is written.
Server-wide middleware is not a public registration API; applications configure telemetry with the
decorators.

The full attribute reference is in [Spans](spans.md).

## Publishing a provider

```ts
import {ObserveConfiguration} from "@typeix/resty-observe";

@ObserveConfiguration({serviceName: "orders-api", tracerProvider: provider})
@RootModule({shared_providers: [], controllers: [OrdersController]})
class Application {}
```

`@ObserveConfiguration` reads its configuration from the class it decorates and contributes the
provider through an `after-graph` bootstrap contributor. Two forms are accepted:

- `tracerProvider` — anything with `getTracer(name, version)`, e.g. a `NodeTracerProvider` or
  `BasicTracerProvider`;
- `tracer` — a pre-built tracer, which wins over every lookup.

Without either, the package resolves `@opentelemetry/api` lazily and asks its global tracer provider.
If that package is not installed and no tracer was supplied, nothing is published and the application
runs without tracing instead of failing to boot. See [Configuration](configuration.md).

## Nesting and context

The framework keeps the active span context in its own `AsyncLocalStorage` from `@typeix/router`
(`runInTelemetrySpan`), not in OpenTelemetry's global context manager. That matters because a
`NodeTracerProvider` only installs the OpenTelemetry `AsyncLocalStorageContextManager` when
`provider.register()` is called; passing a `tracerProvider` without calling `register()` leaves
`@opentelemetry/api` on its no-op context manager, where `context.with` does nothing.

With the framework-owned context:

- a child started inside `runInTelemetrySpan` receives the active parent automatically;
- `OpenTelemetryProvider` calls `tracer.startSpan(name, options, parent)` with an explicit parent
  context;
- `TelemetrySpanOptions.parent` can override the active parent;
- `currentTelemetry()` and `currentTelemetryContext()` read the current scope from any code.

So these all share one trace id without requiring `provider.register()`:

```text
HTTP POST /orders
  ├─ cache.read orders
  ├─ orders.total          @TracedMethod
  └─ tool order.find       @typeix/resty-ai
```

## The contract

A custom provider — an in-memory collector in tests, or another tracing backend — implements the
interfaces exported by `@typeix/resty`:

```ts
import {Telemetry, TelemetrySpan, TelemetrySpanOptions, TELEMETRY, TelemetryContext} from "@typeix/resty";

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

Publish it on the shared injector:

```ts
@RootModule({
  shared_providers: [{provide: TELEMETRY, useValue: myTelemetry}],
  controllers: [OrdersController]
})
class Application {}
```

Helpers exported by `@typeix/resty`:

| Export | Purpose |
|---|---|
| `TELEMETRY` | the injector token of the provider |
| `ROUTE_INFO` | the controller/handler/method/path metadata of the current route |
| `getTelemetry(injector)`, `getRouteInfo(injector)` | read the tokens along the injector parent chain |
| `runInTelemetrySpan(telemetry, name, options, fn)` | run work inside a span; publishes its context |
| `currentTelemetry()`, `currentTelemetryContext()` | read the active provider and context |

## Failure isolation

Telemetry must never change the behaviour of the code it observes:

- a `startSpan` that throws is ignored and the work runs with no span;
- a span method (`setAttribute`, `recordException`, `setStatus`, `end`) that throws is swallowed;
- an attribute resolver that throws is swallowed;
- on a handler throw the span records the exception, sets an error status and the original error is
  rethrown unchanged;
- the span always ends in `finally`.

No provider published means no span is allocated and no telemetry code runs on the request path.

## Decorators

Use `@TracedRequest` for a route handler and `@TracedMethod` for any injector-built method. Both are
documented in [Decorators](decorators.md).

## Next

- [Quick start](quick-start.md)
- [Decorators](decorators.md)
- [Configuration](configuration.md)
- [Spans](spans.md)
- [Testing](testing.md)
