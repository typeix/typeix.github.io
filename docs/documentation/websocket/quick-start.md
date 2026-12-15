---
template: main.html
title: WebSocket quick start
description: >-
  A WebSocket endpoint with @typeix/resty-ws, step by step: install, a controller, the boot, and a
  client that connects and receives.
---
# WebSocket quick start

Five steps from an empty project to a socket that echoes.

## Requirements

- Node.js `^26.0.0`
- `@typeix/resty` `^10.0.0`
- `ws` as a peer, plus its types for a TypeScript application

## 1. Install

```bash
npm i @typeix/resty-ws
npm i -D @types/ws
```

Or scaffold a project that already has it wired:

```bash
npm i -g @typeix/cli
typeix new ws-project
cd ws-project
typeix start --watch
```

## 2. The controller

```ts
import {IAfterConstruct, Inject, Logger} from "@typeix/resty";
import {Arg, Subscribe, WebSocket, WebSocketController} from "@typeix/resty-ws";
import {IncomingMessage} from "http";

@WebSocketController({
  socketOptions: {
    path: "/ws"
  }
})
export class ChatController implements IAfterConstruct {
  @Inject() private readonly logger: Logger;
  @Inject() private readonly socket: WebSocket;
  @Inject() private readonly request: IncomingMessage;

  /** runs once, when the connection is accepted */
  afterConstruct(): void {
    this.logger.info({headers: this.request.headers}, "client connected");
  }

  @Subscribe("message")
  onMessage(@Arg() buffer: Buffer, @Arg() isBinary: boolean): void {
    this.logger.debug({message: buffer.toString(), isBinary}, "MESSAGE SENT");
    this.socket.send(JSON.stringify({message: `RECEIVED: ${buffer.toString()}`}));
  }

  @Subscribe("close")
  onClose(@Arg() code: number): void {
    this.logger.info({code}, "client left");
  }
}
```

`afterConstruct` is the per-connection setup: it runs once, after the injector has resolved
everything, which is why `this.request` is available there and not in a constructor.

The handler **returns nothing and sends the reply itself** — a returned `Buffer` or object would be
sent for you, but a string would not.

## 3. The root module

```ts
import {RootModule} from "@typeix/resty";

@RootModule({shared_providers: [], controllers: [ChatController]})
export class Application {}
```

A controller in a feature module works the same way; list it in that module's `controllers` and import
the module.

## 4. Boot it

```ts
import {createServer} from "http";
import {pipeServer} from "@typeix/resty";
import {pipeWebSocket} from "@typeix/resty-ws";
import {Application} from "./application";

async function bootstrap() {
  const server = createServer();
  await pipeServer(server, Application);
  await pipeWebSocket(server, Application);
  server.listen(3000);
}

bootstrap();
```

The order is mandatory: `pipeWebSocket` reads the module injector `pipeServer` stored on the root
module class.

## 5. Connect

```ts
import WebSocket from "ws";

const socket = new WebSocket("ws://localhost:3000/ws");

socket.on("open", () => socket.send("hello"));
socket.on("message", data => console.log(data.toString()));
socket.on("close", () => console.log("closed"));
```

```text
{"message":"RECEIVED: hello"}
```

In a browser the same thing is `new WebSocket("ws://localhost:3000/ws")`, with no library at all —
which is the point of this transport over
[Socket.IO](../socketio/usage.md).

## Where to next

- [Usage](usage.md) — the lifecycle, the options and what a handler may return
- [Socket Events](events.md) — every event and the arguments it carries
- [Testing](testing.md) — an integration test against a real socket