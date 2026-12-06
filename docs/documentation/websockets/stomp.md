---
template: main.html
title: STOMP over WebSockets
description: >-
  STOMP on the resty server itself via @typeix/resty-stomp, or an external broker relay, and how to
  choose between the in-process hub and Artemis-style fan-out.
---
# STOMP

Typeix ships a STOMP transport: `@typeix/resty-stomp` mounts a STOMP server on the same `http.Server` and the
same module graph as your controllers, so a STOMP handler is a provider like any other.

## Transports at a glance

| Package | Protocol | Use when |
|---|---|---|
| [`@typeix/resty-ws`](../../packages/resty-ws.md) | raw WebSocket | you control both ends and want plain frames |
| [`@typeix/resty-socket-io`](../../packages/resty-socket-io.md) | Socket.IO | you want rooms, acks and automatic fallback |
| `@typeix/resty-stomp` | STOMP 1.2 | you want a standard messaging protocol, or a broker to own fan-out |

STOMP is worth the extra protocol when the messages must outlive the process: a broker such as ActiveMQ Artemis
or RabbitMQ can hold a topic that several instances of the application subscribe to.

## Mounting it

```ts
import {pipeServer} from "@typeix/resty";
import {pipeStomp} from "@typeix/resty-stomp";

await pipeServer(server, AppModule);   // builds the injector
await pipeStomp(server, AppModule, {path: "/stomp"});
```

`pipeStomp` reads the injector `pipeServer` stored on the root module, so it must run **after** it — the same
rule as `pipeGraphQL` and `pipeSwagger`.

A controller is one instance per connection, in a child injector:

```ts
@Injectable()
@StompController({path: "/stomp"})
export class ChatStompController {

  @Inject() private link: StompLink;   // this client's socket

  @OnConnect()
  async connect(@FrameHeaders() headers: Record<string, string>) { /* authenticate */ }

  @OnSubscribe("/topic/**")
  async guard(@FrameHeader("destination") destination: string): Promise<boolean> { /* authorise */ }

  @Destination("/app/channel/<id>/messages")
  async send(@FrameParam("id") id: string, @FrameBody("utf8") raw: string) { /* handle */ }
}
```

Because the instance belongs to the connection, `this.link` and `this.link.attributes` are that client's state
— there is no connection registry to maintain.

## Hub or relay

Without a relay, `StompHub` keeps topics and queues in memory: enough for a single process, lost on restart.
With a relay, the broker owns them:

```ts
await pipeStomp(server, AppModule, {
  relay: {url: "stomp://localhost:61613", login: "artemis", passcode: "artemis"}
});
```

!!! warning "A configured relay is required at boot"

    `pipeStomp` rejects if the broker is unreachable, so the application does not start. That is deliberate:
    silently not delivering is worse than not starting.

## Heartbeats

Leave the heart-beat interval at `0,0` with `@typeix/resty-stomp` 9.3.x. The client writes the `heart-beat`
CONNECT header when one is configured but does not emit heartbeat frames, so a non-zero interval makes the
broker expect traffic that never arrives and close an idle session sooner — advertising 10 s shortened
Artemis's connection TTL from 60 s to 20 s in testing.

The practical consequence: an **active** conversation is fine, while a relay session left idle for about a
minute is closed, and on reconnect the relay re-sends `SUBSCRIBE` with the previous id, which Artemis rejects.
Until the client emits heartbeats, prefer the in-process hub, or have the browser reconnect rather than idle.

## A complete example

[Chat system](../../tutorials/chat-system.md) is a working STOMP application: authentication on `CONNECT`, a
subscription guard, store-then-publish handlers, an Artemis relay and an in-process mode for tests.
