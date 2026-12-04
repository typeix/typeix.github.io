---
template: main.html
title: Using Socket.IO over WebSockets
description: >-
  Socket.IO controllers in resty: namespaces, middleware, per-connection instances and pipeWebSocket.
---
# Socket.IO

Typeix provides Socket.IO support through [`@typeix/resty-socket-io`](../../packages/resty-socket-io.md). It runs on the
same module injector as resty, and each connection gets a dedicated controller instance.

## Installation

```bash
npm i @typeix/resty-socket-io socket.io
```

## Controller

```ts
import {createServer} from "http";
import {pipeServer, Inject, Logger, RootModule} from "@typeix/resty";
import {pipeWebSocket, SocketIOController, Subscribe, Args, Arg, Socket} from "@typeix/resty-socket-io";

@SocketIOController({
  socketOptions: {
    path: "/socket.io"
  }
})
class ChatController {
  @Inject() logger: Logger;
  @Inject() socket: Socket;

  @Subscribe("message")
  onMessage(@Args() payload: unknown[]) {
    this.socket.emit("message", payload);
  }

  @Subscribe("disconnect")
  onDisconnect(@Arg() reason: unknown) {
    this.logger.info(`client left: ${reason}`);
  }
}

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

## Decorators

| Decorator | Purpose |
|---|---|
| `@SocketIOController({socketOptions, providers?, middlewares?})` | declare a Socket.IO controller |
| `@Subscribe(event, namespace?)` | handle an event, the namespace defaults to `"/"` |
| `@Args()` | inject every event argument |
| `@Arg()` | inject the event body |

`@Inject()` works as usual for `socket`, `logger` and every provider in the module graph. Socket.IO middleware is a
class implementing `Middleware` (`use(socket, next)`) and is registered through `middlewares`.

## Lifecycle

`pipeWebSocket` must run **after** `pipeServer`. It reads the module injector stored on the root module class. A
controller is created per connection, from a child injector, and destroyed on disconnect.

See the [package page](../../packages/resty-socket-io.md) for exported types and options.
