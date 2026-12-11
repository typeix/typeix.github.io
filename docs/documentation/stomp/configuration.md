---
template: main.html
title: STOMP configuration
description: >-
  Every @typeix/resty-stomp option: what @StompConfiguration declares, what pipeStomp overrides, the
  merge rules, the socket and queue limits, and relaying to ActiveMQ or RabbitMQ.
---
# STOMP configuration

`@StompConfiguration` declares the transport on the root module. `pipeStomp(server, Class, config)`
may override it with an explicit object, merged **per key**.

```ts
@StompConfiguration({
  path: "/ws",
  serverHeader: "acme-chat/1.4.0",
  heartbeat: [10000, 10000],
  maxFrameSize: 512 * 1024,
  maxQueueDepth: 5000,
  maxInFlight: 50,
  queueOverflow: "drop-oldest",
  topicPrefix: "/events",
  queuePrefix: "/jobs",
  socketOptions: {perMessageDeflate: false, maxPayload: 512 * 1024}
})
@RootModule({shared_providers: [], controllers: [ChatStompController]})
class Application {}
```

The decorator belongs on the class passed to **both** `pipeServer` and `pipeStomp`. Applying it to a
feature module has no effect, because `pipeStomp` only reads the root module.

## Every option

| option | default | meaning |
|---|---|---|
| `path` | `/stomp` | default WebSocket path; a controller may override it |
| `serverHeader` | `typeix-resty-stomp/<version>` | identification sent in `CONNECTED` |
| `heartbeat` | `0,0` (disabled) | the `cx,cy` pair offered, in milliseconds |
| `maxFrameSize` | 1 MiB | largest frame accepted, in bytes |
| `socketOptions` | — | forwarded to every `WebSocketServer` |
| `useSyncInjector` | the async one, like resty | use the synchronous injector |
| `relay` | — | forward to an external broker instead of routing in process |
| `topicPrefix` | `/topic` | destinations the hub treats as fan-out |
| `queuePrefix` | `/queue` | destinations the hub treats as a work queue |
| `maxQueueDepth` | `10000` | queued messages before a publish is refused or dropped |
| `maxInFlight` | `1000` | unacknowledged deliveries a subscriber may hold |
| `queueOverflow` | `"reject"` | `"reject"` or `"drop-oldest"` |

Everything here is an **application default**: a `@StompController` may override `path`,
`socketOptions`, `heartbeat` and `maxFrameSize` for itself.

### `socketOptions`

| option | meaning |
|---|---|
| `backlog` | length of the pending connection queue; only used when `ws` owns the http server |
| `clientTracking` | track connections, which is what a mount reports as `connections` |
| `maxPayload` | largest incoming WebSocket message, in bytes; a `ws` default of 100 MiB applies otherwise |
| `perMessageDeflate` | enable or configure permessage-deflate |
| `skipUTF8Validation` | skip UTF-8 validation, only for fully trusted clients |
| `path` | **ignored** — routing comes from the controller `path`, because this package owns the upgrade |

### The three limits, and which one bites first

They bound different things, and a load test usually hits the smallest:

| limit | bounds | when it fires |
|---|---|---|
| `maxFrameSize` | one frame, including everything buffered while it is reassembled | a client sends a frame too large — or one that never terminates |
| `maxPayload` | one WebSocket **message** | the transport level, before STOMP sees a byte |
| `maxQueueDepth` | the whole queue | a publisher is faster than its subscribers |

`maxFrameSize` is the one people underrate: it is not a body limit, it is the bound on reassembly
buffering, which is what makes a single unterminated frame a denial of service otherwise.

## Overriding at boot

```ts
await pipeStomp(server, Application, {
  path: "/stomp-admin",
  socketOptions: {maxPayload: 64 * 1024}
});
```

The explicit object wins on every key it sets, with two exceptions worth knowing:

| option | how an explicit object combines with the declared one |
|---|---|
| scalars | replaced |
| `socketOptions` | merged **per key**, so changing `maxPayload` keeps the declared `perMessageDeflate` |
| `relay` | **replaced whole** — a url from one and credentials from the other is never right |

That is what makes a second mount on another path, or a test that needs different limits, possible
without touching the class.

## What is refused, and when

`@StompConfiguration` validates the shape TypeScript cannot see and throws **at class definition
time**:

