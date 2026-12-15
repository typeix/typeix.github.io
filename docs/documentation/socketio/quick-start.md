---
template: main.html
title: Socket.IO quick start
description: >-
  A Socket.IO endpoint with @typeix/resty-socket-io in five steps: install, a controller, the boot,
  and a client that connects and receives.
---
# Socket.IO quick start

Five steps from an empty project to a client that connects and receives.

## Requirements

- Node.js `^26.0.0`
- `@typeix/resty` `^10.0.0`
- `socket.io` as a peer

## 1. Install

```bash
npm i @typeix/resty-socket-io socket.io
```

The client needs the Socket.IO client too — that is the cost of this transport over
[`resty-ws`](../websocket/usage.md).

## 2. The controller

```ts
import {Inject, Logger} from "@typeix/resty";
import {Arg, Args, Socket, SocketIOController, Subscribe} from "@typeix/resty-socket-io";

@SocketIOController({
  socketOptions: {
    path: "/socket.io"
  }
})
class ChatController {
  @Inject() private readonly logger: Logger;
  @Inject() private readonly socket: Socket;

  @Subscribe("message")
  onMessage(@Args() payload: Array<any>): void {
    this.logger.info({payload}, "message");
    this.socket.emit("message", payload);
  }

  @Subscribe("join")
  onJoin(@Arg() room: string): void {
    this.socket.join(room);
  }

  @Subscribe("disconnect")
  onDisconnect(@Arg() reason: unknown): void {
    this.logger.info(`client left: ${reason}`);
  }
}
```

`@Args()` delivers every argument of the event; `@Arg()` delivers one, matching on type first and
falling back to position. Both work because the event's arguments are resolved per call, not per
connection.

## 3. The root module

```ts
import {RootModule} from "@typeix/resty";

@RootModule({shared_providers: [], controllers: [ChatController]})
class Application {}
```

## 4. Boot it

```ts
import {createServer} from "http";
import {pipeServer} from "@typeix/resty";
import {pipeWebSocket} from "@typeix/resty-socket-io";

async function bootstrap() {
  const server = createServer();
  await pipeServer(server, Application);
  await pipeWebSocket(server, Application);
  server.listen(3000);
}

bootstrap();
```

The order is mandatory: `pipeWebSocket` reads the module injector stored on the root module class.

## 5. Connect

```ts
import {io} from "socket.io-client";

const socket = io("http://localhost:3000", {path: "/socket.io"});

socket.on("connect", () => socket.emit("join", "room-1"));
socket.on("message", payload => console.log(payload));
socket.on("disconnect", reason => console.log(`closed: ${reason}`));
```

## Broadcasting to a room

`socket.join(room)` puts the connection in a room, and `socket.to(room)` addresses it:

```ts
@Subscribe("broadcast")
onBroadcast(@Arg() room: string, @Arg() text: string): void {
  this.socket.to(room).emit("message", text);
}
```

Rooms live on the Socket.IO server, so a room survives as long as that server does — nothing in this
package tracks them.

## Where to next

- [Usage](usage.md) — the lifecycle, the options and what a handler may return
- [Namespaces and middleware](namespaces.md) — several namespaces on one controller, and refusing a connection
- [WebSocket](../websocket/usage.md) — the same shape without the client library