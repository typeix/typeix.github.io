---
template: main.html
title: gRPC usage
description: >-
  Using @typeix/resty-grpc: the four rpc shapes, per-call dependency injection, metadata, error
  masking, interceptors, health, reflection, deadlines and rules from resty-security.
---
# gRPC usage

A `.proto` defines the service; a controller implements it. Between them, `pipeGrpc` loads the
descriptors, discovers the controllers from the module graph, and validates every rpc **before the
port opens**.

## Wiring

```ts
import {createServer} from "http";
import {pipeServer, RootModule} from "@typeix/resty";
import {GrpcConfiguration, grpcServer, pipeGrpc, shutdownGrpc} from "@typeix/resty-grpc";

@GrpcConfiguration({
  protoPath: ["proto/**/*.proto"],
  health: true,
  reflection: true,
  errorMasking: "status"
})
@RootModule({
  shared_providers: [Database],        // one instance for the process
  controllers: [GreeterController, ArticlesController]
})
class Application {}

async function bootstrap() {
  const http = createServer();
  const grpc = grpcServer();             // transport options belong here, not in the pipe

  await pipeServer(http, Application);  // builds the module injector
  const {port, health} = await pipeGrpc(grpc, Application);

  http.listen(3000);
}

bootstrap();
```

A gRPC-only service skips `pipeServer`; `pipeGrpc` builds the injector itself through
`createModuleInjector`. That export was added to `@typeix/resty` in 9.5.0 for exactly this case.

## Controller options

```ts
@GrpcController({service: "orders.OrderService", providers: [CallContext], interceptors: [tracing]})
export class OrdersController {}
```

| Option | Type | Default | Meaning |
|---|---|---|---|
| `service` | `string` | **required** | fully qualified service name: `package hello; service Hello` is `"hello.Hello"` |
| `providers` | `Array<any>` | `[]` | resolved in the **per call** child injector, next to the call and its metadata |
| `interceptors` | `Array<any>` | `[]` | applied to every rpc of this controller |

`service` must match the descriptor exactly. A wrong name is caught at boot, before the port opens,
because every rpc is validated against the loaded `.proto`:

```text
@GrpcController: service "orders.Order" is not in the loaded protos; available: orders.OrderService
```

The same check names a missing rpc, a shape mismatch and — unless `partialServices: true` — an rpc the
controller forgot to implement.

The transport options are a separate object, handed to `grpcServer()` rather than to the pipe — see
[Configuration](configuration.md) — so one application can serve two ports with different limits.

## The four rpc shapes

```ts
@GrpcController({service: "vault.VaultService"})
export class VaultController {
  @Inject() vault: VaultService;

  /** unary — one request, one response */
  @Unary()
  async stats(@GrpcMessage() request: StatsRequest): Promise<StatsReply> {
    return this.vault.stats();
  }

  /** client streaming — an AsyncIterable, so a large upload is never held in memory */
  @ClientStream()
  async upload(@GrpcMessages() chunks: AsyncIterable<Chunk>): Promise<UploadReply> {
    let size = 0;
    for await (const chunk of chunks) {
      size += await this.vault.append(chunk.data);
    }
    return {id: this.vault.lastId(), size};
  }

  /** server streaming — return an AsyncIterable and the binder writes it item by item */
  @ServerStream()
  async *download(@GrpcMessage() request: DownloadRequest): AsyncIterable<Chunk> {
    for await (const data of this.vault.read(request.id)) {
      yield {data};
    }
  }

  /** bidirectional — take the call for trailers, cancellation or manual flow control */
  @BidiStream()
  sync(@GrpcCall() call: ServerDuplexStream<Change, Change>): void {
    call.on("data", async (change: Change) => {
      await this.vault.apply(change);
      call.write(change);
    });
    call.on("end", () => call.end());
  }
}
```

A throw mid-iteration keeps the items already written and then sets the status, which is what a gRPC
client expects from a stream.

## Dependency injection

| Declared in | Lifetime | Typical use |
|---|---|---|
| `@RootModule({shared_providers})` | one per process | database pool, configuration |
| `@GrpcController({providers})` | one per **call** | request-scoped helpers |
| `@Inject()` in the controller | follows the above | anything you need |

`IAfterConstruct` runs per call, which is where per-call state derived from metadata belongs:

```ts
@GrpcController({service: "vault.VaultService"})
export class VaultController implements IAfterConstruct {
  @Inject() metadata: Metadata;

  private requestId: string;

  afterConstruct(): void {
    this.requestId = this.metadata.get("x-request-id")[0]?.toString() ?? randomUUID();
  }
}
```

## Parameters

| Decorator | Injects | Available on |
|---|---|---|
| `@GrpcMessage()` | the decoded request message | unary, server-stream |
| `@GrpcMessages()` | `AsyncIterable<Request>` | client-stream, bidi |
| `@GrpcMetadata()` | the `Metadata` object | all |
| `@GrpcMetadataValue(name)` | `string \| Buffer \| undefined` | all |
| `@GrpcCall()` | the grpc-js call | all |
| `@GrpcMethod()` | the resolved rpc | all |
| `@GrpcDeadline()` | an `AbortSignal` | all |

A parameter **without** a decorator resolves by its declared type, so a service is injected by
writing `logger: Logger`.

