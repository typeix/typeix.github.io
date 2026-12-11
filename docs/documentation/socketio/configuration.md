---
template: main.html
title: Socket.IO configuration
description: >-
  What @SocketIOConfiguration declares on the root module for @typeix/resty-socket-io, what
  pipeWebSocket overrides, the per key socketOptions merge and the three level precedence.
---
# Socket.IO configuration

`@SocketIOConfiguration` declares the transport on the root module.
`pipeWebSocket(server, Class, config)` may override it with an explicit object.

```ts
@SocketIOConfiguration({
  hartBeatTimeout: 15000,
  useSyncInjector: true,
  socketOptions: {
    path: "/socket.io",
    serveClient: false,
    connectTimeout: 30000
  }
})
@RootModule({shared_providers: [], controllers: [ChatController]})
class Application {}

await pipeServer(server, Application);
await pipeWebSocket(server, Application);
```

The decorator belongs on the class passed to **both** `pipeServer` and `pipeWebSocket`. Applying it to a
feature module has no effect, because `pipeWebSocket` only reads the root module.

## Every option

| option | default | meaning |
|---|---|---|
| `socketOptions` | `{}` | forwarded to the socket.io `Server`, as the application default |
| `hartBeatTimeout` | `30000` | milliseconds between heart-beat ticks |
| `useSyncInjector` | the async injector | build every connection injector synchronously |

!!! warning "The option is spelled `hartBeatTimeout`"

    Missing the `e`, and that is the shipped name — in `@typeix/resty-socket-io` and in
    `@typeix/resty-ws` alike. `heartBeatTimeout` is silently ignored: TypeScript rejects the unknown
    key on an object literal, and in plain JavaScript the spread simply never sets it, so the
    heart-beat falls back to 30 seconds with no error anywhere.

### `socketOptions`

The object is passed straight to socket.io, so the fields are socket.io's:

```ts
const server: Server = new Server(httpServer, {
  ...config?.socketOptions,
  ...controller.metadata?.socketOptions
});
```

The fields socket.io's own `ServerOptions` declares, with the defaults it documents:

| option | default | meaning |
|---|---|---|
| `path` | `/socket.io` | the path the engine.io endpoint listens on |
| `serveClient` | `true` | serve the client bundle from the server |
| `adapter` | the in-memory adapter | the adapter, swap it to share state across processes |
| `parser` | the default parser | the message parser |
| `connectTimeout` | `45000` | ms before a client with no namespace is closed |
| `connectionStateRecovery` | off | recover rooms and missed packets after a short disconnect |
| `cleanupEmptyChildNamespaces` | `false` | remove child namespaces with no sockets |

`ServerOptions` extends engine.io's own options too, so the transport level ones — `cors`,
`pingInterval`, `pingTimeout`, `maxHttpBufferSize`, `allowRequest` — are accepted as well. They are
engine.io's to document, and this package adds nothing to them.

### What the heart-beat does

Every `hartBeatTimeout` milliseconds the server walks its sockets:

1. a socket that did not answer the **previous** tick is disconnected with `disconnect(true)`;
2. the flag is cleared, so the next tick will judge it again;
3. a `ping` **event** is emitted carrying the socket id and the current time.

The answer is another event, and the client has to send it itself:

```js
socket.on("ping", () => socket.emit("pong", Date.now()));
```

!!! warning "A stock socket.io client will be disconnected"

    `ping` and `pong` here are ordinary socket.io **events**, not engine.io's protocol level
    ping/pong frames. Nothing answers them automatically — a client that does not implement the two
    lines above stops marking itself alive and is disconnected at the next tick. The package's own
    specs emit `"pong"` by hand for exactly this reason.

So `hartBeatTimeout` and socket.io's `pingInterval` are **not the same knob**: engine.io runs its own
transport heart-beat underneath, and this is a second, application level timer on top of it. Raising
`pingInterval` does not relax `hartBeatTimeout`, and vice versa.