| mistake | error |
|---|---|
| not an object | `@StompConfiguration: configuration must be an object` |
| a heartbeat that is not a pair | `… heartbeat must be a [send, receive] pair` |
| a negative or non-finite interval | `… heartbeat values must be finite and not negative` |
| a limit that is not a positive integer | `… maxFrameSize must be a positive integer, received 0` |
| an unknown overflow policy | `… queueOverflow must be "reject" or "drop-oldest", received "shuffle"` |
| a path that is not rooted | `… path must start with "/", received "stomp"` |
| a prefix that is not rooted | `… topicPrefix must start with "/", received "events"` |
| a broker url it cannot parse | the `parseBrokerUrl` error itself |

Because the check runs on the decorator, a mistake is a start-up failure rather than a runtime one on
the first connection.

!!! note "The configuration is copied"

    The decorator stores a copy of the object it was given, so mutating the literal afterwards cannot
    change what `pipeStomp` reads at boot.

## Relaying to a broker

```ts
@StompConfiguration({
  relay: {
    url: "stomp://localhost:61613",
    login: "artemis",
    passcode: "artemis"
  }
})
```

| option | default | meaning |
|---|---|---|
| `url` | — | `stomp://` (TCP), `stomps://` (TLS), `ws://` or `wss://`; **required** |
| `login`, `passcode` | — | the credentials sent on `CONNECT` |
| `virtualHost` | `/` | the vhost header; RabbitMQ uses it, Artemis ignores it |
| `heartbeat` | — | `[cx, cy]` offered to the broker, `0` disabling a direction |
| `reconnectDelay` | `1000` | base reconnect delay in ms, `0` disables reconnecting |
| `maxReconnectDelay` | `30000` | the reconnect backoff ceiling |
| `connectHeaders` | — | extra `CONNECT` headers, and they **win** over the computed ones |
| `forwardPrefixes` | forward everything unmatched | a `SEND` must carry one of these prefixes to be forwarded |

One transport-agnostic client handles all four schemes, because the protocol layer is already a byte
codec. What changes per scheme is the **write path** — a socket `write` versus a WebSocket `send`. The
default port is `61613` for the STOMP schemes and `80`/`443` for the WebSocket ones; anything else in
the url is a configuration error:

```text
broker url "amqp://localhost" is not supported, use stomp://, stomps://, ws:// or wss://
```

### What stays local

A `SEND` a local `@Destination` handler claims **stays local**; everything else is forwarded. Handler
publishes (`link.send`) go through the relay, so:

| destination | with a relay |
|---|---|
| `/topic/...`, `/queue/...` | the broker owns them — durable queues, redelivery, several instances sharing one queue |
| `/app/...` | the application's prefix; a local handler answers it |

A relay **takes precedence** over a `StompHub` declared in `shared_providers`, because two routers
cannot both own a subscription.

!!! warning "A configured relay is required at boot"

    `pipeStomp` rejects if the broker is unreachable, so the application does not start. That is
    deliberate: silently not delivering is worse than not starting.

| broker | url | what it needs |
|---|---|---|
| RabbitMQ with `rabbitmq_stomp` | `stomp://host:61613` | the plugin enabled; `virtualHost` for a vhost |
| ActiveMQ Artemis | `stomp://host:61613` | its STOMP acceptor |

```bash
docker run -d --name stomp-broker -p 61613:61613 \
  -e RABBITMQ_DEFAULT_USER=guest -e RABBITMQ_DEFAULT_PASS=guest rabbitmq:3-management \
  sh -c "rabbitmq-plugins enable --offline rabbitmq_stomp && rabbitmq-server"
```

!!! warning "`virtualHost` is a vhost, not a routing prefix"

    A broker with a `chat` vhost needs `virtualHost: "/chat"`, **and the user must have permissions on
    it** — otherwise the broker closes the session and the application never learns why. Artemis ignores
    the header entirely.

A container may map the port before the STOMP plugin accepts a session, so a test that connects
immediately after `docker run` should retry rather than assume.

## Reading it back

```ts
import {stompConfigurationOf, mergeStompConfiguration} from "@typeix/resty-stomp";

const declared = stompConfigurationOf(Application);       // undefined when no decorator
const effective = mergeStompConfiguration(declared, {path: "/ws"});
```

`mergeStompConfiguration` is the same function `pipeStomp` calls, so a spec can compute the effective
configuration without booting.

## Next

- [Usage](usage.md) — the lifecycle, the hub and the relay
- [Quick start](quick-start.md) — the first connection
- [Controllers and handlers](controllers.md) — the six handlers