---
template: main.html
title: STOMP quick start
description: >-
  A STOMP endpoint with @typeix/resty-stomp in six steps: install, a controller, the root module,
  the mount, and a browser client that connects and subscribes.
---
# STOMP quick start

Six steps from an empty project to a client that connects, subscribes and receives.

## Requirements

- Node.js `^26.0.0`
- `@typeix/resty` `^10.0.0`
- a STOMP client — a browser one, or `@stomp/stompjs`

## 1. Install

```bash
npm i @typeix/resty-stomp
```

The protocol layer is this package's own: a byte codec, a session registry and a hub. There is no STOMP
client dependency to install, and no broker for the in-process mode.

## 2. The controller

```ts
import {Inject, Injectable} from "@typeix/resty";
import {
  Destination, FrameBody, FrameHeaders, FrameParam, OnConnect, OnDisconnect,
  OnSubscribe, StompController, StompLink
} from "@typeix/resty-stomp";

@Injectable()
export class Presence {
  private readonly online = new Set<string>();

  add(user: string): number {
    this.online.add(user);
    return this.online.size;
  }

  remove(user: string): number {
    this.online.delete(user);
    return this.online.size;
  }
}

@StompController({path: "/stomp"})
export class ChatController {
  @Inject() private readonly link: StompLink;
  @Inject() private readonly presence: Presence;

  /** runs before the CONNECTED frame; the return value becomes link.attributes */
  @OnConnect()
  connect(@FrameHeaders() headers: Record<string, string>): object {
    const user = headers.login;
    if (user === undefined) {
      throw new Error("login is required");
    }
    return {user};
  }

  /** runs for every subscription, before it is registered */
  @OnSubscribe("/topic/**")
  subscribe(): boolean {
    return true;
  }

  @Destination("/app/chat.send")
  send(@FrameBody("utf8") text: string): void {
    this.link.send("/topic/chat", {from: this.link.attributes.user, text});
  }

  /** a capture: <room> is bound for @FrameParam */
  @Destination("/app/rooms/<room>/join")
  join(@FrameParam("room") room: string): void {
    this.link.send(`/topic/rooms/${room}`, `${this.link.attributes.user} joined`);
  }

  /** runs once when the socket closes, before the injector is destroyed */
  @OnDisconnect()
  disconnect(): void {
    this.presence.remove(String(this.link.attributes.user));
  }
}
```

`@OnConnect` is the authentication hook: **throwing rejects the connection**, and returning a plain
object makes it the session's `attributes`, readable as `this.link.attributes` everywhere else.

## 3. The providers

```ts
import {Module} from "@typeix/resty";

@Module({providers: [Presence], controllers: [ChatController]})
export class ChatModule {}
```

## 4. The root module

```ts
import {RootModule} from "@typeix/resty";
import {StompConfiguration} from "@typeix/resty-stomp";

@StompConfiguration({
  path: "/stomp",
  serverHeader: "acme-chat/1.0.0",
  maxFrameSize: 512 * 1024,
  topicPrefix: "/topic",
  queuePrefix: "/queue"
})
@RootModule({shared_providers: [], controllers: [], imports: [ChatModule]})
export class Application {}
```

`@StompConfiguration` belongs on the class passed to **both** `pipeServer` and `pipeStomp`. A
`@StompController` may override `path`, `socketOptions`, `heartbeat` and `maxFrameSize` for itself.

## 5. Boot it

```ts
import {createServer} from "http";
import {pipeServer} from "@typeix/resty";
import {pipeStomp} from "@typeix/resty-stomp";

async function bootstrap() {
  const server = createServer();
  await pipeServer(server, Application);
  await pipeStomp(server, Application);
  server.listen(8080);
}

bootstrap();
```

The order is mandatory: `pipeStomp` reads the module injector `pipeServer` stored on the root module.

## 6. Connect

With `@stomp/stompjs` in a browser:

```ts
import {Client} from "@stomp/stompjs";

const client = new Client({
  brokerURL: "ws://localhost:8080/stomp",
  connectHeaders: {login: "ada", passcode: "secret"},
  reconnectDelay: 5000
});

client.onConnect = () => {
  client.subscribe("/topic/chat", frame => console.log(JSON.parse(frame.body)));
  client.publish({destination: "/app/chat.send", body: JSON.stringify({text: "hello"})});
};

client.activate();
```

The flow: `CONNECT` with the login headers → `@OnConnect` runs and its object becomes the session
attributes → `CONNECTED` → `SUBSCRIBE /topic/chat` → `@OnSubscribe` runs → the publish reaches
`@Destination("/app/chat.send")` → `link.send` fans it out to every subscriber of `/topic/chat`.

## Without a browser

A STOMP frame is text on a socket, so `websocat` or a script is enough to see it work:

```bash
npm i -g wscat
wscat -c ws://localhost:8080/stomp
# then type STOMP frames, each terminated by a blank line:
# CONNECT
# accept-version:1.2,1.1
# login:ada
# passcode:secret
#
# SUBSCRIBE
# id:sub-0
# destination:/topic/chat
#
#
```

The blank line terminates every frame — that is the protocol, not a quirk of the tool.

The server speaks **1.2, 1.1 and 1.0**. The client lists the versions it accepts in preference order
and the first one the server speaks wins; a missing `accept-version` is treated as a 1.0 client, which
is what a pre-1.1 client sends, and a list holding nothing this server speaks is refused.

## Next steps

- [Usage](usage.md) — the lifecycle, destinations, the hub and the relay
- [Controllers and handlers](controllers.md) — all six handlers and what each may do
- [Configuration](configuration.md) — every option, and relaying to ActiveMQ or RabbitMQ