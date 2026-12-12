---
template: main.html
title: STOMP usage
description: >-
  Using @typeix/resty-stomp: the frame lifecycle, one controller per connection, destinations and
  their wildcards, the link, the hub's queues, and the relay to an external broker.
---
# STOMP usage

A `@StompController` is not a request handler. The unit of work is a **frame**, the unit of isolation
is a **connection**, and the protocol is owned by the client: STOMP 1.2 says what a `SEND`, a
`SUBSCRIBE` and a `DISCONNECT` mean. This package owns the integration — controllers discovered from
the module graph, one child injector per connection, destinations compiled at boot, and a router that
is either an in-process hub or an external broker.

## Wiring

```ts
import {createServer} from "http";
import {RootModule, pipeServer} from "@typeix/resty";
import {StompConfiguration, pipeStomp} from "@typeix/resty-stomp";

@StompConfiguration({path: "/stomp", heartbeat: [10000, 10000]})
@RootModule({shared_providers: [], controllers: [ChatController]})
class Application {}

async function bootstrap() {
  const server = createServer();
  await pipeServer(server, Application);
  await pipeStomp(server, Application);
  server.listen(8080);
}

bootstrap();
```

`pipeStomp` must run **after** `pipeServer`: it reads the module injector `pipeServer` left on the root
module, the same rule as `pipeGraphQL` and `pipeSwagger`.

| `pipeStomp` does | Why it matters |
|---|---|
| scans `@StompController` classes | the mounts come from the module graph, not a hand kept list |
| opens one `WebSocketServer` per distinct controller `path` | two servers cannot share a path |
| takes over the `upgrade` event | STOMP owns the upgrade; `pipeWebSocket` on the same path would not |
| builds a child injector **per connection** | `@Inject()`, `IAfterConstruct` and `Logger` behave as they do on an http controller |
| resolves the router: a relay, else the hub | a broker has to own subscriptions for a queue to be shared |

A relay **takes precedence** over a `StompHub` declared in `shared_providers`, because two routers
cannot both own a subscription.

## Where STOMP fits

Typeix ships three realtime transports on the same server and the same module graph:

| package | protocol | use when |
|---|---|---|
| [`@typeix/resty-ws`](../websocket/usage.md) | raw WebSocket | you control both ends and want plain frames |
| [`@typeix/resty-socket-io`](../socketio/usage.md) | Socket.IO | you want namespaces, rooms, acks and automatic fallback |
| `@typeix/resty-stomp` | STOMP 1.2 | you want a standard protocol, or a broker to own fan-out |

| | `resty-ws` | `resty-socket-io` | `resty-stomp` |
|---|---|---|---|
| protocol | yours | Socket.IO's | STOMP 1.2 / 1.1 / 1.0 |
| client library | any | required | any STOMP client |
| unit of work | an event | an event | a **frame** |
| fan-out owner | your code | your code | the hub, or a broker |
| interop with a broker | no | no | **yes** |

STOMP is worth the extra protocol when the messages must outlive the process: a broker such as
ActiveMQ Artemis or RabbitMQ can hold a topic that several instances of the application subscribe to.

```ts
import {Inject, Injectable} from "@typeix/resty";
import {Destination, FrameBody, FrameHeaders, FrameParam, OnConnect, StompController, StompLink} from "@typeix/resty-stomp";

@StompController({path: "/stomp"})
export class ChatController {
  @Inject() private readonly link: StompLink;

  @OnConnect()
  connect(@FrameHeaders() headers: Record<string, string>): object {
    return {user: headers.login ?? "guest"};
  }

  @Destination("/app/chat.send")
  send(@FrameBody("utf8") text: string): void {
    this.link.send("/topic/chat", text);
  }
}
```

## The frame lifecycle

