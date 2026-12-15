---
template: main.html
title: Tutorial - REST and gRPC
description: >-
  A deep dive into the grpc-resty starter: REST over HTTP and gRPC over a second port from one module
  graph, a service shared by both transports, proto-driven boot validation, health and reflection.
---

# REST and gRPC

Source: [`grpc-resty`](https://github.com/typeix/resty-starters/tree/master/grpc-resty)

The shortest starter that serves **two protocols**. REST listens on `8080`, gRPC on `50051`, and both
resolve the same `GreetingService` — so a `POST` and an rpc read and write the same counters, and neither
transport duplicates any domain logic.

It is the smallest example of the pattern the rest of the set builds towards: **one module graph, several
inbound transports.** The chat-system tutorial does the same with HTTP plus STOMP; this does it with
HTTP plus a binary protocol on its own port.

## What it demonstrates

| Concept | Where |
|---|---|
| REST and gRPC sharing one injector | `pipeServer` then `pipeGrpc` on `AppModule` |
| A singleton across both transports | `GreetingService` in `shared_providers` |
| The `.proto` as the source of truth | `proto/greeting.proto` |
| Unary rpcs with metadata | `@Unary`, `@GrpcMessage`, `@GrpcMetadataValue` |
| Status mapping the caller can act on | `GrpcError(status.NOT_FOUND, …)` |
| Health and reflection | `health: true`, `reflection: true` in `@GrpcConfiguration` |
| gRPC-only bootstrap | `createModuleInjector`, when there is no REST side |

## Project layout

```text
grpc-resty/
├── proto/
│   ├── greeting.proto          # the rpcs, the message shapes
│   └── health.proto            # a copy, so the collection needs no node_modules path
├── src/
│   ├── app.module.ts           # @KafkaConfiguration-style @GrpcConfiguration beside @RootModule
│   ├── bootstrap.ts            # pipeServer, then pipeGrpc, then pipeSwagger
│   ├── controllers/
│   │   ├── grpc/
│   │   │   ├── greeting.controller.ts   # @GrpcController, two @Unary rpcs
│   │   │   └── greeting.types.ts        # the wire types, hand-kept in step with the proto
│   │   └── rest/
│   │       └── greeting.controller.ts   # the same service over HTTP
│   ├── services/
│   │   └── greeting.service.ts # the shared counters
│   └── test/
│       ├── greeting.controller-spec.ts  # both transports, real grpc-js client
│       ├── swagger.spec.ts              # the OpenAPI document, no server booted
│       └── test-server.ts              # the harness
└── bruno/                      # a Bruno collection for manual testing
```

Both controllers are named `GreetingController`. They are unrelated classes in different folders, and
they are registered separately — one as a REST route, one as a proto service.

## Boot order

```ts
async function bootstrap() {
  const http = createServer();
  await pipeServer(http, AppModule);                       // builds the module injector
  const grpc = grpcServer();
  const {port} = await pipeGrpc(grpc, AppModule, {port});  // reuses that injector
  await pipeSwagger(http, AppModule, {path: "/docs", yaml: true});
  http.listen(8080);
}

bootstrap();
```

The order is the whole design. `pipeServer` builds the module injector and publishes it on the root
module; `pipeGrpc` finds it and reuses it. That is what makes `shared_providers` a **singleton across
both transports** rather than one instance per pipe.

`pipeGrpc` returns the bound port, and `port: 0` lets the OS choose — which is what a test wants, and why
two suites can run at once without colliding.

### gRPC without REST

A gRPC-only service skips `pipeServer` entirely:

```ts
const kafka = await pipeGrpc(grpc, AppModule, {port: 50051});
```

`pipeGrpc` builds the injector itself through `createModuleInjector`, which `@typeix/resty` exports for
exactly this case. Nothing else changes.

## Two ports, always

One port cannot serve both protocols, because grpc-js does the framing. There is no multiplexing to
configure and no prefix to route on — a gRPC listener and an HTTP listener are different things.

## The controller

```ts
@GrpcController({service: "greeting.GreetingService"})
export class GreetingController {
  @Inject() greeting: GreetingService;

  @Unary()
  greet(@GrpcMessage() request: GreetRequest, @GrpcMetadataValue("x-tenant") tenant?: string): GreetReply {
    const locale = request.locale ?? tenant;
    const {message, greetedAt} = this.greeting.greet(request.name, locale);
    return {message, greeted_at: greetedAt};
  }
}
```

Three things worth noticing.

**`@GrpcMetadataValue("x-tenant")`** reads a metadata entry — how a gRPC caller sends what an HTTP caller
would send as a header. gRPC lowercases header keys, so the name is matched lowercase.

**A controller instance is built per call**, not per connection. gRPC multiplexes thousands of calls over
one socket, so per-connection state would be shared between unrelated callers. The class is listed in
`@RootModule({controllers})` like any other controller; `pipeGrpc` creates the child injectors.

**The `.proto` is validated before the port opens.** Every rpc declared in the descriptor needs a handler,
because `partialServices` defaults to `false`. A renamed rpc or a handler in the wrong streaming shape is a
boot failure naming the rpc, not an `UNIMPLEMENTED` a client discovers at runtime.

## Errors the caller can act on

```ts
@Unary()
count(@GrpcMessage() request: CountRequest): CountReply {
  const count = this.greeting.count(request.name);
  if (count === 0) {
    throw new GrpcError(status.NOT_FOUND, `no greetings recorded for "${request.name}"`);
  }
  return {count};
}
```

`GrpcError` reaches the client with its status and message intact. **Any other throw is treated as a bug**:
the client gets `UNKNOWN` with the message replaced, which is what `errorMasking` controls. An unexpected
error should not hand a caller an internal detail.

## Health and reflection

```ts
@GrpcConfiguration({
  protoPath: ["proto/**/*.proto"],
  credentials: {mode: "insecure"},
  health: true,
  reflection: true
})
```

`health: true` registers `grpc.health.v1.Health`, the probe a Kubernetes readiness check sends.
`reflection: true` is what lets `grpcurl` list and describe the service **without generated stubs** — but
it needs `@grpc/reflection`, an optional dependency, so a project that wants it must install it. Asking for
reflection without the package is a boot error naming the package rather than a module-not-found stack.

Two consequences worth knowing:

- **`protoPath` globs resolve from `process.cwd()`**, so they are written relative to the package root —
  `proto/`, not `src/proto/`.
- **Health is not listed by reflection.** `ReflectionService` indexes the application's package
  definition, while health is registered from its own proto, so `grpcurl list` shows your services but not
  `grpc.health.v1.Health`. A probe calls it by name, which needs no discovery.

## Running it

```bash
npm install
npm run build
npm start
```

REST is on `8080` (`PORT` overrides), gRPC on `50051` (`GRPC_PORT` overrides), and Swagger is at
`/docs` — documenting the **REST** routes only. A `@GrpcController` is not an `@Controller`, so rpcs never
enter the OpenAPI document; the gRPC surface is what reflection and `grpcurl` are for.

```bash
curl -s -X POST localhost:8080/greetings -H 'content-type: application/json' -d '{"name":"ada"}'
# {"message":"Hello, ada — this is greeting number 1","greeted_at":"1796764740392"}

grpcurl -plaintext -d '{"name":"ada"}' localhost:50051 greeting.GreetingService/Greet
grpcurl -plaintext -d '{"service":""}' localhost:50051 grpc.health.v1.Health/Check
# {"status":"SERVING"}
grpcurl -plaintext localhost:50051 list
```

The same counter, from either side:

```bash
curl -s -X POST localhost:8080/greetings -H 'content-type: application/json' -d '{"name":"ada"}' > /dev/null
grpcurl -plaintext -d '{"name":"ada"}' localhost:50051 greeting.GreetingService/Count
# {"count":"1"}
```

## Tests

```bash
npm test        # 22 specs, both transports on ephemeral ports
npm run test:cov
```

The specs boot the real application and drive it with a genuine `@grpc/grpc-js` client built from the same
proto, so proto loading, discovery, boot validation, the binder, the decoder and the status mapping are all
under test. Nothing is mocked.

Two harness details that matter:

- **A grpc-js client needs a real `Metadata` instance.** A plain object is silently dropped, which looks
  exactly like a handler that never received its metadata.
- **Proto paths are anchored by resolving the installed package**, not hard-coded relative paths, which
  break if the file moves.

## Pitfalls

**`errorMasking` hides your messages.** A bare `throw new Error(…)` becomes `UNKNOWN` with a
replaced message. Use `GrpcError` when the caller should act on the status.

**`@Args` on a scalar does not need an explicit type.** `bindingOf` computes `options.type ?? paramType`,
and `emitDecoratorMetadata` supplies `paramType`, so an explicit type on a scalar is documentation rather
than a requirement. It matters for a union or a custom scalar.

**A numeric id maps to `Float!`.** `@typeix/resty-graphql` and the grpc binder reject
`GraphQLScalarType` instances, so declare ids as `number` and expect `int64` on the wire as a **string**
under the `longs: String` loader default.

**Two `GreetingController` classes is deliberate.** They are separate registrations; renaming one to match
the other would not merge them.

## Where to go next

- [gRPC usage](../documentation/grpc/usage.md) — the transport, the binder and the lifecycle
- [RPC shapes](../documentation/grpc/rpc-shapes.md) — server-, client- and bidi streaming
- [Configuration](../documentation/grpc/configuration.md) — credentials, limits, keepalive, masking
- [Errors](../documentation/grpc/errors.md) — status codes and what the client sees
- [Chat system](chat-system.md) — the same shared-graph pattern with a broker instead of a proto