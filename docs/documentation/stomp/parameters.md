---
template: main.html
title: STOMP parameters
description: >-
  @FrameBody, @FrameHeaders, @FrameHeader, @FrameParam and @Frame in @typeix/resty-stomp: what a
  handler receives, and how the destination pattern is bound.
---
# STOMP parameters

| decorator | delivers |
|---|---|
| `@FrameBody(encoding?)` | the frame body — a `Buffer`, or a string in that encoding |
| `@FrameHeaders()` | every header as a `Record<string, string>` |
| `@FrameHeader(name)` | one header, `undefined` when absent |
| `@FrameParam(name)` | a value captured from the destination pattern |
| `@Frame()` | the frame being handled |

```ts
@Destination("/app/rooms/<room>/messages")
async message(
  @FrameParam("room") room: string,
  @FrameBody("utf8") body: string,
  @FrameHeader("receipt") receipt: string | undefined,
  @Frame() frame: StompFrame
): Promise<void> {
  await this.store.append(room, body);
  if (receipt !== undefined) {
    this.link.receipt(frame);
  }
}
```

They are `@Inject()` tokens underneath, resolved from the child injector the way `@PathParam()` and
`@Body()` are on an http route — so an undecorated parameter is a provider, and a decorated one is
never mistaken for one.

## `@FrameBody()`

The body of the frame. **Without an argument the handler receives the raw `Buffer`**, which is the only
lossless choice:

```ts
@Destination("/app/upload")
async upload(@FrameBody() bytes: Buffer): Promise<void> {
  await this.store.put(bytes.length, bytes);
}
```

With `"utf8"` — or any `BufferEncoding` — it receives a string:

```ts
@Destination("/app/chat.send")
send(@FrameBody("utf8") text: string): void {
  this.link.send("/topic/chat", text);
}
```

The choice matters more here than on an http route, because a STOMP body is not required to be text:
a binary frame is legal, and decoding it as UTF-8 replaces every invalid sequence with U+FFFD before
your handler ever sees it. There is no way to get that back.

## `@FrameHeaders()` and `@FrameHeader()`

`@FrameHeaders()` gives every header as a record, **first value winning** for a repeated header — which
is what the protocol requires, since a client may legally send the same header twice and the first is
the one that counts.

```ts
@OnConnect()
connect(@FrameHeaders() headers: Record<string, string>): object {
  return {user: headers.login, version: headers["accept-version"]};
}
```

`@FrameHeader(name)` gives one, `undefined` when absent. The name is **case sensitive**, as STOMP
defines it — `content-type` and `Content-Type` are different headers to the protocol, and only the
first spelling the client sent exists.

The headers a handler usually reads:

| header | on | meaning |
|---|---|---|
| `destination` | `SUBSCRIBE`, `UNSUBSCRIBE`, `SEND` | what the frame is about |
| `id` | `SUBSCRIBE`, `UNSUBSCRIBE` | the subscription id |
| `ack` | `SUBSCRIBE` | `auto`, `client` or `client-individual` |
| `receipt` | any | ask the server to acknowledge the frame |
| `reply-to` | `SEND` | where a `reply()` should go |
| `subscription` | a `MESSAGE` the server sends | which subscription produced it |
| `message-id` | a `MESSAGE` the server sends | what `ack()` and `nack()` settle |
| `login`, `passcode` | `CONNECT` | the credentials `@OnConnect` verifies |
| `accept-version` | `CONNECT` | the versions the client speaks, in preference order |
| `heart-beat` | `CONNECT` | the interval the client offers |

## `@FrameParam()`

A value captured from the destination pattern — the STOMP counterpart of `@PathParam`.

```ts
@Destination("/app/rooms/<room>/messages/<id>")
async message(@FrameParam("room") room: string, @FrameParam("id") id: string): Promise<void> {
  await this.store.append(room, id);
}
```

The captures come from the same pattern syntax as the destination itself, including the two wildcards:
`*` matches one segment, `**` matches the remainder.

A capture is published under its own token **only when the pattern that matched declares it** — the
parameter map is built from the matched pattern's captures, not from the handler's annotations. So a
`@FrameParam("room")` on a handler that a wildcard-only pattern reaches has no provider to resolve,
and the injector says so rather than handing you `undefined`. Name the captures your handler needs on
every pattern that can reach it.

## `@Frame()`

The frame being handled, which is what `reply()` and `receipt()` need — both have to know where to
answer and which `receipt` to satisfy:

```ts
@Destination("/app/echo")
echo(@Frame() frame: StompFrame, @FrameBody("utf8") text: string): void {
  this.link.reply(frame, text);
}
```

`reply()` answers on the frame's `reply-to` and returns `undefined` when there is none, so a frame
sent without one is not an error — it is simply unanswered.

## The frame itself

`StompFrame` is the decoded frame:

| field | meaning |
|---|---|
| `command` | `SEND`, `SUBSCRIBE`, `MESSAGE`, … |
| `headers` | the headers as received |
| `body` | the raw body, always a `Buffer` |

A handler never has to parse a frame: the codec did that before the injector was touched, and a
malformed one never reaches a handler at all — it raises a protocol error and runs `@OnStompError`.

## Next

- [Controllers and handlers](controllers.md) — the six handlers
- [Usage](usage.md) — destinations, wildcards and the hub
- [Quick start](quick-start.md) — a client that connects