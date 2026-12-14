---
template: main.html
title: Observe decorators
description: >-
  @TracedRequest and @TracedMethod from @typeix/resty-observe: options, examples and the constraints
  of a request interceptor versus a dependency injection method interceptor.
---
# Observe decorators

The package ships two span decorators. They are not interchangeable: one is a resty request
interceptor and the other is a dependency injection method interceptor.

| | `@TracedRequest` | `@TracedMethod` |
|---|---|---|
| Mechanism | resty request interceptor | `@typeix/di` method interceptor |
| Target | a controller route handler | any injector-built class method |
| Outside HTTP | no — only a matched route | yes — jobs, Kafka records, gRPC calls, background work |
| Argument passed to `attributes` | `InterceptedRequest` | DI `Method` |
| Method requirement | any route handler | must return a `Promise` |
| Per-method limit | one `@TracedRequest` | combines with other method interceptors |

Both start a child span of the active request, job, record or RPC span and both always end their span.

## `@TracedRequest`

```ts
import {Controller, GET, PathParam, POST, Body} from "@typeix/resty";
import {TracedRequest} from "@typeix/resty-observe";

@Controller({path: "/orders"})
export class OrdersController {
  @GET("/<id>")
  @TracedRequest("orders.find", {
    attributes: request => ({"order.id": request.route.params.id}),
    resultAttributes: result => ({"order.found": result !== null}),
    errorAttributes: error => ({"order.rejected": error instanceof Error ? error.message : "unknown"})
  })
  async find(@PathParam("id") id: string): Promise<Order | null> {
    return this.orders.find(id);
  }
}
```

| Option | Meaning |
|---|---|
| `name` | span name, e.g. `"orders.find"`; an empty or missing name throws at definition time |
| `kind` | `"internal"` (default), `"client"` or `"server"` |
| `attributes` | static record, or a function of `InterceptedRequest`, applied when the span starts |
| `resultAttributes` | `(result, request) => record`, applied after the handler returned |
| `errorAttributes` | `(error, request) => record`, applied when the handler threw |

### Constraints of a request interceptor

- **Start attributes run before `@Body()` / `@Query()`.** Those parameters are resolved immediately
  before the handler, after every interceptor. `attributes` can read `request.route.params`,
  `request.route.url.searchParams` and the headers; values derived from the payload belong in
  `resultAttributes` or `errorAttributes`.
- **One `@TracedRequest` per method.** `request.handler()` runs the final handler and the first
  request interceptor that returns a defined result ends the chain. A second `@TracedRequest` on the
  same method throws at definition time instead of silently dropping a span.
- **A short-circuiting interceptor can hide `@TracedRequest`.** A global interceptor that returns a
  result — such as a security chain refusal — ends the chain before controller-level `@TracedRequest`
  runs. A refusal is supposed to skip the handler; an allowed request through a chain that calls
  `handler()` also bypasses later interceptors.
- `@TracedRequest` decorates route handlers only. For a service method use `@TracedMethod`.

The route already has an `HTTP <METHOD> <path>` server span from resty; `@TracedRequest` adds a
handler-level child span with the name, attributes and result/error detail you choose.

## `@TracedMethod`

```ts
import {Injectable} from "@typeix/resty";
import {TracedMethod} from "@typeix/resty-observe";

@Injectable()
export class OrdersService {
  @TracedMethod("orders.find", {
    attributes: method => ({"order.id": method.methodArgs[0]}),
    resultAttributes: order => ({"order.status": order.status})
  })
  async find(id: string): Promise<Order> {
    return this.repository.find(id);
  }
}
```

| Option | Meaning |
|---|---|
| `name` | span name, e.g. `"orders.find"`; an empty or missing name throws at definition time |
| `kind` | `"internal"` (default), `"client"` or `"server"` |
| `attributes` | static record, or `(method: Method) => record`, applied when the span starts |
| `resultAttributes` | `(result, method) => record`, applied after the method returned |
| `errorAttributes` | `(error, method) => record`, applied when the method threw |

`Method` is the DI handle: `method.methodArgs` holds the call arguments and `method.injector` is the
injector the instance came from. It has no request, so request or job context has to be an argument.

### Constraints of a method interceptor

- **The method must return a `Promise`.** The DI executor does not await a synchronous interceptor
  chain, so a synchronous method would return a `Promise` where its declaration says otherwise. A
  non-Promise method is refused at decoration time, naming the class and method.
- **The class must be built by the injector.** DI method interception wraps providers and classes the
  injector constructs; an instance created with `new` or a `useValue` provider is not intercepted.
- **A controller's interceptor is rebuilt per request.** All telemetry state lives in the span and the
  active context, never on the interceptor instance, so this is not a concern for tracing.
- It composes with other method interceptors — a caching decorator and `@TracedMethod` on the same
  method each wrap the call in their own span.

## Errors and telemetry failures

For both decorators, a thrown error adds the `errorAttributes`, is recorded with `recordException`, sets
an error status with the message and is rethrown unchanged. An attribute resolver or span method that
throws is swallowed. With no telemetry provider published, the handler or method runs with no span.

## Next

- [Usage](usage.md)
- [Configuration](configuration.md)
- [Spans](spans.md)
- [Testing](testing.md)
