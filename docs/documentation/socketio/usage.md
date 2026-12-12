---
template: main.html
title: Socket.IO usage
description: >-
  Using @typeix/resty-socket-io: Socket.IO controllers on the resty server, namespaces, middleware, one
  controller per connection, and the arguments a handler receives.
---
# Socket.IO usage

A Socket.IO connection is a long-lived session, and `@typeix/resty-socket-io` puts a controller on the
end of it. The unit of work is an **event**, the unit of isolation is a **connection**, and the
protocol is Socket.IO's: namespaces, rooms, acknowledgements, automatic reconnection and fallback to
long polling.

What that costs is a required client library on both ends. When both ends are yours and plain frames
are enough, [`@typeix/resty-ws`](../websocket/usage.md) is the lighter choice; when the messages must
outlive the process, [STOMP](../stomp/usage.md) can hand fan-out to a broker.

```ts
import {Inject} from "@typeix/resty";
import {Args, Socket, SocketIOController, Subscribe} from "@typeix/resty-socket-io";

@SocketIOController()
class ChatController {
  @Inject() private readonly socket: Socket;

  @Subscribe("message")
  onMessage(@Args() payload: Array<any>): void {
    this.socket.emit("message", payload);
  }
}
```

## Wiring

```ts
import {createServer} from "http";
import {RootModule, pipeServer} from "@typeix/resty";
import {pipeWebSocket} from "@typeix/resty-socket-io";

@RootModule({shared_providers: [], controllers: [ChatController]})
class Application {}

async function bootstrap() {
  const server = createServer();
  await pipeServer(server, Application);
  await pipeWebSocket(server, Application);
  server.listen(3000);
}

bootstrap();
```

`pipeWebSocket` must run **after** `pipeServer`: it reads the module injector stored on the root module
class, and says so when it is not there:

```text
Rest application server must be initialized, please use await pipeServer(server, Application) first
```

| `pipeWebSocket` does | Why it matters |
|---|---|
| scans the module graph for `@SocketIOController` | the mounts come from metadata, not a hand kept list |
| groups the events by namespace | one `connection` listener per namespace, each with only its own events |
| installs the declared middleware | before a connection is accepted, so a refusal costs nothing |
| builds a **child injector per connection** | `@Inject()`, `IAfterConstruct` and `Logger` behave per connection |
| publishes the socket and the request on it | `@Inject() socket: Socket` and `IncomingMessage` both work |
| starts a heart-beat loop | a dead client is disconnected rather than tracked forever |
| destroys the injector on `disconnect` | nothing per connection outlives the connection |

## The connection lifecycle

```text
  Socket.IO handshake on the namespace
          │
          ▼
    middleware chain  ──▶ every @SocketIOController's middlewares, in scan order
          │                 each resolved from a child injector, next() to continue
          ▼
    "connection"  ──▶ a child injector, with the socket and the request published on it
          │             the controller instance is built here, once per connection
          ▼
    ┌── the events of this namespace ──▶ the @Subscribe(name, namespace) methods
    │
    ├── the heart-beat loop, every hartBeatTimeout ms
    │     ├─ alive?  ──▶ mark dead, emit "ping" carrying the socket id
    │     └─ dead?   ──▶ disconnect(true)
    │
    ▼
    "disconnect"  ──▶ listeners removed, the child injector destroyed
```

The difference from [`resty-ws`](../websocket/usage.md) that matters is **middleware**: it runs before a
connection is accepted, so a middleware that calls `next(new Error(...))` refuses it and the controller
is never built. That is the authorisation seam Socket.IO gives you and raw `ws` does not.

## Controller options

| option | meaning |
|---|---|
| `socketOptions` | forwarded to the Socket.IO `Server` — `path`, `cors`, `pingTimeout`, `maxHttpBufferSize`, and the rest of `ServerOptions` |
| `providers` | built per connection, in the child injector next to the socket |
| `middlewares` | classes implementing `Middleware`, installed before a connection is accepted |

```ts
@SocketIOController({
  providers: [Presence],
  middlewares: [AuthMiddleware],
  socketOptions: {path: "/socket.io", cors: {origin: "*"}}
})
class ChatController {}
```

A controller's `socketOptions` are spread **over** the application's, so the two merge per key rather
than one replacing the other.

## Parameters

| decorator | delivers |
|---|---|
| `@Args()` | every argument of the event, as an array |
| `@Arg()` | the first argument **whose constructor matches the parameter's type**, falling back to the next unconsumed argument |
| nothing | resolved from the injector, by declared type |

```ts
@Subscribe("disconnect")
onDisconnect(@Arg() reason: unknown): void {
  this.logger.info(`client left: ${reason}`);
}
```