A socket that connects and never answers is disconnected at the **second** tick, not the first: the
first tick is what gives it the chance. There is no way to switch the loop off — the interval is always
created — so set it to what your clients can actually answer within.

### `useSyncInjector`

Each connection builds its own injector, and that is what makes `@Inject()` work inside a controller.
The synchronous variant resolves providers without a tick, which is measurably cheaper on a chatty
protocol — at the cost of refusing a provider whose construction is asynchronous. Leave it alone
unless a profile says otherwise.

## Overriding at boot

```ts
/** keeps the declared cors, replaces pingInterval */
await pipeWebSocket(server, Application, {socketOptions: {pingInterval: 5000}});
```

The explicit object wins per key, and `socketOptions` merges **one level deeper** than the scalars:

| option | how an explicit object combines with the declared one |
|---|---|
| `hartBeatTimeout`, `useSyncInjector` | replaced |
| `socketOptions` | merged **per key**, so setting `pingTimeout` keeps the declared `path` |

Replacing `socketOptions` whole would make a second mount silently lose the transport settings the
root module declared, which is why it does not.

## The three levels, and who wins

Socket options can be declared in three places, and the narrowest wins per key:

| level | wins over |
|---|---|
| `@SocketIOController({socketOptions})` | the argument and the decorator |
| the third argument of `pipeWebSocket` | `@SocketIOConfiguration` |
| `@SocketIOConfiguration` | the socket.io defaults |

```ts
@SocketIOConfiguration({socketOptions: {path: "/decorated", pingInterval: 10000}})
@RootModule({shared_providers: [], controllers: [ScopedController]})
class Application {}

@SocketIOController({socketOptions: {path: "/scoped"}})
class ScopedController {}

/** the path in effect is /scoped; pingInterval stays 10000 */
await pipeWebSocket(server, Application, {socketOptions: {path: "/explicit"}});
```

The controller wins because it is the closest declaration to the thing it configures. Nothing is
merged across the two — the controller's object is spread last, so a key it sets replaces the one
below it entirely.

## What is refused, and when

`@SocketIOConfiguration` validates the shape TypeScript cannot see and throws **at class definition
time**:

| mistake | error |
|---|---|
| not an object | `@SocketIOConfiguration: configuration must be an object` |
| a heart-beat that is not a positive integer | `… hartBeatTimeout must be a positive integer in milliseconds, received 0` |
| a `useSyncInjector` that is not a boolean | `… useSyncInjector must be a boolean, received "yes"` |
| `socketOptions` that is an array | `… socketOptions must be a socket.io server options object` |

Because the check runs on the decorator, a mistake is a start-up failure rather than a silent fallback
to the default. The contents of `socketOptions` are **not** checked — socket.io validates those when it
builds the server, and a wrong key there is its error, not this package's.

!!! note "The configuration is copied"

    The decorator stores a copy of the object it was given, with `socketOptions` replaced by a fresh
    object, so adding or removing a top level key afterwards cannot change what `pipeWebSocket` reads
    at boot. The values inside `socketOptions` are shared.

## Reading it back

```ts
import {socketIOConfigurationOf, mergeSocketIOConfiguration} from "@typeix/resty-socket-io";

const declared = socketIOConfigurationOf(Application);       // undefined when no decorator
const effective = mergeSocketIOConfiguration(declared, {socketOptions: {pingInterval: 5000}});
```

`mergeSocketIOConfiguration` is the same function `pipeWebSocket` calls, so a spec can compute the
effective configuration without booting.

## Next

- [Usage](usage.md) — the lifecycle, the controller and the events
- [Quick start](quick-start.md) — the first connection, step by step
- [Namespaces and middleware](namespaces.md) — the grouping rule, rooms and the middleware contract
- [`@typeix/resty-socket-io`](../../packages/resty-socket-io.md) — the API reference