```text
  WebSocket upgrade  →  CONNECT frame
          │
          ▼
    @OnConnect        — the returned object becomes link.attributes; a throw rejects the session
          │
          ▼
    CONNECTED written, heart-beat negotiated
          │
          ├── SUBSCRIBE ──▶ @OnSubscribe  — returning false refuses it
          │                    │
          │                    ▼
          │              subscription registered, queued messages flow
          │
          ├── SEND ───────▶ @Destination  — @FrameBody / @FrameHeaders / @FrameParam
          │                    │
          │                    ▼
          │              link.send · link.reply · link.receipt
          │
          ├── UNSUBSCRIBE ─▶ @OnUnsubscribe
          │
          ├── DISCONNECT ──▶ @OnDisconnect  — before the injector is destroyed
          │
          └── malformed ───▶ @OnStompError  — the ERROR frame is still sent, the session still closes
```

Three properties follow from that shape:

- **The controller is per connection,** so `this.link` and `this.link.attributes` are that client's
  state — there is no connection registry to maintain.
- **Authentication happens on `CONNECT`,** before anything else can be sent or received, and its
  return value is the session's identity.
- **A subscription guard can refuse.** `@OnSubscribe` runs *before* the subscription is registered and
  refusing it is a protocol error, so a client never receives messages it was not allowed to see.

## Destinations

A destination is exact, or a pattern with STOMP's two wildcards:

| pattern | matches |
|---|---|
| `/app/chat.send` | that destination only |
| `/topic/*` | one segment: `/topic/chat`, not `/topic/chat/online` |
| `/topic/**` | the remainder: `/topic/chat/online` |
| `/app/rooms/<room>/messages` | a **capture**: `<room>` is bound for `@FrameParam("room")` |

Everything is compiled once at boot into a regular expression, so a frame only compares against a
compiled pattern. A capture is the STOMP counterpart of `@PathParam`.

Lookup is **exact first**: a literal destination always reaches its own handler whatever the
declaration order, so a `/topic/**` catch-all cannot shadow a `/topic/chat` handler. Anything else is
tested against the compiled patterns in declaration order, and the first match wins.

Two handlers claiming the same destination is reported at boot rather than decided by metadata order.

## The link

`StompLink` is the connection, injected like any other provider:

| member | what it does |
|---|---|
| `send(destination, body, headers?)` | publish to a destination; returns the message id |
| `reply(frame, body, headers?)` | answer on the frame's `reply-to` |
| `receipt(frame?)` | acknowledge the work, satisfying its `receipt` header |
| `ack(messageId)` / `nack(messageId)` | settle a delivery the client asked to acknowledge |
| `error(message, headers?)` | send a STOMP `ERROR` frame |
| `end()` | close the session |
| `attributes` | what `@OnConnect` returned, per connection |
| `identity` | whatever the session resolved |
| `version`, `sessionId`, `id` | the negotiated protocol version and the session ids |

The body may be a string, a `Buffer` or an object — an object is JSON encoded.

## The hub

Without a relay, `StompHub` keeps topics and queues **in process**: enough for a single instance, and
lost on restart.

| option | default | meaning |
|---|---|---|
| `topicPrefix` | `/topic` | destinations the hub treats as fan-out |
| `queuePrefix` | `/queue` | destinations the hub treats as a work queue |
| `maxQueueDepth` | `10000` | refuse or drop past this many queued messages |
| `maxInFlight` | `1000` | how many unacknowledged deliveries a subscriber may hold |
| `queueOverflow` | `"reject"` | `"reject"` refuses a publish, `"drop-oldest"` makes room |

A prefix is matched **on a path boundary**: `/queues/report` is not mistaken for a `/queue` destination
just because the string starts with it.

A queue delivers to **one** subscriber; a topic delivers to **all**. That is the whole difference, and
it is why `/queue` is a work distribution mechanism and `/topic` is a broadcast.

`maxInFlight` plus `ack`/`nack` is what makes a queue reliable rather than fire-and-forget: a message
the client never settles is still the hub's, and `closeSession` puts it back.

## The relay

With a relay, the broker owns the topics and queues: durable queues, redelivery, and several instances
of the application sharing one queue.

