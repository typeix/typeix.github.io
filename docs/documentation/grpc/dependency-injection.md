---
template: main.html
title: Dependency injection
description: >-
  Lifetimes in resty-grpc: an injector per call rather than per connection, shared providers versus
  controller providers, IAfterConstruct, and every parameter decorator.
---
# Dependency injection

A controller is built by the injector, and the **unit of isolation is the call**. That is the one
place this differs from the WebSocket and STOMP transports: gRPC multiplexes thousands of calls over
a single socket, so per-connection state would be shared between unrelated callers.

## Lifetimes

| Declared in | Lifetime | Typical use |
|---|---|---|
| `@RootModule({shared_providers})` | one per process | database pool, configuration, cache client |
| `@GrpcController({providers})` | one per **call** | a request-scoped helper, an upload session |
| `@Inject()` in the controller | follows the above | anything you need |

```ts
@GrpcController({
  service: "vault.VaultService",
  providers: [UploadSession]          // fresh for every call
})
export class VaultController {
  @Inject() session: UploadSession;   // safe to mutate: only this call sees it
  @Inject() pool: DatabasePool;       // the singleton from shared_providers
}
```

The injector is a child of the module's own, so an imported module's providers are reachable — the
same graph REST uses. It is destroyed when the call ends, however it ends: a reply, a throw, a
client cancellation, or a stream finishing.

## `IAfterConstruct`

Runs once per call, after the controller is built and before the handler. It is where per-call state
derived from metadata belongs:

```ts
@GrpcController({service: "vault.VaultService"})
export class VaultController implements IAfterConstruct {
  @Inject() metadata: Metadata;
  @Inject() logger: Logger;

  private requestId: string;

  afterConstruct(): void {
    this.requestId = this.metadata.get("x-request-id")[0]?.toString() ?? randomUUID();
  }

  @Unary()
  async stats(@GrpcMessage() request: StatsRequest): Promise<StatsReply> {
    this.logger.debug(`${this.requestId} stats`);
    return this.vault.stats();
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
| `@GrpcMethod()` | the resolved rpc (`path`, stream pair) | all |
| `@GrpcDeadline()` | an `AbortSignal` | all |

A parameter **without** a decorator resolves by its declared type, so a service is injected by
writing `logger: Logger`. That is how resty resolves an http handler too.

`@GrpcMetadataValue` answers `undefined` when the client did not send the entry, rather than failing
the call — a missing optional header is not an error:

```ts
@Unary()
async sayHello(
  @GrpcMessage() request: HelloRequest,
  @GrpcMetadata() metadata: Metadata,
  @GrpcMetadataValue("authorization") authorization: string | undefined,
  @GrpcMetadataValue("x-tenant") tenant: string | undefined
): Promise<HelloReply> {
  metadata.get("user-agent");
  return this.greeting.for(request.name, {tenant});
}
```

## The controller's own providers

Per-call providers are built by the same injector, so they can have constructor dependencies of their
own, resolved from the module graph:

```ts
@Injectable()
class UploadSession {
  constructor(@Inject() pool: DatabasePool) {
    this.connection = pool.acquire();
  }
}
```

## What not to do

| Trap | Why |
|---|---|
| storing request state on a `shared_provider` | it is a singleton; two concurrent calls would overwrite each other |
| expecting a controller field to survive between calls | the instance is per call, so the field is new every time |
| a per-call provider holding a transaction open past the reply | the injector is destroyed, but the transaction is yours to commit |
| `@Inject()` on a streaming handler's stream | use `@GrpcMessages()`; the injector does not expose it as a service |

## Next

- [RPC shapes](rpc-shapes.md) — the lifetime a streaming handler runs under
- [Interceptors](interceptors.md) — code that runs before the controller is built
- [Testing](testing.md) — proving two concurrent calls are isolated
