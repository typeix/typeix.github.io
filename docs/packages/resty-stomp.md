---
template: main.html
title: "@typeix/resty-stomp"
description: >-
  The @typeix/resty-stomp package: STOMP 1.2 over WebSockets for resty, with one controller instance per
  connection, a full frame API, heartbeats, and either an in-process hub or a relay to RabbitMQ or Artemis.
---
# @typeix/resty-stomp

STOMP 1.2 over WebSockets for the [resty](resty.md) framework.

A `@StompController` is a **per connection** instance: the broker semantics of STOMP — `SUBSCRIBE`,
`SEND`, `ACK`, heartbeats — are handled by the package, and your handler sees a frame. Subscriptions
are either routed **in process** by a `StompHub`, or **forwarded to a real broker** when a relay is
configured.

## Requirements

- Node.js `^26.0.0`
- `@typeix/resty` `^10.0.0`

## Installing

```bash
npm i @typeix/resty-stomp
```

## Quick start

```ts
import {Injectable, Inject, RootModule} from "@typeix/resty";
import {Destination, FrameBody, FrameHeaders, FrameParam, OnConnect, StompController, StompLink} from "@typeix/resty-stomp";

@Injectable()
@StompController({path: "/stomp"})
export class ChatStompController {
  @Inject() private link: StompLink;

  @OnConnect()
  async connect(@FrameHeaders() headers: Record<string, string>): Promise<void> {
    /** authenticate, stamp `this.link.attributes`, refuse with a throw */
  }

  @Destination("/app/channel/<id>/messages")
  async send(@FrameParam("id") id: string, @FrameBody("utf8") raw: string): Promise<void> {
    /** `this.link` is this client's socket — no connection registry to maintain */
  }
}
```

```ts
import {createServer} from "http";
import {pipeServer, RootModule} from "@typeix/resty";
import {pipeStomp} from "@typeix/resty-stomp";

async function bootstrap() {
  const server = createServer();
  await pipeServer(server, ChatModule);          // builds the module injector
  await pipeStomp(server, ChatModule);           // must run after pipeServer
}

bootstrap();
```

`pipeStomp` reads the injector `pipeServer` stored on the root module, so the order is mandatory — the
same rule as `pipeGraphQL` and `pipeSwagger`.

Full walkthrough: [STOMP guide](../documentation/stomp/usage.md).

## Configuration

Declared once, on the root module:

```ts
import {StompConfiguration} from "@typeix/resty-stomp";

@StompConfiguration({
  path: "/stomp",
  heartbeat: [10_000, 10_000],
  maxFrameSize: 512 * 1024,
  relay: {url: "stomp://rabbitmq:61613", login: "guest", passcode: "guest"}
})
@RootModule({shared_providers: [], controllers: [ChatStompController]})
class Application {}
```

| Option | Type | Default | Meaning |
|---|---|---|---|
| `path` | `string` | `/stomp` | default WebSocket path |
| `serverHeader` | `string` | `typeix-resty-stomp/9.2.0` | identification sent in `CONNECTED` |
| `heartbeat` | `[number, number]` | `[0, 0]` | offered `cx,cy` in milliseconds; `0` disables a direction |
| `maxFrameSize` | `number` | 1 MiB | largest frame accepted |
| `socketOptions` | `SocketOptions` | – | forwarded to every `WebSocketServer` |
| `useSyncInjector` | `boolean` | `false` | use the synchronous injector |
| `relay` | `BrokerConfig` | – | forward to an external broker instead of routing in process |
| `queuePrefix` | `string` | `/queue` | destination prefix routed as a queue |
| `topicPrefix` | `string` | `/topic` | destination prefix routed as a topic |
| `maxQueueDepth` | `number` | `10 000` | messages a queue may hold before the overflow policy applies |
| `maxInFlight` | `number` | `1 000` | unacknowledged messages one subscription may hold |
| `queueOverflow` | `"reject" \| "drop-oldest"` | `"reject"` | what happens when a queue is full |

Values are validated **at class definition**, so a heartbeat with three entries, a negative limit, an
unknown `queueOverflow` or a prefix without `/` fails at boot as `@StompConfiguration: <option> …`.

`pipeStomp(server, Application, config?)` still accepts the same keys and **wins per key**, which is
what a second mount on another path or a test with tighter limits needs. `socketOptions` merges per
key; `relay` is replaced whole, because a url from one and credentials from the other is never what
anyone means.

The decorator belongs on the class passed to **both** `pipeServer` and `pipeStomp`. On a feature module
it does nothing — only the root module is read.

### The relay

