---
template: main.html
title: @typeix/resty-socket-io
description: >-
  The @typeix/resty-socket-io package: Socket.IO controllers, middleware and namespaces on the resty injector.
---
# @typeix/resty-socket-io

Socket.IO support for the [resty](resty.md) framework. Each connection gets a dedicated controller instance created
from a child injector, and that instance is destroyed when the connection closes.

## Requirements

- Node.js `^26.0.0`
- `@typeix/resty` `^10.2.0`
- `socket.io` as a peer dependency

## Installing

```bash
npm i @typeix/resty-socket-io socket.io
```

## Usage

`pipeWebSocket` follows the same convention as the other resty extensions: it must run **after** `pipeServer`, because
it reads the module injector that `pipeServer` stored on the root module class.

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

| Decorator | Level | Purpose |
|---|---|---|
| `@SocketIOConfiguration({socketOptions, hartBeatTimeout, useSyncInjector})` | root module | transport configuration |
| `@SocketIOController({socketOptions, providers?, middlewares?})` | class | declare a Socket.IO controller |
| `@Subscribe(event, namespace?)` | method | handle an incoming event, `namespace` defaults to `"/"` |
| `@Args()` | parameter | inject every event argument |
| `@Arg()` | parameter | inject the event body |

`@Inject()` works as usual, so `socket`, `logger` and any provider in the module graph are injectable.

Socket.IO middleware is implemented by a class matching the `Middleware` interface and registered through
`middlewares`; the package exports `Middleware` and `MiddlewareClass` as types.

```ts
import {Middleware, Socket} from "@typeix/resty-socket-io";

class AuthMiddleware implements Middleware {
  use(socket: Socket, next: (err?: Error) => void) {
    if (socket.handshake.auth?.token) {
      next();
    } else {
      next(new Error("unauthorized"));
    }
  }
}

@SocketIOController({
  socketOptions: {path: "/socket.io"},
  middlewares: [AuthMiddleware]
})
class ChatController {}
```

## Configuration on the root module

Transport configuration is declared with `@SocketIOConfiguration`, the same way `@GraphQLConfiguration`,
`@GrpcConfiguration` and `@StompConfiguration` declare theirs:

```ts
@SocketIOConfiguration({
  hartBeatTimeout: 15000,
  socketOptions: {cors: {origin: "*"}, pingInterval: 10000}
})
@RootModule({shared_providers: [], controllers: [ChatController]})
class Application {}

await pipeServer(server, Application);
await pipeWebSocket(server, Application);
```

The decorator belongs on the class passed to **both** `pipeServer` and `pipeWebSocket`. On a feature module it has
no effect, because `pipeWebSocket` only reads the root module.

| Option | Default | Description |
|---|---|---|
| `socketOptions` | `{}` | socket.io `ServerOptions` |
| `hartBeatTimeout` | `30000` | milliseconds between keep alive pings |
| `useSyncInjector` | `false` | build connection injectors synchronously instead of asynchronously |

Values are validated when the class is defined:

```text
@SocketIOConfiguration: hartBeatTimeout must be a positive integer in milliseconds, received 0
@SocketIOConfiguration: socketOptions must be a socket.io server options object
```

### The third argument

`pipeWebSocket(server, Class, config)` still takes a configuration object. It is merged **over** the decorator and
wins per key, and `socketOptions` merges **one key at a time**:

```ts
/** keeps the declared cors, replaces pingInterval */
await pipeWebSocket(server, Application, {socketOptions: {pingInterval: 5000}});
```

Three levels declare socket options, and the narrowest wins per key:

| Level | Wins over |
|---|---|
| `@SocketIOController({socketOptions})` | the argument and the decorator |
| the third argument of `pipeWebSocket` | `@SocketIOConfiguration` |
| `@SocketIOConfiguration` | the socket.io defaults |

| Function | Purpose |
|---|---|
| `SocketIOConfiguration(config)` | declare the configuration on the root module |
| `socketIOConfigurationOf(Class)` | read what was declared, `undefined` when absent |
| `mergeSocketIOConfiguration(declared, explicit)` | combine the two, explicit wins per key |

The name carries the `SocketIO` prefix because `@typeix/resty-ws` exports a `pipeWebSocket` of its own and the two
configurations are not interchangeable.

## Lifecycle

- **One controller instance per connection**, created from a child injector and destroyed on disconnect, so
  per-connection state on the controller is safe.
- **`pipeWebSocket` stores nothing on the sealed root module class.** Its own state is keyed by that class, which is
  what allows it to run after `pipeServer`.
- **Per-controller registration is logged at `debug` level**, not `info`.

## Exported types

The Socket.IO types you normally need are re-exported, so a single import works:

`Socket`, `DisconnectReason`, `ServerOptions`, `Namespace`, `BroadcastOperator`, `RemoteSocket`.
