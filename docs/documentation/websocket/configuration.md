---
template: main.html
title: WebSocket configuration
description: >-
  What @WebSocketConfiguration declares on the root module for @typeix/resty-ws, what pipeWebSocket
  overrides, the heart-beat loop and the two options this transport has.
---
# WebSocket configuration

`@WebSocketConfiguration` declares the transport on the root module.
`pipeWebSocket(server, Class, config)` may override it with an explicit object, merged **per key**.

```ts
@WebSocketConfiguration({hartBeatTimeout: 15000, useSyncInjector: true})
@RootModule({shared_providers: [], controllers: [ChatController]})
class Application {}

await pipeServer(server, Application);
await pipeWebSocket(server, Application);
```

The decorator belongs on the class passed to **both** `pipeServer` and `pipeWebSocket`. Applying it to a
feature module has no effect, because `pipeWebSocket` only reads the root module.

## Every option

This transport has two, and both are scalars:

| option | default | meaning |
|---|---|---|
| `hartBeatTimeout` | `30000` | milliseconds between heart-beat ticks |
| `useSyncInjector` | the async injector | build every connection injector synchronously |

!!! warning "The option is spelled `hartBeatTimeout`"

    Missing the `e`, and that is the shipped name — in `@typeix/resty-ws` and in
    `@typeix/resty-socket-io` alike. `heartBeatTimeout` is silently ignored: TypeScript rejects the
    unknown key on an object literal, and in plain JavaScript the spread simply never sets it, so the
    heart-beat falls back to 30 seconds with no error anywhere.

### What the heart-beat actually does

Every `hartBeatTimeout` milliseconds the server walks its clients:

1. a client that did not answer the **previous** tick is terminated;
2. the flag is cleared, so the next tick will judge it again;
3. a `ping` frame is sent carrying `sec-websocket-key` and the current time.

A client answers with a `pong`, which sets the flag again. So the timeout is not "how long to wait for
a connection" — it is the length of one judgement window. A client that connects and never answers is
terminated at the **second** tick, not the first: the first tick is what gives it the chance.

There is no way to switch it off: the interval is always created. Setting it very low turns the loop
into a busy timer rather than disabling it, which is why the decorator refuses a value that is not a
positive integer.

### `useSyncInjector`

Each connection builds its own injector, and that is what makes `@Inject()` work inside a controller.
The synchronous variant resolves providers without a tick, which is measurably cheaper on a chatty
protocol — at the cost of refusing a provider whose construction is asynchronous. Leave it alone
unless a profile says otherwise.

## Overriding at boot

```ts
await pipeWebSocket(server, Application, {hartBeatTimeout: 5000});
```

The explicit object wins on every key it sets. Both options are scalars, so there is nothing to merge
deeper, and one key the argument does not set keeps the declared value:

```ts
/** the declared useSyncInjector survives */
await pipeWebSocket(server, Application, {hartBeatTimeout: 5000});
```

That is what makes a test with a short heart-beat possible without touching the class.

## What is refused, and when

`@WebSocketConfiguration` validates the shape TypeScript cannot see and throws **at class definition
time**:

| mistake | error |
|---|---|
| not an object | `@WebSocketConfiguration: configuration must be an object` |
| a heart-beat that is not a positive integer | `… hartBeatTimeout must be a positive integer in milliseconds, received 0` |
| a `useSyncInjector` that is not a boolean | `… useSyncInjector must be a boolean, received "yes"` |

Because the check runs on the decorator, a mistake is a start-up failure rather than a silent
fallback to the default.

!!! note "The configuration is copied"

    The decorator stores a copy of the object it was given, so mutating the literal afterwards cannot
    change what `pipeWebSocket` reads at boot.

## Where the socket options go

The application configuration is **not** where `@typeix/resty-ws` takes its `ws` options. The
`WebSocketServer` is built from the controller alone:

```ts
new WebSocketServer({...controller.metadata.socketOptions, server: httpServer});
```

So `path`, `maxPayload`, `perMessageDeflate` and the rest belong on
[`@WebSocketController`](usage.md), one per controller, and `@WebSocketConfiguration` carries only the
two options above. `server` is always supplied by the pipe and cannot be overridden.

That is the one asymmetry with [Socket.IO](../socketio/configuration.md), whose application
configuration does accept a `socketOptions` object as a default every controller inherits.

## Reading it back

```ts
import {webSocketConfigurationOf, mergeWebSocketConfiguration} from "@typeix/resty-ws";

const declared = webSocketConfigurationOf(Application);       // undefined when no decorator
const effective = mergeWebSocketConfiguration(declared, {hartBeatTimeout: 5000});
```

`mergeWebSocketConfiguration` is the same function `pipeWebSocket` calls, so a spec can compute the
effective configuration without booting.

## Next

- [Usage](usage.md) — the lifecycle, the controller and the events
- [Quick start](quick-start.md) — the first connection, step by step
- [Socket Events](events.md) — every event, and the arguments each one carries
- [`@typeix/resty-ws`](../../packages/resty-ws.md) — the API reference