---
template: main.html
title: Request body
description: >-
  Typed request bodies in resty with @Body(): decoding, DTO instances, options for transform,
  validate, raw and limit, the status codes, how it composes with DI and interceptors, and how it
  feeds the OpenAPI document.
---
# Request body

A handler returns a plain object and the router serialises it — no `res.json()` in sight. `@Body()` is
the same idea on the way in: the parameter is decoded before the handler runs, so the signature is the
contract.

```ts
import {Body, Controller, POST} from "@typeix/resty";

@Controller({path: "/orders"})
export class OrdersController {
  @Inject() orders: OrderService;

  @POST()
  create(@Body() order: OrderDto): Promise<Order> {
    return this.orders.create(order);
  }
}
```

`POST /orders` with `{"id":"o-1","total":42}` calls `create` with an **instance** of `OrderDto`.

## What you get

| Property | Consequence |
|---|---|
| the declared class is instantiated | `order instanceof OrderDto` is `true` |
| the payload is assigned onto that instance | a class default the payload omitted survives |
| the parameter is still resolved by DI | a service in the same signature resolves as usual |
| one read per request | two `@Body()` parameters cost one stream |

```ts
class OrderDto {
  id: string;
  total: number;
  currency = "EUR";
}

@POST()
create(@Body() order: OrderDto) {
  order.currency;   // "EUR" when the payload had no currency
}
```

## Interfaces and `any`

A TypeScript interface is erased at compile time, so the runtime only sees `Object`. Name the type:

```ts
interface OrderInput {
  id: string;
  total: number;
}

@POST()
create(@Body() order: OrderInput) {}     // a plain object, typed for the compiler only
```

An `interface` **cannot** be handed to `type:` — it does not exist at runtime, so `{type: OrderInput}`
would compile and then behave as if no type was given. Two honest options:

- keep the plain object, as above, and validate it if the shape matters;
- declare a class, which is the only thing `type` can instantiate.

```ts
@POST()
create(@Body({validate: value => {
  if (typeof value.id !== "string") {
    throw new Error("id is required");
  }
}}) order: OrderInput) {}
```

`validate` answers **400** with your message, so it is where a hand-written shape check belongs.

## Parameters and options

| Option | Type | Default | Effect |
|---|---|---|---|
| `type` | `Function` or `[Function]` | the declared parameter type | what to build; `[Dto]` means a list |
| `transform` | `(raw: Buffer, contentType: string) => any` | – | full control over decoding; wins over `type`; a throw is a 400 |
| `validate` | `(value) => void` | – | runs on the decoded value; a throw is a 400 |
| `required` | `boolean` | `false` | an empty body is a 400 instead of `undefined` |
| `raw` | `boolean` | `false` | deliver the bytes untouched, no parse |
| `contentType` | `Array<string>` | – | accepted types; anything else is a 415 |
| `limit` | `number` | – | maximum bytes; a 400 above it |

### Lists

```ts
@POST("/orders/bulk")
createMany(@Body({type: [OrderDto]}) orders: OrderDto[]): Promise<void> {}
```

Every element becomes an instance, and a single object where a list is declared answers **400** rather
than handing the handler the wrong shape. `[Dto]` is the same spelling `@ApiBody({type})` uses, so the
document and the value cannot drift.

### Raw bytes

```ts
@POST("/import")
import(@Body({raw: true, limit: 5_000_000}) csv: Buffer): Promise<void> {}
```

`raw` skips the parse; `limit` still applies. Without `limit` a payload is read whole, whatever its size.

### Custom decoding

```ts
@POST("/quantity")
setQuantity(@Body({
  transform: raw => Number(raw.toString()),
  validate: value => {
    if (!Number.isFinite(value) || value < 0) {
      throw new Error("quantity must be a non-negative number");
    }
  }
}) quantity: number): Promise<void> {}
```

`transform` receives the bytes and the normalised content type, and replaces the built-in JSON
handling entirely. `validate` runs afterwards, on whatever `transform` returned.

## Status codes

The failures are real statuses, not a 500 that the router turns into a 404:

| Situation | Status | Body |
|---|---|---|
| payload is not valid JSON | **400** | `@Body: payload is not valid JSON: …` |
| `transform` or `validate` threw | **400** | `@Body: transform failed: …` / `@Body: …` |
| empty body with `required: true` | **400** | `@Body: a body is required and none was sent` |
| payload above `limit` | **400** | `@Body: payload of N bytes exceeds the limit of M` |
| list type, non-array payload | **400** | `@Body: a list type was declared but the payload is not an array` |
| declared type cannot be constructed | **400** | `@Body: cannot construct X - …` |
| `contentType` list rejects the request | **415** | `@Body: unsupported content type "…"` |

The checks run in a fixed order, which decides which status you get when two problems exist at once:

```text
content type  →  limit  →  empty / required  →  raw  →  transform  →  parse → instantiate → validate
```