| Option | Type | Meaning |
|---|---|---|
| `url` | `string` | `stomp://`, `stomps://`, `ws://` or `wss://` |
| `login` / `passcode` | `string` | credentials for `CONNECT` |
| `virtualHost` | `string` | `CONNECT` vhost — RabbitMQ uses `/`, Artemis ignores it |
| `heartbeat` | `[number, number]` | heartbeat offered to the broker |
| `reconnectDelay` | `number` | base delay, `0` disables reconnecting; default 1000 |
| `maxReconnectDelay` | `number` | ceiling; default 30 000 |
| `connectHeaders` | `Record<string, string>` | extra `CONNECT` headers |
| `forwardPrefixes` | `Array<string>` | only forward these; defaults to everything no local `@Destination` claims |

A relay takes precedence over a `StompHub` declared in `shared_providers`, because two routers cannot
both own a subscription. With a relay configured a broker outage is **loud, not buffered**: frames are
not queued in memory waiting for the broker to return.

## Controllers

| Decorator | Level | Purpose |
|---|---|---|
| `@StompController({path?, providers?, socketOptions?, maxFrameSize?, heartbeat?})` | class | a per-connection controller |
| `@Destination("/app/<id>")` | method | handle `SEND` to a destination; `<id>` binds a frame param |
| `@OnSubscribe("/topic/**")` | method | decide whether a `SUBSCRIBE` is allowed — return `false` to refuse |
| `@OnUnsubscribe("/topic/**")` | method | observe an `UNSUBSCRIBE` |
| `@OnConnect()` | method | a client connected; throw to refuse |
| `@OnDisconnect()` | method | a client left |
| `@OnStompError()` | method | a frame could not be handled |

## Frame parameters

| Decorator | Value |
|---|---|
| `@Frame()` | the whole frame — command, headers and body |
| `@FrameBody()` or `@FrameBody("utf8")` | the body, as bytes or as text |
| `@FrameHeaders()` | every header |
| `@FrameHeader("destination")` | one header |
| `@FrameParam("id")` | a parameter captured by the `@Destination` pattern |

## Lifecycle

A controller is created **per connection**, in a child injector, so:

- `IAfterConstruct` runs when the client connects;
- `StompLink` injected on the controller is that client's socket;
- state on the instance belongs to one connection, and dies with it.

That is the same lifetime as [`@typeix/resty-ws`](resty-ws.md) and [`@typeix/resty-socket-io`](resty-socket-io.md),
and the opposite of the per-partition assignment of [`@typeix/resty-kafka`](resty-kafka.md).

## API reference

| Export | Kind | Purpose |
|---|---|---|
| `pipeStomp(server, Class, config?)` | function | mount the transport, returns the module injector |
| `StompServerConfig` | type | everything `@StompConfiguration` and `pipeStomp` accept |
| `@StompController`, `IStompControllerOptions`, `SocketOptions` | decorator / types | a per-connection controller |
| `@Destination`, `@OnSubscribe`, `@OnUnsubscribe`, `@OnConnect`, `@OnDisconnect`, `@OnStompError` | decorator | handlers and hooks |
| `@Frame`, `@FrameBody`, `@FrameHeaders`, `@FrameHeader`, `@FrameParam` | decorator | frame parameters |
| `@StompConfiguration`, `STOMP_CONFIGURATION`, `stompConfigurationOf`, `mergeStompConfiguration` | decorator / const / function | transport configuration |
| `StompLink`, `LinkOptions`, `Subscription`, `AckMode` | class / types | the socket of one connection and its acknowledgement mode |
| `StompHub`, `StompHubOptions`, `QueuedMessage` | class / types | the in-process router and its limits |
| `DestinationRegistry`, `compileDestination`, `matchDestination` | class / function | how a `@Destination` pattern is compiled and matched |
| `CompiledDestination`, `DestinationMatch` | type | the compiled pattern and the match result |
| `BrokerConfig` | type | the relay options |
| `StompFrame`, `parseFrame`, `writeFrame`, `FrameBuffer`, `escapeHeader`, `unescapeHeader` | type / function | the codec and framing engine, for a custom protocol layer |
| `StompDefinition`, `StompProvider` | type | what discovery produces |

## Limits

| Not supported | Why |
|---|---|
| STOMP over raw TCP | the transport is WebSockets; the relay speaks `stomp://` to a broker |
| durable subscriptions without a relay | an in-process hub forgets a subscription when the client leaves |
| message replay | that is the broker's job, hence the relay |
| a synchronizer-token session store | none exists in typeix; see [Security](../documentation/security/quick-start.md) |

**In-process is single-instance.** With a `StompHub` every frame is routed inside one process, so two
instances of the application do not share a subscription. A relay is what makes a queue durable and
shared — configure it before you scale out.