| | in-process hub | relay |
|---|---|---|
| instances | one | many, sharing a queue |
| durability | none | the broker's |
| redelivery | unacknowledged messages on reconnect | the broker's |
| a broker to run | no | yes |

```ts
@StompConfiguration({
  relay: {url: "stomp://localhost:61613", login: "artemis", passcode: "artemis"}
})
```

| option | meaning |
|---|---|
| `url` | `stomp://`, `stomps://`, `ws://` or `wss://` |
| `login`, `passcode` | the broker credentials |
| `virtualHost` | the vhost header; RabbitMQ uses it, Artemis ignores it |
| `heartbeat` | the `[cx, cy]` pair offered to the broker |
| `reconnectDelay`, `maxReconnectDelay` | the reconnect backoff, `0` disabling it |
| `connectHeaders` | headers that win over the computed `CONNECT` headers |
| `forwardPrefixes` | narrow what is forwarded; by default everything unmatched goes upstream |

Handler code does not change: a `SEND` a local `@Destination` claims stays local, and everything else
is forwarded. Handler publishes go through the relay, so `/topic` and `/queue` belong to the broker
and `/app/...` stays the application's prefix.

!!! warning "A configured relay is required at boot"

    `pipeStomp` rejects if the broker is unreachable, so the application does not start. That is
    deliberate: silently not delivering is worse than not starting.

## What fails at boot

`@StompConfiguration` validates the shape TypeScript cannot see and throws **at class definition
time**, next to the declaration that caused it:

| mistake | error |
|---|---|
| a heartbeat that is not a pair | `@StompConfiguration: heartbeat must be a [send, receive] pair` |
| a negative or non-finite interval | `… heartbeat values must be finite and not negative` |
| a limit that is not a positive integer | `… maxFrameSize must be a positive integer, received 0` |
| an unknown overflow policy | `… queueOverflow must be "reject" or "drop-oldest", received "shuffle"` |
| a path that is not rooted | `… path must start with "/", received "stomp"` |
| a broker url `parseBrokerUrl` refuses | the url error itself |

And `pipeStomp` fails on the routes themselves:

| mistake | error |
|---|---|
| two controllers on one `path` | `stomp path "/stomp" is already used by another @StompController; give each controller its own path` |
| the same destination twice on one controller | `@Destination("/app/echo") is declared more than once on EchoController` |
| one destination claimed by two controllers | `@Destination("/app/echo") is claimed by both ChatController and EchoController` |
| a destination that does not compile | `@Destination("…") on EchoController: <the pattern error>` |
| `pipeStomp` before `pipeServer` | `Rest application server must be initialized, please use await pipeServer(server, Application) first` |
| a full queue under `queueOverflow: "reject"` | at publish time: `queue /queue/jobs is full (10000 messages)` |

A queue that is full refuses rather than blocking the publisher, which is the difference between a
backpressure signal and a stalled event loop.

## Heart-beats

The effective interval is **negotiated**, not announced: the server sends at
`max(serverTx, clientRx)` and expects input every `max(clientTx, serverRx)`. That is why the option is
a pair.

!!! warning "Check this against your version before relying on it"

    A past release of this package wrote the `heart-beat` CONNECT header without emitting heartbeat
    frames, which made a broker expect traffic that never arrived and close an idle session sooner —
    advertising 10 s shortened an Artemis connection TTL from 60 s to 20 s in testing. Verify what
    *your* version emits before turning a non-zero interval on against a relay.

## Next

- [Quick start](quick-start.md) — the first connection, end to end
- [Controllers and handlers](controllers.md) — `@StompController` and the six handlers
- [Parameters](parameters.md) — `@FrameBody`, `@FrameHeader`, `@FrameParam`, `@Frame`
- [Configuration](configuration.md) — every option, the limits and the relay
- [Package reference](../../packages/resty-stomp.md) — every export
- [Chat system](../../tutorials/chat-system.md) — a working STOMP application