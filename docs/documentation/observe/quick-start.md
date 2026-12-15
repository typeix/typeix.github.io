---
template: main.html
title: Observe quick start
description: >-
  Wiring @typeix/resty-observe: @ObserveConfiguration with a tracer provider, @TracedRequest on a
  route and @TracedMethod on a service method.
---
# Observe quick start

Tracing needs one decorator on the root module. Once a telemetry provider is published, every
instrumented package in the process — HTTP, AI, GraphQL, gRPC, Kafka, BullMQ, STOMP, Socket.IO, WS and
caching — starts spans with no further wiring.

## Requirements

- Node.js `^26.0.0`
- `@typeix/resty` `^10.0.0`
- an OpenTelemetry tracer, or `@opentelemetry/api` for the lazy lookup

## Install

```bash
npm i @typeix/resty-observe
npm i @opentelemetry/api
```

`@opentelemetry/api` is an optional peer and is required lazily. The SDK, exporter and processor are
yours to install and configure.

## Configure a tracer

```ts
import {RootModule} from "@typeix/resty";
import {ObserveConfiguration} from "@typeix/resty-observe";
import {NodeTracerProvider} from "@opentelemetry/sdk-trace-node";

const provider = new NodeTracerProvider();
provider.register();

@ObserveConfiguration({
  serviceName: "orders-api",
  tracerProvider: provider
})
@RootModule({
  shared_providers: [OrdersService],
  controllers: [OrdersController]
})
class Application {}
```

`@ObserveConfiguration` contributes the provider in the `after-graph` bootstrap phase. If no tracer can
be resolved — no tracer supplied and `@opentelemetry/api` not installed — it publishes nothing and the
application boots with telemetry disabled.

Passing a tracer directly works too:

```ts
@ObserveConfiguration({tracer})
@RootModule({shared_providers: [], controllers: [OrdersController]})
class Application {}
```

## Trace a route

```ts
import {Controller, GET, PathParam} from "@typeix/resty";
import {TracedRequest} from "@typeix/resty-observe";

@Controller({path: "/orders"})
export class OrdersController {
  constructor(private readonly orders: OrdersService) {}

  @GET("/<id>")
  @TracedRequest("orders.get", {
    attributes: request => ({"order.id": request.route.params.id}),
    resultAttributes: () => ({"order.found": true}),
    errorAttributes: () => ({"order.found": false})
  })
  async get(@PathParam("id") id: string): Promise<unknown> {
    return this.orders.find(id);
  }
}
```

Every HTTP request already has an `HTTP GET /orders/<id>` server span from resty; `@TracedRequest`
adds a child span around the handler with the attributes you choose.

## Trace a service method

```ts
import {Injectable} from "@typeix/resty";
import {TracedMethod} from "@typeix/resty-observe";

@Injectable()
export class OrdersService {
  @TracedMethod("orders.find", {
    attributes: method => ({"order.id": method.methodArgs[0]})
  })
  async find(id: string): Promise<unknown> {
    return this.repository.find(id);
  }
}
```

`@TracedMethod` is a dependency injection method interceptor: it works on any injector-built class and
outside HTTP — from a BullMQ job, a Kafka record, a gRPC call or a background scope.

## What you get

```text
HTTP GET /orders/ORD-1          resty server span (automatic)
  ├─ orders.get                 @TracedRequest
  │   └─ orders.find            @TracedMethod
  └─ http.response.status_code
```

The spans share one trace id, even when `NodeTracerProvider.register()` was not called, because the
framework passes the parent context explicitly to the tracer.

## Next

- [Usage](usage.md) — how spans are created, nested and read
- [Decorators](decorators.md) — `@TracedRequest` and `@TracedMethod`
- [Configuration](configuration.md) — every `@ObserveConfiguration` option
- [Spans](spans.md) — the full span and attribute reference
- [Testing](testing.md) — asserting spans with a fake provider
