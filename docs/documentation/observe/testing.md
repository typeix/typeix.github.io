---
template: main.html
title: Observe testing
description: >-
  Asserting spans in @typeix/resty-observe tests with a fake TELEMETRY collector, including
  @TracedMethod, @TracedRequest against a real HTTP server and the in-memory BullMQ transport.
---
# Testing telemetry

Telemetry is easy to assert because the whole framework speaks the `TELEMETRY` contract: publish a
collector under `TELEMETRY` on the shared injector and read the spans it recorded. No OpenTelemetry
SDK or exporter is needed.

## A collector

```ts
import {TELEMETRY} from "@typeix/resty";

function createCollector() {
  const spans: any[] = [];
  const telemetry = {
    startSpan(name: string, options: any) {
      const span: any = {
        name,
        kind: options?.kind,
        parent: options?.parent,
        attributes: {...(options?.attributes ?? {})},
        status: undefined,
        exception: undefined,
        ended: false,
        setAttribute(key: string, value: any) { span.attributes[key] = value; },
        recordException(error: unknown) { span.exception = error; },
        setStatus(status: any) { span.status = status; },
        end() { span.ended = true; }
      };
      spans.push(span);
      return span;
    }
  };
  return {spans, telemetry};
}
```

## Publish it

```ts
import {Module, ModuleInjector, RootModule} from "@typeix/resty";

const {spans, telemetry} = createCollector();

@RootModule({
  shared_providers: [{provide: TELEMETRY, useValue: telemetry}],
  controllers: []
})
class Application {}
```

For an HTTP test, boot a real server with `pipeServer(server, Application)`; the graph already
carries the collector, and real requests exercise the HTTP server span and `@TracedRequest` nesting
exactly as production does.

## Asserting `@TracedMethod`

```ts
import {Injectable} from "@typeix/resty";
import {TracedMethod} from "@typeix/resty-observe";

@Injectable()
class OrdersService {
  @TracedMethod("orders.find", {attributes: method => ({"order.id": method.methodArgs[0]})})
  async find(id: string): Promise<{id: string}> {
    return {id};
  }
}

@Module({providers: [OrdersService], shared_providers: [{provide: TELEMETRY, useValue: telemetry}]})
class FeatureModule {}

const injector = await ModuleInjector.createAndResolve(FeatureModule, []);
const service = injector.getInjector(FeatureModule).get(OrdersService);
await service.find("ORD-1");

expect(spans[0].name).toBe("orders.find");
expect(spans[0].attributes).toEqual({"order.id": "ORD-1"});
expect(spans[0].status).toEqual({code: "ok"});
expect(spans[0].ended).toBe(true);
```

## Asserting `@TracedRequest` and nesting

With a route, the HTTP server span is created by the internal global middleware and `@TracedRequest`
adds a child; both share the active context:

```ts
import {createServer} from "http";
import {AddressInfo} from "net";
import {pipeServer} from "@typeix/resty";

const collector = createCollector();
// ... Application with collector in shared_providers and POST /orders route ...
const server = createServer();
await pipeServer(server, Application);
await new Promise<void>(resolve => server.listen(0, "127.0.0.1", resolve));
const port = (server.address() as AddressInfo).port;
// send a real POST /orders through http.request ...
await new Promise(resolve => setImmediate(resolve)); // the span ends after the response write
await new Promise<void>(resolve => server.close(() => resolve()));

const serverSpan = collector.spans.find(span => span.name.startsWith("HTTP "));
const routeSpan = collector.spans.find(span => span.name === "orders.find");
expect(routeSpan.parent).toEqual(serverSpan.context?.());
expect(serverSpan.ended).toBe(true);
expect(routeSpan.ended).toBe(true);
```

A span stub without `context()` still works: `runInTelemetrySpan` falls back to `{value: span}` so the
child receives the parent span itself.

## BullMQ with the in-memory transport

```ts
import {MemoryQueueTransport, pipeBullMQ} from "@typeix/resty-bullmq";

const transport = new MemoryQueueTransport();
const queue = await pipeBullMQ(Application, {transport, autoStart: false});
const {id} = await queue.producer.add("emails", "send-email", {to: "a@example.com"});
await queue.start();
const job = await queue.producer.getJob("emails", id);
expect(job?.state).toBe("completed");
expect(collector.spans.find(span => span.name === "bullmq.process emails")).toBeDefined();
await queue.stop();
```

## Testing with the real OpenTelemetry adapter

If you want to assert against the real SDK, install `@opentelemetry/sdk-trace-base` and use its
`InMemorySpanExporter` with a `BasicTracerProvider` (or `NodeTracerProvider`), pass the provider to
`@ObserveConfiguration`, and inspect the exported spans. That exercises the adapter itself; the
collector above is enough for the application's own span assertions.

## What to assert

- the span name and `kind`;
- the attributes the decorator or package documents;
- `status` — `{code: "ok"}` for a successful annotated span, `{code: "error", message}` for a throw;
- `exception` on a failed handler;
- `ended === true`, including on the error path;
- the parent/child relationship where nesting matters;
- that nothing throws when no provider is published.

## Next

- [Usage](usage.md)
- [Decorators](decorators.md)
- [Configuration](configuration.md)
- [Spans](spans.md)
