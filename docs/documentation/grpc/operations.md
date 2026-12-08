---
template: main.html
title: gRPC operations
description: >-
  Running resty-grpc: the health service and its Watch stream, server reflection, graceful shutdown,
  deadlines, and cancellation — plus the signals a handler can observe.
---
# Operations

Four things a deployed gRPC service needs: a probe, a way to be discovered, a way to stop without
dropping calls, and respect for the deadlines a caller sets.

## Health

On by default. It speaks real protobuf from the `grpc.health.v1.Health` definition shipped with this
package, so any standard client can call it:

```bash
grpcurl -plaintext -d '{"service":""}' localhost:50051 grpc.health.v1.Health/Check
# { "status": "SERVING" }
```

An empty `service` is the whole server; a name checks one service, and an unknown name answers
`NOT_FOUND` rather than an empty status.

### Reporting a drain

`pipeGrpc` returns a handle, which is what a rolling deploy needs:

```ts
const {port, health} = await pipeGrpc(server, Application);

process.on("SIGTERM", async () => {
  health?.setStatus("NOT_SERVING");      // probes stop sending traffic
  await shutdownGrpc(server, {timeoutMs: 10_000});
});
```

`Watch` follows `setStatus`, so a client can wait for readiness instead of polling:

```ts
const call = client.Watch({service: ""});
call.on("data", reply => console.log(reply.status));   // SERVING, then NOT_SERVING
```

!!! note "Health is not listed by reflection"

    `ReflectionService` indexes the application's package definition. Health is registered from its
    own proto, so `grpcurl list` shows your services but not `grpc.health.v1.Health`. A probe calls it
    by name, which does not need discovery.

## Reflection

With `reflection: true`, a client discovers the schema without stubs:

```bash
grpcurl -plaintext localhost:50051 list
grpcurl -plaintext localhost:50051 describe vault.VaultService
```

It is served by `@grpc/reflection`, an **optional** dependency. Asking for it without the package
installed is a boot error naming it, not a module-not-found stack. Both schema versions
(`v1` and `v1alpha`) are registered.

Reflection is convenient in development and harmless in production only if the caller can reach the
port — an exposed reflection endpoint tells a stranger your entire API surface. Behind an
authenticating proxy it is fine; on a public port, turn it off.

## Graceful shutdown

```ts
await shutdownGrpc(server, {timeoutMs: 10_000});
```

`tryShutdown` stops accepting and waits for in-flight calls; after `timeoutMs` it forces. Without the
timeout a stuck stream would keep the process alive forever, which is why the promise always resolves.

Order matters in a deploy:

```ts
process.on("SIGTERM", async () => {
  health?.setStatus("NOT_SERVING");       // 1. stop new traffic
  await shutdownGrpc(grpc, {timeoutMs: 15_000});   // 2. drain
  await new Promise<void>(resolve => http.close(() => resolve()));   // 3. close REST
});
```

Reporting `NOT_SERVING` **before** draining is what lets the load balancer remove the pod while calls
are still finishing.

## Deadlines

A client sets a deadline; gRPC turns it into a `grpc-timeout` header. `@GrpcDeadline()` exposes it as
an `AbortSignal`:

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

The signal fires on **either** event — cancellation or the deadline passing. Both halves matter:
cancellation is an event grpc-js emits, while a deadline is a timestamp the **server** has to watch,
so this package sets a timer for it. Without that timer the client sees `DEADLINE_EXCEEDED` while the
handler keeps working for nobody.

Prefer passing the signal down over polling it — a database query or an outbound request accepts one,
and then the work actually stops:

```ts
await this.vault.scan(shard, {signal});
```

## Cancellation in a stream

A server stream that checks the signal stops writing when the client goes away:

```ts
@ServerStream()
async *download(@GrpcMessage() request: DownloadRequest): AsyncIterable<Chunk> {
  for await (const chunk of this.vault.read(request.id, {signal})) {
    yield chunk;
  }
}
```

Without that check the generator keeps producing until it finishes, and every write goes to a dead
connection.

## Observability

| Signal | How |
|---|---|
| call count, latency | an `GrpcInterceptor` timing `context.path` |
| failed calls by status | the same interceptor, on the thrown value |
| saturation | `maxConcurrentCallsPerConnection`, or an interceptor counting in-flight calls |
| readiness | the health service |
| what the API contains | reflection, in development |

An interceptor is the cheapest place for the first two:

```ts
export const metrics: GrpcInterceptor = async (context, next) => {
  const started = Date.now();
  try {
    const value = await next();
    counters.success.inc({rpc: context.path, ms: Date.now() - started});
    return value;
  } catch (error) {
    counters.failure.inc({rpc: context.path, code: (error as any)?.code ?? -1});
    throw error;
  }
};
```

## Next

- [Configuration](configuration.md) — `health`, `reflection` and the keepalive options
- [Errors](errors.md) — the status a cancelled or expired call produces
- [Testing](testing.md) — asserting a cancellation actually stops the work