That fallback is the difference from [`resty-ws`](../websocket/usage.md), where `@Arg()` matches on type
alone and answers `undefined` when nothing matches. A `disconnect` reason is a string, and a string has
no constructor to match — so here it resolves positionally and there it does not.

!!! warning "A handler's return value is emitted on the same event"

    Returning a `Buffer` emits it as binary; returning an object emits `JSON.stringify(result)` — on the
    event the handler was **received from**, not on a new one. To answer a different event, emit it
    yourself.

## Namespaces and rooms

Events are grouped by namespace at boot, and each group gets its own `connection` listener on
`server.of(namespace)`, so one controller can serve several namespaces and an event declared for
`"/support"` never fires for a client on `"/"`. Rooms are Socket.IO's own mechanism and nothing here
tracks them.

[Namespaces and middleware](namespaces.md) covers both, and the middleware contract.

## Application options

`@SocketIOConfiguration` declares the transport on the root module; `pipeWebSocket(server, Class,
config)` merges an explicit object over it, and `socketOptions` merges **one key at a time**. The full
reference — the three level precedence, what the heart-beat loop does, and which socket options
socket.io actually declares — is in [Configuration](configuration.md).

```ts
@SocketIOConfiguration({
  hartBeatTimeout: 15000,
  socketOptions: {cors: {origin: "*"}, pingInterval: 10000}
})
@RootModule({shared_providers: [], controllers: [ChatController]})
class Application {}

await pipeServer(server, Application);
await pipeWebSocket(server, Application);
```

The decorator goes on the class passed to **both** `pipeServer` and `pipeWebSocket`. On a feature module it
does nothing, because `pipeWebSocket` only reads the root module.

| option | default | meaning |
|---|---|---|
| `socketOptions` | — | the same options, as the application default |
| `hartBeatTimeout` | `30000` | how often the heart-beat loop runs, in milliseconds |
| `useSyncInjector` | the async injector | use the synchronous injector for every connection |

Three levels declare socket options, and the narrowest wins per key:

| level | wins over |
|---|---|
| `@SocketIOController({socketOptions})` | the argument and the decorator |
| the third argument of `pipeWebSocket` | `@SocketIOConfiguration` |
| `@SocketIOConfiguration` | the socket.io defaults |

The name carries the `SocketIO` prefix because `@typeix/resty-ws` exports a `pipeWebSocket` of its own,
and the two configurations are not interchangeable.

!!! warning "The option is spelled `hartBeatTimeout`"

    Missing the `e`. It is the shipped name in both `@typeix/resty-socket-io` and `@typeix/resty-ws`, so
    `heartBeatTimeout` is silently ignored — TypeScript rejects the unknown key, and JavaScript just
    falls back to 30 seconds.

## The heart-beat loop

Every `hartBeatTimeout` milliseconds the loop fetches the connected sockets and emits a `ping` carrying
the socket id and the time. A socket that did not answer the previous round is disconnected with
`disconnect(true)`.

The loop is cleared and the sockets disconnected when the http server closes, so a graceful shutdown
does not leave a client hanging.

## What it decides for you

| decision | default | change it with |
|---|---|---|
| a controller's lifetime | per connection | not configurable — it is the connection scope |
| the namespace of an event | `"/"` | the second argument of `@Subscribe` |
| a handler's return value | emitted on the same event | emit it yourself for anything else |
| a dead client | disconnected after one missed round | `hartBeatTimeout` |
| the injector | async | `useSyncInjector` |

!!! warning "The guard chain does not cover a Socket.IO event"

    A connection builds its own injector and does **not** pass through `createRouteHandler`, so
    `@typeix/resty-security` never evaluates a rule for an individual event. The **handshake** is an
    ordinary http request, which is where a rule can apply — see
    [Protecting every endpoint](../security/protecting-endpoints.md#websockets). Inside the session, the
    check belongs in a middleware or in the handler.

## Boot errors

| mistake | what happens |
|---|---|
| `pipeWebSocket` before `pipeServer` | throws immediately, with the message above |
| a middleware calling `next(error)` | the connection is refused and the controller never built |
| two middlewares that both want to win | the scan order of the controllers decides, which you do not control |
| a client that never answers | disconnected at the next heart-beat |

## Next

- [Quick start](quick-start.md) — the first connection, step by step
- [Namespaces and middleware](namespaces.md) — the grouping rule, rooms and the middleware contract
- [Configuration](configuration.md) — the merge rules and the three level precedence
- [Package reference](../../packages/resty-socket-io.md) — every export
- [WebSocket](../websocket/usage.md) — the same shape over raw `ws`
- [STOMP](../stomp/usage.md) — a standard protocol, and a broker that can own fan-out