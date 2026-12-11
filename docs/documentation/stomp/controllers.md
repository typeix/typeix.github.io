---
template: main.html
title: STOMP controllers and handlers
description: >-
  @StompController and the six STOMP handlers of @typeix/resty-stomp: @OnConnect, @OnSubscribe,
  @OnUnsubscribe, @OnDisconnect, @OnStompError and @Destination, and what each one may decide.
---
# STOMP controllers and handlers

A `@StompController` is a class listed in `@RootModule({controllers})` like any other controller.
`pipeStomp` discovers it from the module metadata and gives it **one instance per connection**, in a
child injector — which is what makes `@Inject()`, `IAfterConstruct` and `Logger` behave exactly as they
do for an http controller.

```ts
@StompController({path: "/stomp"})
export class ChatController {
  @Inject() private readonly link: StompLink;

  @Destination("/app/chat.send")
  send(@FrameBody("utf8") text: string): void {
    this.link.send("/topic/chat", text);
  }
}
```

| option | meaning |
|---|---|
| `path` | the WebSocket path, e.g. `/stomp`; **must differ between controllers on one server** |
| `providers` | resolved in the child injector next to `StompLink` |
| `socketOptions` | forwarded to the underlying `ws` server |
| `maxFrameSize` | largest frame accepted, in bytes |
| `heartbeat` | the `cx,cy` pair this controller offers, overriding the application default |

Two `WebSocketServer` instances cannot share a path, so a second controller needs its own — the boot
says so plainly:

```text
stomp path "/stomp" is already used by another @StompController; give each controller its own path
```

`maxFrameSize` is not only a limit on the body: a client can send a frame that never terminates, so it
bounds everything buffered while a frame is being reassembled.

## The six handlers

| decorator | runs | may it decide? |
|---|---|---|
| `@OnConnect()` | after `CONNECT` is accepted, before `CONNECTED` is written | **yes** — a throw rejects the session |
| `@OnSubscribe(destination?)` | on `SUBSCRIBE`, before it is registered | **yes** — returning `false` refuses it |
| `@Destination(destination)` | on a `SEND` to that destination | no, it handles |
| `@OnUnsubscribe(destination?)` | when a subscription is removed | no, it observes |
| `@OnDisconnect()` | when the connection closes, before the injector is destroyed | no, it cleans up |
| `@OnStompError()` | on a protocol error | no, it observes |

At most one of `@OnConnect`, `@OnDisconnect` and `@OnStompError` per controller. `@OnSubscribe` and
`@OnUnsubscribe` may repeat, and take an optional destination pattern.

### `@OnConnect()` — the authentication hook

Runs once per connection, **before** anything else can be sent or received. Its return value, when it
is a plain object, becomes the session attributes reachable as `StompLink.attributes`:

```ts
@OnConnect()
connect(@FrameHeaders() headers: Record<string, string>): object {
  const user = verify(headers.login, headers.passcode);
  if (user === null) {
    /** a throw here rejects the connection; the client never reaches CONNECTED */
    throw new Error("bad credentials");
  }
  return {user: user.name, grants: user.grants};
}
```

That is the whole authentication story: one hook, before the session exists, whose result every later
handler can read. It is also why there is no "unauthenticated connection" state to guard against — a
session that got past `@OnConnect` has an identity or it does not exist.

### `@OnSubscribe(destination?)` — the authorisation hook

Runs **before** the subscription is registered, and the pattern is matched against the `destination`
header. Wildcards are allowed, so `/topic/**` guards a family:

```ts
@OnSubscribe("/topic/**")
subscribe(@FrameHeader("destination") destination: string, @FrameHeader("login") login: string): boolean {
  return this.acl.mayRead(login, destination);
}
```

Returning **exactly `false`** refuses the subscription, and the client is told why:

```text
ERROR
message:subscription to "/topic/private" was refused
```

