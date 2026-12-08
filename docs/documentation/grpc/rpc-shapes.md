---
template: main.html
title: RPC shapes
description: >-
  The four gRPC rpc shapes in resty-grpc: unary, client streaming, server streaming and
  bidirectional — the parameter, the return value, and what the binder does with each.
---
# RPC shapes

The proto decides the shape; the decorator declares it; a mismatch fails at boot. One controller can
hold all four.

```proto
service VaultService {
  rpc Stats    (StatsRequest)    returns (StatsReply);            // unary
  rpc Upload   (stream Chunk)    returns (UploadReply);           // client streaming
  rpc Download (DownloadRequest) returns (stream Chunk);          // server streaming
  rpc Sync     (stream Change)   returns (stream Change);         // bidirectional
}
```

| Shape | Decorator | Parameter | Return | Binder |
|---|---|---|---|---|
| unary | `@Unary()` | `@GrpcMessage()` | value or `Promise` | awaits, sends one reply |
| client stream | `@ClientStream()` | `@GrpcMessages()` | value or `Promise` | hands you the `AsyncIterable`, sends one reply |
| server stream | `@ServerStream()` | `@GrpcMessage()` | value, `Promise` or `AsyncIterable` | writes each item, ends after the last |
| bidirectional | `@BidiStream()` | `@GrpcCall()` | `void` | hands you the duplex call |

## Unary — one request, one response

```ts
@Unary()
async stats(@GrpcMessage() request: StatsRequest): Promise<StatsReply> {
  return this.vault.stats();
}
```

A thrown `GrpcError` sets its status; anything else becomes `UNKNOWN` with the message masked. A
handler that resolves answers `OK`.

## Client streaming — many requests, one response

```ts
@ClientStream()
async upload(@GrpcMessages() chunks: AsyncIterable<Chunk>): Promise<UploadReply> {
  let size = 0;
  for await (const chunk of chunks) {
    size += await this.vault.append(chunk.data);
  }
  return {id: this.vault.lastId(), size};
}
```

The stream is an `AsyncIterable`, not an array, so a large upload is never held in memory: messages
are decoded as they arrive and `for await` is the backpressure. A handler that stops iterating early
leaves the rest unread, which is a legal way to reject an oversized upload — throw and the client
sees the status.

## Server streaming — one request, many responses

```ts
@ServerStream()
async *download(@GrpcMessage() request: DownloadRequest): AsyncIterable<Chunk> {
  for await (const data of this.vault.read(request.id)) {
    yield {data};
  }
}
```

Returning an `AsyncIterable` writes it item by item; returning a plain value writes one item and
ends. A throw mid-iteration **keeps the items already written** and then sets the status, which is
what a gRPC client expects from a stream:

```ts
@ServerStream()
async *watch(@GrpcMessage() request: WatchRequest): AsyncIterable<Update> {
  for (const shard of request.shards) {
    yield await this.vault.readShard(shard);      // one Update per shard
    if (this.vault.failed()) {
      throw new GrpcError(status.ABORTED, "stopped half way");   // earlier items are already sent
    }
  }
}
```

## Bidirectional — many of each, interleaved

```ts
@BidiStream()
sync(@GrpcCall() call: ServerDuplexStream<Change, Change>): void {
  call.on("data", async (change: Change) => {
    await this.vault.apply(change);
    call.write(change);
  });
  call.on("end", () => call.end());
  call.on("error", error => this.logger.error({message: "sync failed", error: error.message}));
}
```

You own the call, which is the only way to use trailers, cancellation or manual flow control. The
per-call injector still exists and is destroyed when the handler returns, so `IAfterConstruct` and
`@Inject()` behave as everywhere else.

## Which to choose

| Need | Shape |
|---|---|
| a query or a small command | unary |
| an upload, a batch, an import | client streaming |
| a feed, a progress report, a watch | server streaming |
| a chat, a live sync, an interactive session | bidirectional |

A stream that is only ever one item per call should be unary — streaming adds framing, a longer
injector lifetime and a cancellation path for no benefit.

## Naming

An rpc named `SayHello` is matched by a handler named `sayHello`. Matching normalises case and
separators, so `say_hello` works too. A decorator argument overrides when the names differ:

```ts
@Unary("SayHello")
greet(@GrpcMessage() request: HelloRequest): HelloReply {
  return {message: `Hello, ${request.name}`};
}
```

When a proto has many rpcs and the decorators would be noise, `inferMethods: true` lets the
descriptor bind undecorated methods by name — see [Configuration](configuration.md#infermethods).

## Next

- [Errors](errors.md) — statuses, masking and what a client receives
- [Operations](operations.md) — deadlines and cancellation, which every shape has to respect
- [Dependency injection](dependency-injection.md) — the lifetime a streaming handler runs under
