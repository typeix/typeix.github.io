---
template: main.html
title: Observe configuration
description: >-
  Every @ObserveConfiguration option of @typeix/resty-observe, the tracer resolution order, the lazy
  OpenTelemetry API lookup and what happens when no tracer resolves.
---
# Observe configuration

One decorator on the root module declares the telemetry provider.

```ts
import {ObserveConfiguration} from "@typeix/resty-observe";

@ObserveConfiguration({
  serviceName: "orders-api",
  tracerProvider: provider
})
@RootModule({shared_providers: [], controllers: [OrdersController]})
class Application {}
```

`@ObserveConfiguration` stores its configuration under `OBSERVE_CONFIGURATION` and registers an
`after-graph` **bootstrap contributor** that builds and publishes the provider on the shared injector.
Nothing else in the bootstrap has to know that tracing exists.

## Options

| Option | Type | Meaning |
|---|---|---|
| `serviceName` | `string` | tracer name when `tracerName` is not given |
| `tracerName` | `string` | explicit tracer name, defaults to `serviceName` then `"typeix"` |
| `version` | `string` | version passed to `getTracer(name, version)` |
| `tracer` | tracer | a pre-built tracer; wins over every lookup |
| `tracerProvider` | `{getTracer(name, version)}` | a provider, e.g. `NodeTracerProvider` or `BasicTracerProvider` |
| `api` | OpenTelemetry API object | used instead of the lazy `@opentelemetry/api` lookup |

A configuration that is not an object throws when the decorator is applied. Every option is optional;
with no options at all the package tries the lazy OpenTelemetry API lookup with tracer name `"typeix"`.

## Tracer resolution order

`resolveTracer(config)` checks in this order:

1. `config.tracer`, returned as is;
2. `config.tracerProvider.getTracer(name, config.version)`;
3. the OpenTelemetry API (`config.api`, else the lazily required `@opentelemetry/api`) `trace.getTracer(name, config.version)`.

The name is `tracerName ?? serviceName ?? "typeix"`.

When nothing resolves, `createObserveTelemetry(config)` returns `undefined` and the contributor
publishes nothing. The application boots normally with telemetry disabled — no error, no cancelled
startup. That is the behaviour when `@opentelemetry/api` is not installed and no tracer was passed.

## OpenTelemetry API and parent context

`OpenTelemetryProvider` accepts the tracer and, optionally, the resolved OpenTelemetry API object:

```ts
import {OpenTelemetryProvider} from "@typeix/resty-observe";

const provider = new OpenTelemetryProvider(tracer, api);
```

The API object is used to build the span `context()` handle:
`api.trace.setSpan(base, span)` over `api.context.active()` when available, otherwise the raw span.
The parent context is then passed as the **third argument** to `tracer.startSpan(name, options, parent)`.

That means nesting works without calling `NodeTracerProvider.register()`: the framework does not rely
on OpenTelemetry's global context manager (which `register()` installs), because a provider handed
over as `tracerProvider` without `register()` leaves `@opentelemetry/api` on its no-op context
manager.

`resolveObserveApi(config)` is exported if you need the same API object the provider resolved.

## SDK setup

Configure the OpenTelemetry SDK, sampler, span processor and exporter the usual way; this package only
turns the tracer into the `Telemetry` contract.

```ts
import {NodeTracerProvider} from "@opentelemetry/sdk-trace-node";
import {BatchSpanProcessor} from "@opentelemetry/sdk-trace-base";
import {OTLPTraceExporter} from "@opentelemetry/exporter-trace-otlp-http";

const provider = new NodeTracerProvider();
provider.addSpanProcessor(new BatchSpanProcessor(new OTLPTraceExporter({url: process.env.OTEL_URL})));
provider.register(); // optional for typeix; recommended for the rest of your instrumented code

@ObserveConfiguration({serviceName: "orders-api", tracerProvider: provider})
@RootModule({shared_providers: [], controllers: [OrdersController]})
class Application {}
```

The exporter packages are not dependencies of `@typeix/resty-observe`; install the ones your backend
requires.

## Testing configuration

In a test, either pass a fake tracer with `@ObserveConfiguration({tracer})` or publish a collector
directly under `TELEMETRY` in `shared_providers`. See [Testing](testing.md).

## Next

- [Usage](usage.md)
- [Decorators](decorators.md)
- [Spans](spans.md)
- [Testing](testing.md)
