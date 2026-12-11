---
template: main.html
title: Socket.IO namespaces and middleware
description: >-
  Namespaces, rooms and middleware in @typeix/resty-socket-io: how events are grouped at boot, what a
  middleware may decide, and the order the chain runs in.
---
# Socket.IO namespaces and middleware

Two features separate Socket.IO from a raw WebSocket, and both are wired through the same decorators:
**namespaces**, which decide which events a connection hears, and **middleware**, which decides whether
the connection is accepted at all.

## Namespaces

A namespace is the second argument of `@Subscribe`, and it defaults to `"/"`:

```ts
import {Args, Socket, SocketIOController, Subscribe} from "@typeix/resty-socket-io";

@SocketIOController()
class SupportController {
  @Inject() private readonly socket: Socket;

  @Subscribe("join", "/support")
  onJoin(@Arg() room: string): void {
    this.socket.join(room);
  }

  @Subscribe("message", "/support")
  onMessage(@Args() payload: Array<any>): void {
    this.socket.to("room-1").emit("message", payload);
  }

  @Subscribe("message")
  onDefault(@Args() payload: Array<any>): void {
    this.socket.emit("message", payload);
  }
}
```

Events are **grouped by namespace at boot**, and each group gets its own `connection` listener on
`server.of(namespace)`. Three consequences:

- one controller may serve several namespaces — the two `message` handlers above are independent;
- an event declared for `"/support"` never fires for a client connected on `"/"`;
- a namespace with no handler at all still accepts a connection, because the listener is per namespace
  and the group decides which events it binds.

!!! note "The default namespace is `\"/\"`, not the empty string"

    `@Subscribe("message")` and `@Subscribe("message", "/")` are the same handler. A client that does
    not name a namespace connects to `"/"`.

## Rooms

Rooms are Socket.IO's own mechanism, and this package does not track them:

```ts
this.socket.join("room-1");              // this connection joins
this.socket.to("room-1").emit("tick");   // address the room from any connection
this.socket.broadcast.to("room-1").emit("tick");   // everyone except the sender
```

Because they live on the Socket.IO server, a room survives as long as that server does — and dies with
it on a restart, which is the same durability story as the in-process
[STOMP hub](../stomp/usage.md#the-hub).

## Middleware

A middleware is a class implementing `Middleware`, registered through `middlewares`:

```ts
import {Middleware} from "@typeix/resty-socket-io";
import {Socket} from "socket.io";

class AuthMiddleware implements Middleware {
  @Inject() private readonly auth: Authenticator;

  use(socket: Socket, next: (err?: Error) => void): void {
    this.auth.verify(socket.handshake.auth?.token)
      .then(() => next())
      .catch(error => next(error));
  }
}

@SocketIOController({middlewares: [AuthMiddleware]})
class ChatController {}
```

| fact | what it means |
|---|---|
| `Middleware` is an **interface** | there is no `@Middleware()` decorator |
| resolved per handshake | from a child injector, with the socket and the request published on it |
| runs **before** the connection | a refusal costs nothing — the controller is never built |
| `next()` accepts | `next(error)` refuses, and Socket.IO answers the client |
| `socket.handshake` | where the credentials are: `auth`, `query`, `headers` |

Because the middleware is resolved from the injector it can `@Inject()` a service, exactly like a
controller. That is what makes it a usable authorisation seam rather than a closure.

!!! warning "Middleware order is the controller scan order"

    Every `@SocketIOController` that declares middleware installs its own hook, so the order is the
    order the controllers were scanned in — **not** an order you control, and not the order the
    `middlewares` arrays list them in across controllers. Within one controller the array order holds.
    When one refusal should win, put the check in the controller that is scanned first, or do it in the
    handshake route instead.

## What middleware cannot do

- **It cannot see an HTTP route.** There is no path to match on beyond the Socket.IO `path` and the
  namespace, so a per-endpoint rule from `@typeix/resty-security` has nothing to bind to.
- **It does not run per event.** Once the connection is accepted, every event goes straight to the
  handler; a per-event check belongs in the handler or in a service it calls.
- **It is not covered by the guard chain.** See
  [Protecting every endpoint](../security/protecting-endpoints.md#websockets) — the handshake is an
  ordinary http request, which is where a rule applies.

## Next

- [Usage](usage.md) — the lifecycle, the options and the parameters
- [Quick start](quick-start.md) — the first connection
- [Package reference](../../packages/resty-socket-io.md) — every export