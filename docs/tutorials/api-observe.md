---
template: main.html
title: "Tutorial - Traced orders"
description: >-
  A deep dive into the api-observe starter: one @ObserveConfiguration decorator, three levels of
  nested spans sharing one trace, and an in-memory exporter that makes every recorded span readable
  over HTTP without a collector.
---

# Traced orders

Source: [`api-observe`](https://github.com/typeix/resty-starters/tree/master/api-observe)

The fourteenth starter, and the second in a row whose interesting code is a **decorator** rather than
a handler.

[`@typeix/resty-observe`](../packages/resty-observe.md) adapts an OpenTelemetry tracer to the
dependency-free `TELEMETRY` contract of [`@typeix/resty`](../packages/resty.md). Once a provider is
published under that token the router spans *every* request, and this starter then makes the result
**visible**: `GET /admin/spans` reads the recorded spans back over HTTP. That endpoint is the point of
the whole application, because a route can be annotated for observability and still emit nothing —
and the only way to tell those two apart is to look.

No collector, no database, no external service. Boot it, curl it, read your own traces.

## The problem it is about

Tracing is the one piece of infrastructure whose absence produces no error. Three ways it can be wrong,
and none of them changes a response:

- **Nothing is emitted at all.** The decorators are in place, the package is installed, and no provider
  was ever published under `TELEMETRY` — so `getTelemetry(injector)` answers `undefined` and the request
  path is a no-op. Every route still answers 200.
- **Spans are emitted, but flat.** Each level of work opens its own span with no parent, so a trace
  viewer shows four unrelated dots instead of one request. Nesting depends on the active context being
  carried through the call, which is exactly what a framework cannot assume about your async code.
- **You cannot see them.** The spans exist and are correct, and they go to a processor you configured
  once and never checked. "Instrumented" and "emitting" are indistinguishable from the outside.

Each has a different fix, and the fix depends on knowing which one you have. So the starter is built
around a **readable exporter** rather than a configuration file.

## What it demonstrates

| Case | Where |
|---|---|
| the whole wire-up, one decorator | `application.ts` |
| a provider built at import time, not in `bootstrap` | `tracing.ts` |
| a server span around every request, including 404s | the router, via the internal middleware |
| an annotated span on a route handler | `@TracedRequest` on `find` and `place` |
| attributes read from the **path**, before the body exists | `attributes` on `orders.find` |
| attributes read from the **result**, because the body is unparsed | `resultAttributes` on `orders.place` |
| two different failure kinds, classified apart | `RouterError` vs a plain `Error` |
| a nested span inside a service method | `@TracedMethod` on `find` |
| a `client` span around an upstream call | `@TracedMethod` on `authorize` |
| arguments read off the `Method` descriptor, not a request | `method.methodArgs[0]` |
| the spans readable over HTTP, filtered and paged | `GET /admin/spans` |
| a query validated by a Standard Schema, and documented from it | `@QuerySchema(spanQuerySchema)` |
| an SDK span rendered as JSON | `span-view.ts` |

## Project layout

```text
api-observe/src
├── application.ts                          @ObserveConfiguration + @RootModule
├── bootstrap.ts                            pipeServer, pipeSwagger — no tracing step
├── controllers/rest/
│   ├── orders.controller.ts                @TracedRequest on the two route handlers
│   └── traces.controller.ts                /admin/{health,spans,reset}
└── modules
    ├── orders/
    │   ├── order.ts                        the DTO, with @ApiProperty
    │   └── orders.service.ts               @TracedMethod spans, a simulated gateway
    └── telemetry/
        ├── tracing.ts                      exporter + provider, built at import time
        ├── span-query.ts                   the zod Standard Schema behind the query
        └── span-view.ts                    ReadableSpan → JSON
```

`OrdersService` is an ordinary module provider that only `OrdersController` injects. It still reaches
the telemetry provider, because its module injector's parent chain ends at the **shared** injector where
`@ObserveConfiguration` published the provider — which is what `getTelemetry` walks. No service has to
declare anything about tracing.

## Booting

There is **no tracing pipe and no router option**. The declaration is a class decorator:

```ts
@ObserveConfiguration({
  serviceName: SERVICE_NAME,
  version: SERVICE_VERSION,
  tracerProvider
})
@RootModule({
  providers: [OrdersService],
  controllers: [OrdersController, TracesController]
})
export class Application {}
```

`@ObserveConfiguration` contributes the provider during the **`after-graph`** bootstrap phase, the way
`@SecurityConfiguration` installs the guard chain. From then on `Router#requestHandler` calls
`getTelemetry(injector)` per request and opens a server span named `HTTP <METHOD> <path>`.

`bootstrap.ts` therefore has **no tracing step at all** — the first request after boot is already
traced, because the provider was published while `pipeServer` was building the graph.

### The provider has to exist when the class is decorated

This is the one genuinely awkward part, and it is the same shape as the caching starter's late-bound
store. `@ObserveConfiguration` is a **class decorator**, so its declaration is frozen when
`application.ts` is *imported* — long before `bootstrap` runs any async step, and it snapshots its
config right then.

So `tracing.ts` builds the exporter and the provider **at module import time**:

```ts
export const spanExporter = new InMemorySpanExporter();

export const tracerProvider = new NodeTracerProvider({
  spanProcessors: [new SimpleSpanProcessor(spanExporter)]
});
```

Two details in that snippet are load-bearing:

- **`spanProcessors`, not `addSpanProcessor()`.** The SDK is version 2, where processors are passed to
  the constructor; the older method no longer exists.
- **`SimpleSpanProcessor`, not `BatchSpanProcessor`.** The simple processor exports a span
  **synchronously when it ends**, so by the time the next request arrives the previous one is already in
  the exporter. A batch processor flushes on a timer, and a client reading `/admin/spans` right after a
  request would race it. A real deployment wants the batch processor and an OTLP exporter — a change
  inside `tracing.ts` and nowhere else.

`provider.register()` is deliberately **not** called. The decorator resolves a tracer straight from the
provider passed to it; registering would only matter for libraries that look up the global OpenTelemetry
API, and skipping it keeps the example free of global state.

### Why pass `tracerProvider` instead of letting it resolve

The decorator accepts a `tracer`, a `tracerProvider` (this case) or an `api`. With none of them it tries
to `require("@opentelemetry/api")` lazily and, if that fails, **publishes nothing instead of failing the
boot** — telemetry off, application up. Passing the provider makes the example self-contained and keeps
the tracer in this process, where `GET /admin/spans` can read it.

## The three levels, and how to see each one

Start the server first:

```bash
npm install && npm start     # listens on 8080, Swagger at /docs
```

### A request produces a tree, not a dot

```bash
curl -s -X POST localhost:8080/admin/reset > /dev/null
curl -s localhost:8080/orders/ORD-1 > /dev/null
curl -s 'localhost:8080/admin/spans?name=orders'
```

```text
HTTP GET /orders/ORD-1        server    ok        ← the router, before routing
└─ orders.find                internal  ok        ← @TracedRequest on the handler
   └─ orders.lookup           internal  ok        ← @TracedMethod on the service
```

All three share one `traceId`, because nested spans inherit the active context. The framework owns an
`AsyncLocalStorage` for it and `OpenTelemetryProvider` passes the parent context **explicitly** to
`tracer.startSpan(name, options, parent)` — which is why nesting works even though
`provider.register()` was never called and the global context manager is a no-op.

`orders.lookup` is a **DI method interceptor**, the same mechanism `@Cached` rides on, so it works no
matter who calls the service: a job, a Kafka record, another handler.

### Attributes: before the body, or after it

`attributes` runs **before** `@Body()` and `@Query()` are resolved, so it can only read what already
exists — path parameters, query, headers:

```ts
@GET("orders/<id:([A-Za-z0-9-]+)>")
@TracedRequest("orders.find", {
  attributes: request => ({ "order.id": request.route.params.id }),
  resultAttributes: () => ({ "order.found": true }),
  errorAttributes: () => ({ "order.found": false })
})
```

The payload of a `POST` is not parsed yet when the span opens, so `place` derives its attributes from
the **result**, and classifies a failure from the thrown error:

```ts
@POST("orders")
@TracedRequest("orders.place", {
  resultAttributes: (order: Order) => ({
    "order.id": order.id, "order.sku": order.sku,
    "order.quantity": order.quantity, "order.total": order.total
  }),
  errorAttributes: error => ({
    "order.rejected": error instanceof RouterError ? "unknown-sku" : "payment-refused"
  })
})
```

Putting a body-derived value in `attributes` is the one mistake this starter is designed to make
visible: the key would be recorded as `undefined` on every request.

### Two failure kinds, told apart

The service throws two different things on purpose, so the annotations have something to classify:

```bash
curl -s -o /dev/null -w "%{http_code}\n" localhost:8080/orders/NOPE     # 404, unknown id
curl -s -X POST localhost:8080/orders \
  -H 'content-type: application/json' -d '{"sku":"dock","quantity":5}'  # refused
```

- An **unknown sku or id** throws a `RouterError` 404 — a caller mistake.
- A **charge above the gateway ceiling** throws a plain `Error` — an upstream refusal. `dock` × 5 is
  64500 cents against a 50000 ceiling; `monitor` × 2 is 49800 and passes.

Both record an error status and the exception on the annotated span *and* on the server span. Note what
happens on the wire, though: without an `@OnError` route the router's error pass re-dispatches and
reports any thrown handler error as a **404**. The trace is where the real failure is visible — which is
the second reason this starter exists.

`place` stores the order **only after** the charge was authorized, so a refused payment leaves no order
behind and the candidate id is never committed.

### Reading a span back as JSON

`ReadableSpan` is not JSON friendly: times are `[seconds, nanoseconds]` tuples, kind and status are
numeric enums, and the object carries SDK internals. `span-view.ts` is the stable shape the endpoint
returns, mapping the enums to names and **dropping `exception.stacktrace`** — the message identifies the
failure and the stack is already in the server log, while keeping it would make every error span dozens
of lines long.

```bash
curl -s 'localhost:8080/admin/spans?name=payments&limit=5'
```

`name` is a substring filter and `limit` a positive integer, both validated by a **Standard Schema**:

```ts
export const spanQuerySchema = z.object({
  name: z.string().optional(),
  limit: z.coerce.number().int().positive().optional()
});
```

`@QuerySchema` validates the raw `URLSearchParams` and delivers the parsed object, so `limit` reaches the
handler as a number and a bad value is a **400** rather than a silently ignored filter. `z.coerce.number()`
is what turns the string `"1"` into `1`. The same schema lets `resty-swagger` expand one documented query
parameter per property with no `@ApiQuery` — which is why it is an object schema and not a class: a class
resolves to a `$ref` the query inference cannot expand.

### Whether a provider is there at all

```bash
curl -s localhost:8080/admin/health
# {"status":"ok","service":"api-observe","telemetry":"openTelemetry","exporter":"in-memory","spans":7}
```

`telemetry` is `getTelemetry(this.injector) === undefined ? "absent" : "openTelemetry"` — the same
optional lookup the router uses. Without `@ObserveConfiguration` it would answer `absent` and every route
would still serve. That single field is the difference between the first and second failure modes above.

## Guards the package puts in your way

- **`@TracedMethod` needs a `Promise`-returning method.** A synchronous method is refused at
  *decoration* time, because the DI executor does not await a synchronous chain.
- **One `@TracedRequest` per route method.** A second annotation throws at definition time, because the
  request interceptor chain stops at the first interceptor that returns a defined result.
- **`@TracedMethod` survives the security guard chain; `@TracedRequest` does not.** A global request
  interceptor that returns a value short-circuits every controller- and method-level *request*
  interceptor — which includes any app using `@SecurityConfiguration`. A DI **method** interceptor is
  not in that chain, so a service span still opens.
- **A throwing tracer never changes a response.** Every telemetry call is wrapped, so a bad attribute
  resolver or a broken span cannot turn a 200 into a 500.
- **No tracer means telemetry off, not a failed boot.** The decorator publishes nothing rather than
  throwing when it cannot resolve one.

## Testing it

```bash
npm test          # 13 tests, 2 suites, no network, no collector
```

Two suites, and the split is deliberate:

- **`observe-spec.ts`** boots the application **once** over a real listener on port `0` and asserts the
  behaviour through `fetch`, because `pipeServer` stores the module injector on the root module class and
  a second boot throws. Every case shares one `Application` and resets the exporter in `beforeEach`.
- **`span-view-spec.ts`** tests the `ReadableSpan` → JSON mapping in isolation: the `HrTime` conversion,
  every kind and status code, and the omission of an empty message.

Two details worth copying:

- `beforeEach` calls `spanExporter.reset()` **directly** rather than through `POST /admin/reset`, because
  the reset request is itself traced and would leave one span behind in every case.
- `afterAll` closes the listener **and** calls `injector.destroy()`. The listener is the obvious handle;
  the injector is the one that otherwise keeps jest alive, so a spec that only closes the server hangs.

## Where to go next

- [`@typeix/resty-observe`](../packages/resty-observe.md) — the full API, the span catalog and the
  `Telemetry` contract
- [Usage](../documentation/observe/usage.md) — how spans are created, nested and read
- [Spans](../documentation/observe/spans.md) — the attribute reference per package
- [Testing](../documentation/observe/testing.md) — asserting spans with a fake provider
- [A cached catalogue](api-caching.md) — the other starter built around proving its own infrastructure
  works, with `/admin/reads` in the same role `/admin/spans` plays here