The comparison is `=== false`, so `undefined`, `0` and `""` all let it through — return `false` or
return nothing. A handler that throws refuses too, through the protocol error path rather than the
refusal one. Either way the client never receives messages it was not allowed to see, which is the
property that makes this hook worth having instead of a check inside every handler.

Omit the pattern to run for every subscription. When several match, the first `false` wins.

### `@Destination(destination)` — the work

The handler for a `SEND`. The destination may be exact or carry wildcards and a capture:

```ts
@Destination("/app/rooms/<room>/messages")
async message(
  @FrameParam("room") room: string,
  @FrameBody("utf8") body: string,
  @Frame() frame: StompFrame
): Promise<void> {
  await this.store.append(room, body);
  this.link.reply(frame, "queued");
}
```

| pattern | matches |
|---|---|
| `/app/chat.send` | that destination only |
| `/topic/*` | exactly one segment |
| `/topic/**` | the remainder |
| `/app/rooms/<room>/messages` | any room, with `<room>` captured |

Everything is compiled once at boot, so a frame only compares a regular expression. Two rules are
enforced there rather than at runtime:

- the same destination twice on one controller: `@Destination("/app/echo") is declared more than once on EchoController`
- one destination claimed by two controllers: `@Destination("/app/echo") is claimed by both ChatController and EchoController`

Both would otherwise be decided by metadata order, which is not a decision anyone made.

When a **relay** is configured, only the destinations a local handler claims stay local; everything
else is forwarded upstream. See [Usage](usage.md#the-relay).

### `@OnUnsubscribe(destination?)` — the release hook

Runs when a subscription is removed, either by an `UNSUBSCRIBE` frame **or because the connection
closed**. That second case is the one that matters: a handler that keeps per-subscription state has
one place to clean it up, whether the client was polite about it or not.

```ts
@OnUnsubscribe("/topic/**")
leave(@FrameHeader("subscription") id: string): void {
  this.viewers.delete(id);
}
```

### `@OnDisconnect()` — the last word

Runs once, when the connection closes and **before the injector is destroyed**, for a `DISCONNECT`
frame and for a dropped socket alike. It is the place to release what `@OnConnect` created:

```ts
@OnDisconnect()
disconnect(): void {
  this.presence.offline(String(this.link.attributes.user));
  this.link.send("/topic/presence", {online: this.presence.count()});
}
```

Because it runs before the injector is destroyed, an injected provider is still alive here — but
anything the *connection* owned is about to be gone.

### `@OnStompError()` — the observation hook

Runs when a protocol error is raised: a malformed frame, an unsupported command, or a version that
could not be negotiated.

```ts
@OnStompError()
failed(@FrameHeaders() headers: Record<string, string>): void {
  this.logger.warn({sessionId: this.link.sessionId, headers}, "stomp protocol error");
}
```

!!! warning "It cannot keep a session alive"

    The error is still answered with a STOMP `ERROR` frame and the connection is still closed. This is
    for logging and metrics, not for recovery — a client that sent a malformed frame is not going to
    be trusted with the session afterwards.

## What a handler may inject

| token | what it is |
|---|---|
| `StompLink` | the connection: `send`, `reply`, `receipt`, `ack`, `nack`, `error`, `end`, `attributes` |
| the frame parameters | `@FrameBody`, `@FrameHeaders`, `@FrameHeader`, `@FrameParam`, `@Frame` — see [Parameters](parameters.md) |
| module providers | `@Inject()`, resolved from the module graph |
| `IAfterConstruct` | runs once the controller instance is built |
| `Logger` | the framework logger |

An undecorated constructor parameter resolves from the child injector, so a service is injected the
usual way:

```ts
@StompController({path: "/stomp"})
export class ChatController {
  constructor(private readonly store: Store, private readonly link: StompLink) {}
}
```

## Next

- [Parameters](parameters.md) — the frame the handler receives
- [Usage](usage.md) — the lifecycle and the hub
- [Configuration](configuration.md) — every option