## Errors

Throw `GrpcError` for anything the caller should act on. Anything else is a bug, and the client sees
`UNKNOWN` with the message replaced:

```ts
if (file === null) {
  throw new GrpcError(status.NOT_FOUND, `no file with id ${request.id}`);
}
```

| You do | Client receives |
|---|---|
| `throw new GrpcError(status.NOT_FOUND, "msg")` | `NOT_FOUND`, message intact |
| `throw new Error("db refused 10.0.0.4")` | `UNKNOWN`, message **replaced** (`errorMasking: "status"`) |
| same, `errorMasking: "message"` | `UNKNOWN`, message kept |
| same, `errorMasking: "full"` | `UNKNOWN`, message kept, stack as details |

The default masking exists so an uncaught exception cannot hand a caller a stack trace or an internal
hostname.

## Interceptors

```ts
import {GrpcInterceptor} from "@typeix/resty-grpc";

export const timing: GrpcInterceptor = async (context, next) => {
  const started = Date.now();
  try {
    return await next();
  } finally {
    logger.debug(`${context.path} took ${Date.now() - started}ms`);
  }
};
```

Per controller, or application wide through the pipe — application wide first, then the controller's,
the same order resty uses for an http request:

```ts
@GrpcController({service: "vault.VaultService", interceptors: [timing]})
export class VaultController {}

await pipeGrpc(grpcServer(), Application, {interceptors: [audit]});
```

An interceptor runs **before** the controller is built, so a refusal costs nothing. Throw to refuse,
return a value to replace the reply.

## Security

Rules come from `@typeix/resty-security`; this package adapts them to gRPC — metadata instead of
headers, a status instead of an http code:

```ts
@GrpcController({
  service: "vault.VaultService",
  interceptors: [guard("inGrant('ADMIN')")]
})
export class VaultController {}
```

| Rule symbol | gRPC value |
|---|---|
| `path` | the rpc path, `/vault.VaultService/Stats` |
| `method` | always `"POST"` |
| `header('x-tenant')` | the metadata entry, case-insensitive |
| `identity.*`, `inGrant`, `may` | from the authenticator |

| Caller | Status |
|---|---|
| anonymous, denied | `UNAUTHENTICATED` (16) |
| identified, denied | `PERMISSION_DENIED` (7) |

A malformed rule fails when the module **loads**, with the same `unknown rule function …` an HTTP
rule produces.

## Deadlines and cancellation

`@GrpcDeadline()` fires on **either** event:

```ts
@Unary()
async report(@GrpcDeadline() signal: AbortSignal, @GrpcMessage() request: ReportRequest): Promise<ReportReply> {
  for (const shard of request.shards) {
    if (signal.aborted) {
      throw new GrpcError(status.CANCELLED, "client gave up");
    }
    await this.vault.scan(shard);
  }
  return this.vault.summary();
}
```

Cancellation is an event grpc-js emits; a deadline is a timestamp the **server** has to watch, so
this package sets a timer for it. Without that timer a handler keeps working after the client has
given up — the client sees `DEADLINE_EXCEEDED` while the server burns the work anyway.

## Operations

Health is on by default and speaks real protobuf, so any standard client calls it:

```bash
grpcurl -plaintext -d '{"service":""}' localhost:50051 grpc.health.v1.Health/Check
# { "status": "SERVING" }
```

```ts
process.on("SIGTERM", async () => {
  health?.setStatus("NOT_SERVING");      // probes stop sending traffic
  await shutdownGrpc(grpc, {timeoutMs: 10_000});
});
```

Reflection, with `reflection: true`, so no stubs are needed:

```bash
grpcurl -plaintext localhost:50051 list
```

!!! note "Health is not listed by reflection"

    `ReflectionService` indexes the application's package definition. Health is registered from its
    own proto, so `grpcurl list` shows your services but not `grpc.health.v1.Health`. A probe calls
    it by name, which does not need discovery.

## Boot errors

| Trigger | Message |
|---|---|
| no proto matched | `@GrpcConfiguration: protoPath matched no files: ["proto/*.proto"]` |
| unknown service | `@GrpcController: service "vault.Vault" is not in the loaded protos; available: vault.VaultService` |
| unknown rpc | `@Unary() stat on vault.VaultService: no rpc "stat"; available: Stats, Upload` |
| shape mismatch | `@ServerStream() stats: rpc Stats is unary, handler declared server-stream` |
| duplicate service | `service "vault.VaultService" is claimed by VaultController and BackupController` |
| unimplemented rpc | `vault.VaultService.Purge has no handler; implement it, or set partialServices: true` |
| TLS without material | `@GrpcConfiguration: credentials mode "tls" needs key and cert` |
| transport option on a plain `Server` | `grpc.max_receive_message_length must be passed to the Server constructor` |

## Loader defaults

`longs: String` is the one that surprises people: `int64` arrives as a **string**, because a `Long`
object serializes to `{low, high, unsigned}` in JSON. `keepCase: true` keeps the proto field names —
switching it later renames every field, so decide once.

## Next

- [Package reference](../../packages/resty-grpc.md) — every export
- [Rules](../security/rules.md) — what a rule can express
- [resty-security](../../packages/resty-security.md) — the authenticator behind `guard`
