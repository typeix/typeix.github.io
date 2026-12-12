---
template: main.html
title: WebSocket usage
description: >-
  Using @typeix/resty-ws: raw WebSocket controllers on the resty server, the connection lifecycle, one
  controller per connection, the arguments a handler receives, and the heart-beat loop.
---
# WebSocket usage

A raw WebSocket connection is a long-lived socket, and `@typeix/resty-ws` puts a controller on the end
of it. The unit of work is an **event**, the unit of isolation is a **connection**, and the protocol is
yours: it is a wrapper over [`ws`](https://www.npmjs.com/package/ws){:target="_blank"}, `ws` hands you
frames, and you decide what they mean.

That is the trade against [STOMP](../stomp/usage.md), which speaks a standard protocol a broker can
own, and against [Socket.IO](../socketio/usage.md), which adds namespaces, rooms and acknowledgements
at the cost of a required client library.

```ts
import {Inject} from "@typeix/resty";
import {Arg, Subscribe, WebSocket, WebSocketController} from "@typeix/resty-ws";

@WebSocketController({socketOptions: {path: "/ws"}})
class ChatController {
  @Inject() private readonly socket: WebSocket;

  @Subscribe("message")
  onMessage(@Arg() data: Buffer): void {
    this.socket.send(data.toString().toUpperCase());
  }
}
```

## Wiring

```ts
import {createServer} from "http";
import {RootModule, pipeServer} from "@typeix/resty";
import {pipeWebSocket} from "@typeix/resty-ws";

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

`pipeWebSocket` must run **after** `pipeServer`: it reads the module injector `pipeServer` stored on the
root module class, and says so when it is not there:

```text
Rest application server must be initialized, please use await pipeServer(server, Application) first
```

| `pipeWebSocket` does | Why it matters |
|---|---|
| scans the module graph for `@WebSocketController` | the mounts come from metadata, not a hand kept list |
| creates one `WebSocketServer` per controller | each carries its own `socketOptions` |
| builds a **child injector per connection** | `@Inject()`, `IAfterConstruct` and `Logger` behave per connection |
| publishes the socket and the request on it | `@Inject() socket: WebSocket` and `IncomingMessage` both work |
| starts a heart-beat loop | a half-open connection is terminated rather than kept forever |
| destroys the injector on `close` | nothing per connection outlives the connection |

## The connection lifecycle

```text
  HTTP upgrade on the controller's path
          │
          ▼
    "connection"  ──▶ a child injector, with the socket and the request published on it
          │             the controller instance is built here, once per connection
          ▼
    ┌── "message"  ──▶ the @Subscribe("message") method, its arguments resolved from the injector
    ├── "open"     ──▶ @Subscribe("open")
    ├── "pong"     ──▶ marks the socket alive; the liveness mark is not yours to write
    ├── "error"    ──▶ logged through the framework logger
    │
    ├── the heart-beat loop, every hartBeatTimeout ms
    │     ├─ alive?  ──▶ mark dead, send a ping carrying the handshake key
    │     └─ dead?   ──▶ terminate
    │
    ▼
    "close"  ──▶ listeners removed, the child injector destroyed
```

For each connection typeix creates a new controller instance, isolated from every other one, and
destroys it and its resources when the socket closes. That is what makes `IAfterConstruct`, `@Inject()`
and `Logger` behave per connection rather than per application.

Two listeners are registered for you. `error` is always logged, and `pong` always marks the socket
alive — writing `@Subscribe("pong")` **adds** a listener, it does not replace the liveness mark.

## Controller options

| option | meaning |
|---|---|
| `socketOptions` | forwarded to the `ws` server — see the table below |
| `providers` | built per connection, in the child injector next to the socket |

Both are optional. `providers` is the per-connection half of dependency injection: a service listed
there is constructed for this socket only.

```ts
import {IAfterConstruct, Inject, Logger} from "@typeix/resty";
import {IncomingMessage} from "http";

@WebSocketController({
  providers: [PresenceTracker],
  socketOptions: {path: "/ws", maxPayload: 1024 * 1024}
})
class ChatController implements IAfterConstruct {
  @Inject() private readonly socket: WebSocket;
  @Inject() private readonly request: IncomingMessage;
  @Inject() private readonly logger: Logger;

  afterConstruct(): void {
    this.logger.info({headers: this.request.headers}, "connected");
  }
}
```

| `socketOptions` | default | meaning |
|---|---|---|
| `path` | every path | accept only connections matching this path |
| `maxPayload` | 100 MiB | the largest incoming message, in bytes |
| `perMessageDeflate` | off | enable or configure permessage-deflate |
| `clientTracking` | on | track clients, which is what the heart-beat loop walks |
| `backlog` | — | the queue of pending connections, only used when `ws` owns the http server |
| `skipUTF8Validation` | `false` | skip UTF-8 validation; only for fully trusted clients |

`path` is the option that matters most. A `WebSocketServer` attached to an existing `http.Server` with
no path would claim **every** upgrade, and two controllers cannot share one.

## Parameters

| decorator | delivers |
|---|---|
| `@Args()` | every argument of the event, as an array |
| `@Arg()` | the first argument **whose constructor matches the parameter's type** |
| nothing | resolved from the injector, by declared type |

```ts
@Subscribe("message")
onMessage(
  @Inject() private readonly presence: Presence,
  @Arg() buffer: Buffer,
  @Arg() isBinary: boolean
): void {
  this.socket.send(String(buffer));
}
```

`@Arg()` matches on `constructor`, so it finds the first argument of that type. A parameter with no
decorator and no matching event argument is an injector lookup, which is why an `@Inject()`ed service
works as a parameter.

!!! warning "A handler's return value is sent for you — conditionally"

    Returning a `Buffer` sends it as binary; returning an object sends `JSON.stringify(result)`.
    Returning anything else — a string, `undefined`, `null` — sends **nothing**. A handler that returns
    a string and expects it on the wire has to call `socket.send` itself.

## Application options

`@WebSocketConfiguration` declares the transport on the root module; `pipeWebSocket(server, Class,
config)` merges an explicit object over it, per key. The full reference — what the heart-beat loop
actually does, why there is no way to switch it off, and where the `ws` socket options belong — is in
[Configuration](configuration.md).

```ts
@WebSocketConfiguration({hartBeatTimeout: 15000, useSyncInjector: true})
@RootModule({shared_providers: [], controllers: [ChatController]})
class Application {}

await pipeServer(server, Application);
await pipeWebSocket(server, Application);
```

The decorator goes on the class passed to **both** `pipeServer` and `pipeWebSocket`. On a feature module it
does nothing, because `pipeWebSocket` only reads the root module.

| option | default | meaning |
|---|---|---|
| `hartBeatTimeout` | `30000` | how often the ping loop runs, in milliseconds |
| `useSyncInjector` | the async injector | use the synchronous injector for every connection |

The name carries the `WebSocket` prefix because `@typeix/resty-socket-io` exports a `pipeWebSocket` of its
own, and the two configurations are not interchangeable.

!!! warning "The option is spelled `hartBeatTimeout`"

    Missing the `e`. It is the shipped name in both `@typeix/resty-ws` and `@typeix/resty-socket-io`, so
    `heartBeatTimeout` is silently ignored — TypeScript rejects the unknown key, and JavaScript just
    falls back to 30 seconds.

## The heart-beat loop

Every `hartBeatTimeout` milliseconds the loop walks the connected sockets:

```ts
socket.ping(JSON.stringify({
  "sec-websocket-key": request.headers["sec-websocket-key"],
  "time": Date.now()
}));
```

The key is the one from the handshake, stored on the socket when the connection was accepted, so a
client that recognises its own can answer with it. A socket that did not answer the previous ping is
terminated — which is what a half-open TCP connection needs, since the operating system will not report
it for minutes.

The loop is cleared and the sockets terminated when the http server closes, so a graceful shutdown does
not leave a client hanging.

## What it decides for you

| decision | default | change it with |
|---|---|---|
| a controller's lifetime | per connection | not configurable — it is the connection scope |
| the upgrade path | every path | `socketOptions.path` |
| a handler's return value | a `Buffer` or an object is sent | send it yourself for anything else |
| a dead connection | terminated after one missed pong | `hartBeatTimeout` |
| the injector | async | `useSyncInjector` |

!!! warning "The guard chain does not cover a WebSocket message"

    A websocket connection builds its own injector and does **not** pass through `createRouteHandler`,
    so `@typeix/resty-security` never evaluates a rule for an individual message. The **handshake** is an
    ordinary http request, which is where a rule can apply — see
    [Protecting every endpoint](../security/protecting-endpoints.md#websockets). For anything inside the
    session, authenticate in `afterConstruct` from `this.request.headers`; the handshake is already
    complete by then, so `socket.close()` is the refusal.

## Boot errors

| mistake | what happens |
|---|---|
| `pipeWebSocket` before `pipeServer` | throws immediately, with the message above |
| two controllers on one `path` | the second `WebSocketServer` throws from `ws` |
| a message over `maxPayload` | `ws` closes the socket with `WS_ERR_UNSUPPORTED_MESSAGE_LENGTH` |
| a client that never answers a ping | terminated at the next heart-beat |

## Next

- [Quick start](quick-start.md) — the first connection, step by step
- [Socket Events](events.md) — every event, and the arguments each one carries
- [Testing](testing.md) — an integration test against a real socket
- [Configuration](configuration.md) — the heart-beat loop and the two options
- [Package reference](../../packages/resty-ws.md) — every export
- [Socket.IO](../socketio/usage.md) — the same shape with namespaces, rooms and acks
- [STOMP](../stomp/usage.md) — a standard protocol, and a broker that can own fan-out