So `required: true` with an explicit `contentType` list and a wrong `Content-Type` answers **415**, not
400 — the client is told the real problem first. And `required: true` combined with `raw: true` still
answers **400** for an empty body: `raw` skips the parse, not the emptiness check.

A body failure does **not** reach `@OnError()`. The status is written on the response and the refusal
body is returned, so the handler never throws and the error route is not re-dispatched. That is what
keeps the 400 — routing a failure through `@OnError` is what would overwrite it with a 404 when no
error route is registered. If you need to shape the error payload, use `validate` and put your message
in the thrown `Error`, which becomes `@Body: <your message>`.

## Content types

| Request | Result with no `contentType` option |
|---|---|
| `application/json` | parsed as JSON |
| `application/vnd.api+json` (any `+json`) | parsed as JSON |
| no `Content-Type` at all | parsed as JSON — what `curl -d` and most test clients send |
| `text/plain` or another type | delivered as a **string**, not a failed parse |

Set `contentType` to be strict; anything not listed then answers 415:

```ts
@POST("/events")
receive(@Body({contentType: ["application/json"]}) order: OrderDto) {}
```

## A payload is not inferred

A parameter with no decorator is looked up as an **injector token**, not bound to the body:

| Declaration | What happens |
|---|---|
| `create(body: any)` | `404`-shaped failure, `No provider Object` |
| `create(body: OrderDto)`, `OrderDto` not a provider | `No provider OrderDto` |
| `create(body: OrderDto)`, `OrderDto` **is** a provider | silently receives an **empty instance** |

The third row is why the decorator is explicit: inferring a body from the type would silently change
what existing code does. Declare `@Body()` and the meaning is unambiguous.

## Composition

`@Body()` is one more parameter, so it combines with everything else in a signature:

```ts
@PUT("/orders/<id>")
replace(
  @PathParam("id") id: string,
  @Body() order: OrderDto,
  @Inject() trace: TraceContext
): Promise<Order> {
  return this.orders.replace(id, order, trace.id);
}
```

Services come from the request injector; record values come from the request itself. Order in the
signature does not matter.

## Verbs

`@Body()` is not tied to a method — `POST`, `PUT`, `PATCH` and `DELETE` all deliver the payload.

A `DELETE` body is legal but unusual: it has no defined semantics and a proxy is allowed to strip it, so
reserve it for payloads you control end to end. A `GET` or `HEAD` body is read all the same, but means
nothing, and OpenAPI defines no request body for those verbs — `@typeix/resty-swagger` reports it
instead of writing one.

## Interceptors and ordering

The body is read **immediately before the handler**, after every application, controller and method
interceptor. So:

- an authentication interceptor can refuse a request without the payload ever being buffered or parsed;
- a global `limit` policy can live in an interceptor that inspects `Content-Length` first.

```ts
@Injectable()
export class RejectEmptyInterceptor implements RequestInterceptor {
  async invoke(method: InterceptedRequest): Promise<any> {
    if (method.request.headers["content-length"] === "0") {
      method.response.statusCode = 400;
      return {message: "empty body"};
    }
    return method.handler();
  }
}
```

That ordering is deliberate, and it is why `@Body()` is not implemented as another chain step. Note
that `method.handler()` calls the **final** handler rather than the next interceptor, so an interceptor
that calls it ends the chain — a transform placed after it would never run. Keep a body transform in
`@Body({transform})`, or in the handler.

### The older form

`BodyAsBufferInterceptor` still exists and publishes the raw bytes as a `Buffer`, which is what a custom
interceptor uses:

```ts
@POST()
@addRequestInterceptor(BodyAsBufferInterceptor)
action(body: Buffer) {
  return body.toString();
}
```

New code should prefer `@Body()`: it parses once, in one place, with a status that names the problem.

## OpenAPI

`@typeix/resty-swagger` reads the same declaration, so no `@ApiBody` is needed:

| Declaration | Documented request body |
|---|---|
| `@Body() dto: Dto` | `$ref` to the DTO, `required: true` |
| `@Body({type: Dto}) dto: any` | same |
| `@Body({type: [Dto]}) lines: Dto[]` | array of `Dto` |
| `@Body() qty: number` | `{type: "number"}` |
| `@Body({raw: true}) bytes: Buffer` | `application/octet-stream`, binary |
| `@Body({required: false})` | `required: false` |

The DTO describes itself with `@ApiProperty`; a class with no decorated property has nothing to reflect
at runtime, and the generator says so rather than emitting an empty schema. See
[Body from `@Body()`](../../packages/resty-swagger.md#body-from-body).

## Limits

| Limitation | Workaround |
|---|---|
| the top level only | `transform` for nested or non-JSON payloads |
| a list needs `{type: [Dto]}`, not `Array` alone | declare the element type |
| no schema validation library | `validate`, or a validator you already use |
| a payload is buffered whole | `limit`, or `raw` with your own streaming parser |

**Why `@Body()` rather than a middleware**: the framework already serialises the response from a
returned object. Reading a body by hand on every route is the asymmetry `@Body()` removes.
