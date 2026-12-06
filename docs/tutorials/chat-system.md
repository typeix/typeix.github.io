---
template: main.html
title: Tutorial - Chat system
description: >-
  A deep dive into the chat-system starter: one ChatPolicy gate for HTTP and STOMP, per-connection
  socket controllers, cookie/bearer/passcode identity in three places, an Artemis relay, and a
  sixteen-module browser client.
---

# Chat system

Source: [`chat-system`](https://github.com/typeix/resty-starters/tree/master/chat-system)

The most complete starter in the set. It is a working chat application — registration, login, public and
private channels, private threads, live messages — and it is the only one that combines four things at once:
a REST API, server-rendered pages, a WebSocket transport, and a message broker.

The interesting part is not the chat. It is that **one authorisation rule serves three transports**, and that
a message is persisted *before* it is published.

## What it demonstrates

| Concept | Where |
|---|---|
| REST authentication with a bearer token | [`@SecurityConfiguration`](https://typeix.github.io/packages/resty-security/) + `JwtTokenChecker` |
| Browser sessions with a cookie | `UiController` resolves the cookie itself |
| STOMP authentication on `CONNECT` | `ChatStompController` reads the JWT from `passcode` |
| One policy object behind all three | `ChatPolicy` |
| Per-connection DI scope | `@StompController` creates a child injector per socket |
| Store-then-publish ordering | `@Destination` handlers |
| A broker relay | `pipeStomp({relay})` against ActiveMQ Artemis |
| Server-rendered UI + ES modules | `handlebars` views, `public/js/` |

## Project layout

```text
src
├─ bootstrap.ts                    # Database.start → pipeServer → pipeStomp → pipeSwagger
├─ application.ts                  # @SecurityConfiguration + @StompConfiguration + @RootModule
├─ config.ts                       # every knob, all with a working default
├─ security-rules.ts                # the rule list for the HTTP surface
├─ data-store
│  ├─ database.ts                  # process-wide DataSource, started before pipeServer
│  ├─ datasource.ts                # entities/migrations passed as classes
│  ├─ entities/                     # chat_users, chat_channels, chat_threads, chat_messages, …
│  └─ migrations/1733500000000-ChatSchema.ts
├─ services
│  ├─ chat-policy.service.ts        # ← the single gate
│  ├─ users.service.ts             # registration, scrypt hashing
│  ├─ channels.service.ts          # ChannelMembership + ChannelsService
│  ├─ threads.service.ts           # ThreadMembership + ThreadsService
│  ├─ messages.service.ts          # persist, read, and the wire shape
│  └─ tokens.service.ts            # JWT issue/verify
├─ controllers                    # auth, channels, threads, health, ui, assets
├─ stomp/chat.stomp-controller.ts  # @OnConnect, @OnSubscribe, @Destination
└─ ui/                             # handlebars engine, form parsing, cookies, asset version

views                                public/js
├─ login.hbs   register.hbs          ├─ main.js
├─ chat.hbs                          ├─ app/    application, chat-store
└─ partials/layout.hbs               ├─ core/   dom, api-client, stomp-transport, toast-host
                                     ├─ model/  avatar, formatter, timeline
public/chat.css  (Slate design)      └─ ui/     view + five region classes
```

## Boot order

Three steps, and the order is load-bearing three times:

```ts
async function bootstrap() {
  const server = createServer();
  await Database.start({runMigrations: true});   // 1
  await pipeServer(server, Application);         // 2
  await pipeStomp(server, Application, relay);   // 3
  await pipeSwagger(server, Application, {path: "/docs"});
  server.listen(Number(process.env.PORT ?? 8080));
}
```

1. **The database starts before `pipeServer`.** `application.ts` provides the handle as
   `{provide: DataSource, useFactory: () => Database.get()}`. A synchronous factory is required because
   `@SecurityConfiguration`'s authenticator factory is called by the sync injector, which does not await —
   so an `async` factory there would hand the chain a promise.
2. **`pipeServer`** builds the injector and installs the security chain.
3. **`pipeStomp`** attaches the transport to that same injector, which is why the STOMP controller can
   inject `MessagesService` and `ChatPolicy`.

## Identity, three ways

The same `Identity` type arrives through three different channels, and each one needs a different answer
because each transport has a different convention:

| Transport | Credential | Where it is read | Failure looks like |
|---|---|---|---|
| REST API | `Authorization: Bearer <jwt>` | the security chain | `401` JSON |
| Rendered pages | `chat_token` cookie | `UiController.sessionOf()` | `302` to `/login` |
| STOMP | `passcode` header on `CONNECT` | `ChatStompController.connect()` | connection closed |

The cookie exists because a browser cannot attach an `Authorization` header to a page navigation, and the
`passcode` header exists because STOMP has no `Authorization` convention for WebSockets.

!!! note "Why the pages are `allow()`"

    `security-rules.ts` allows `/`, `/login`, `/register`, `/logout`, `/chat` and `/assets/**`. A page
    authenticates with a cookie, so the chain would see an anonymous request and answer `401` — and a
    browser would render that error body as plain text. `UiController` resolves the cookie itself and
    redirects instead, which is the right shape for a page and the wrong one for an API.

## The schema

Six tables, all prefixed `chat_` because this starter shares the `typeix` database with
`api-typeorm-sql`, whose migration already owns a table named `user`.

```text
chat_users              id, username (unique), displayName, passwordHash, createdAt
chat_channels           id, slug (unique), name, visibility, ownerId
chat_channel_members    channelId, userId, role            ← unique (channelId, userId)
chat_threads            id, channelId, title, visibility, createdById
chat_thread_members     threadId, userId                   ← unique (threadId, userId)
chat_messages           id, channelId?, threadId?, authorId, body, createdAt
```

One detail is worth copying: membership is a table, not a column. `visibility` decides the *default*, the
membership table decides the *exception*, and the two are queried separately.

`chat_messages` carries a check constraint that makes the "one owner" rule the database's job:

```sql
CHECK (("channelId" IS NULL) <> ("threadId" IS NULL))
```

A message belongs to a channel **or** a thread, never both and never neither. A service bug cannot produce a
row that no read path finds.

## One gate, three callers

`ChatPolicy` is deliberately the only place that answers "may this caller read this?":

```ts
async canReadChannel(channel, userId): Promise<boolean> {
  if (!channel || !userId) return false;
  return channel.visibility === "public" || await this.channelsService.isMember(channel.id, userId);
}

async canReadThread(thread, userId): Promise<boolean> {
  if (!thread || !userId) return false;
  if (thread.visibility === "private") {
    return this.threadsService.isMember(thread.id, userId);   // exactly its member list
  }
  return this.canReadChannel(await this.channelsService.findById(thread.channelId), userId);
}
```

Two rules compose, in both directions:

| | public channel | private channel |
|---|---|---|
| **public thread** | anyone identified | channel members only |
| **private thread** | **thread members only** | thread members only |

A private thread inside a public channel stays private; a public thread inside a private channel stays
restricted. Both directions are pinned by `src/services/chat-policy.spec.ts`.

The three callers are:

- `ChannelsController` / `ThreadsController` — via `assertReadChannel` / `assertReadThread`;
- `@OnSubscribe` — via `canSubscribe(destination, userId)`;
- `@Destination` — the send handlers call the same asserts before writing.

That is the whole point. Duplicating the rule in three places is how a chat system leaks a private thread:
one guard drifts from the others and the leak is invisible until somebody finds it.

`canSubscribe` maps a destination back to a resource:

```ts
/^\/topic\/channel\.(\d+)$/   → canReadChannel
/^\/topic\/thread\.(\d+)$/    → canReadThread
anything else                 → false
```

Unrecognised destinations are refused rather than allowed, so a topic nobody thought about cannot become a
way in.

## The STOMP controller

```ts
@Injectable()
@StompController({path: "/stomp"})
export class ChatStompController {

  @Inject() private link: StompLink;      // this client's socket
  @Inject() private hub: StompHub;        // processes outbound publishes
  @Inject() private messages: MessagesService;
  @Inject() private policy: ChatPolicy;
```

One instance per connection, created in a child injector. `this.link` is that socket; `this.link.attributes`
is that connection's state, which is where the authenticated user id lives.

**Authentication is the `CONNECT` frame.** A rejected token throws before any subscription exists:

```ts
@OnConnect()
async connect(@FrameHeaders() headers: Record<string, string>): Promise<object> {
  const token = (headers.passcode ?? "").replace(/^Bearer\s+/i, "").trim();
  const identity = await this.tokens.verify(token);
  if (!identity) throw new RouterError("chat: invalid or missing passcode", 401);
  const user = await this.users.findById(TokensService.userIdOf(identity));
  if (!user) throw new RouterError("chat: unknown user", 401);
  this.link.identity = identity;
  return {uid: user.id, username: user.username};
}
```

**Authorisation on read is `@OnSubscribe`.** Returning `false` refuses the subscription, so a client that
guesses a destination learns nothing — it never receives a frame for it:

```ts
@OnSubscribe("/topic/**")
async guard(@FrameHeader("destination") destination: string): Promise<boolean> {
  const allowed = await this.policy.canSubscribe(destination ?? "", this.uid());
  if (!allowed) this.logger.warn({destination, uid: this.uid()}, "chat subscription refused");
  return allowed;
}
```

**Writing persists first, then publishes:**

```ts
@Destination("/app/channel/<id>/messages")
async sendToChannel(@FrameParam("id") id: string, @FrameBody("utf8") raw: string): Promise<void> {
  const channelId = Number(id);
  const uid = this.uid();
  await this.policy.assertReadChannel(channelId, uid);
  const message = await this.messages.postToChannel(channelId, uid, this.bodyOf(raw));
  this.hub.publish(ChatPolicy.channelDestination(channelId), await this.messages.viewOf(message));
}
```

That order matters more than it looks. A subscriber receives the **persisted row**, mapped by
`MessagesService.viewOf`, so a live frame and a later `GET …/messages` cannot disagree about what happened.
Publishing first and saving second would let a message appear on screen and then vanish from history.

## Destinations

| Frame | Destination | Effect |
|---|---|---|
| `SUBSCRIBE` | `/topic/channel.<id>` | live channel messages, guarded by channel visibility |
| `SUBSCRIBE` | `/topic/thread.<id>` | live thread messages, guarded by thread membership |
| `SEND` | `/app/channel/<id>/messages` | persist → publish to `/topic/channel.<id>` |
| `SEND` | `/app/thread/<id>/messages` | persist → publish to `/topic/thread.<id>` |

A client connects with the JWT as the STOMP `passcode`:

```js
const client = new StompJs.Client({
  brokerURL: "ws://localhost:8080/stomp",
  connectHeaders: {login: "ada", passcode: jwt},
  reconnectDelay: 5000,
  heartbeatIncoming: 0,
  heartbeatOutgoing: 0
});
```

## In-process hub or broker

`pipeStomp` takes an optional relay. With one, the broker owns topics and queues: a message survives a restart
of the process and reaches every instance. Without one, `StompHub` keeps them in memory, which is enough for
one process and is what the tests use.

```ts
await pipeStomp(server, Application, relayEnabled() ? {
  relay: {url: "stomp://localhost:61613", login: "artemis", passcode: "artemis", reconnectDelay: 1000}
} : {});
```

`STOMP_RELAY_URL=off` selects the in-process hub. The repository's `docker-compose.yml` provides the broker:

```shell
docker compose up -d --wait postgres activemq
```

!!! warning "The relay is not optional at boot"

    With a relay configured, `pipeStomp` **rejects** if the broker is unreachable and the application does not
    start. That is deliberate: a chat service that silently stops delivering is worse than one that refuses to
    boot.

## Running it

```shell
cd resty-starters
docker compose up -d --wait postgres activemq
cd chat-system
npm install
npm start                      # http://localhost:8080/
```

Open the page, register, pick a channel. The composer publishes over STOMP; the message is written to Postgres
first, so a reload still shows it.

| Variable | Default | Purpose |
|---|---|---|
| `PORT` | `8080` | HTTP + WebSocket port |
| `DB_HOST` / `DB_PORT` / `DB_USER` / `DB_PASSWORD` / `DB_NAME` | `localhost` / `5432` / `postgres` / `admin` / `typeix` | Postgres |
| `JWT_SECRET` | a demo value | **override in any real deployment** |
| `STOMP_PATH` | `/stomp` | WebSocket path |
| `STOMP_RELAY_URL` | `stomp://localhost:61613` | broker relay, or `off` for the in-process hub |
| `STOMP_RELAY_LOGIN` / `STOMP_RELAY_PASSCODE` | `artemis` / `artemis` | relay credentials |

## The browser client

Sixteen ES modules in four layers, loaded with `<script type="module">`. No bundler, no build step.

```text
main.js → app/ → ui/ → model/ → core/
```

Imports point one way: `ui/` may import `model/`, never the reverse, and only `application.js` imports from
`ui/`. That is asserted by a test rather than left to convention.

Three decisions carry it:

**State is observable.** `ChatStore extends EventTarget`. A setter emits `selection` / `connection`;
`Application` is the only listener. Re-selecting the same conversation is a no-op, so a redundant click cannot
trigger a refetch.

**Views have a lifecycle.** `View extends EventTarget` passes `this.signal` — from an `AbortController` — to
every `addEventListener`, so `destroy()` detaches them all at once. Views *emit* intents (`select`, `send`,
`create-thread`) and never call the API or the transport.

**Effects are cancellable and coalesced.** Opening a conversation aborts the previous history request, so a
slow response cannot paint over a newer selection. Live frames are queued into one `requestAnimationFrame`, so
ten messages arriving together cost one layout pass.

The visual layer is the **Slate** design system ported from `demo.html`: `public/chat.css` is that file's
stylesheet verbatim, and everything the demo did not need lives in a clearly separated "application additions"
section at the bottom.

## Tests

```bash
npm test          # 27 unit: ChatPolicy matrix, token signing and verification
npm run test:e2e  # 64 e2e: REST, access control, STOMP, rendered UI, assets
npm run test:cov  # 90% gate on the pure logic
```

| Block | Covers |
|---|---|
| `registration and login` | validation rules, duplicate names, wrong passwords, forged tokens |
| `channels` | private visibility, owner-only membership, slug rules |
| `threads` | private threads, member lists, channel access requirement |
| `ui` | both auth pages, cookie session, escaping, Slate shell, ES modules, asset headers |
| `stomp` | connect, subscribe, send, refusals, persistence |

Two testing properties are worth copying:

**The e2e suite runs with `STOMP_RELAY_URL=off`** (`test/env.js`), so it needs no broker. The relay path is
verified manually against the compose Artemis instance.

**One class of CSS bug is checked without a browser.** `keeps every absolute pseudo-element inside a
positioned ancestor` reads the shipped stylesheet and asserts two invariants: no rule declares
`position:static`, and every `::before`/`::after` with `inset:` belongs to a positioned base. A real
`getComputedStyle` check cannot see that class of bug, because it is about layout rather than computed values.

## Pitfalls

Each of these produced a real defect while the starter was built, and each one is invisible in a code review.

**Class emit order matters.** `ChannelsService` injects `ChannelMembership`. If the membership class is declared
*below* the service in the same file, the emitted `__metadata("design:type", …)` runs while the module is still
evaluating and the import throws `Cannot access 'ChannelMembership' before initialization`. Declare the
membership class first.

**`@SecurityConfiguration` resolves factory arguments positionally** from `shared_providers`, not by name.
Putting the `DataSource` first hands the factory a `DataSource` where it expects an authenticator, and the
symptom is `authenticator.add is not a function`.

**A route rule that lets a guest through turns a method-guard denial into `403`.** With
`method != 'DELETE' or may(...)`, an anonymous read reaches the guard and answers `403` instead of `401`, so a
client cannot tell "log in" from "not allowed". Add `identified()` to the rule.

**resty does not parse request bodies.** A `POST` handler receives the raw `IncomingMessage`. This starter has
two readers: `json-body.ts` for the JSON API and `form-body.ts` for HTML forms, which cannot send
`application/json`.

**`position:static` on an element with an absolute `::after` creates a full-page overlay.** Slate's `.logo`
carries `position:relative; overflow:hidden` so its glossy `::after` paints inside a 30-pixel box. Overriding
the position to `static` made `inset:0` resolve against the viewport: a 45%-white gradient covered the whole
auth page, invisible against the white card but swallowing every click. The Sign in button stopped responding
and the cursor never became a pointer, while `getComputedStyle` still reported `cursor: pointer`.

**A cached stylesheet makes a shipped fix look like it was never applied.** Pages and `/assets/**` are served
`Cache-Control: no-cache`, and the stylesheet is linked as `/assets/chat.css?v=<mtime>`
(`src/ui/asset-version.ts`). Without that, a CSS change is invisible until a hard reload.

**Affordances are also inlined.** `views/partials/layout.hbs` carries a small `<style>` block with only the
cursor, `pointer-events` and underline declarations, so a control still looks clickable if the external
stylesheet fails to load. It contains no layout property, so the design system stays authoritative.

**A STOMP connection keeps `server.close()` from ever completing.** Upgraded sockets are not closed by
`closeAllConnections()`, so the e2e `afterAll` destroys the sockets it tracked; otherwise the hook times out.

**An idle relay session breaks after about 60 seconds.** `StompClient` writes a `heart-beat` header when one is
configured but never emits heartbeat frames, so Artemis closes the session on its connection TTL, and on
reconnect the relay re-sends `SUBSCRIBE` with the previous id, which Artemis rejects with
`There already is a subscription for: session-1:sub-0`. Heartbeat is therefore left at `0,0` on both
`@StompConfiguration` and the relay. Active conversations are unaffected; a session idle for a minute is not.

## Where to go next

- [STOMP over WebSockets](../documentation/websockets/stomp.md) — the protocol and the transport options
- [Security quick start](../documentation/security/quick-start.md) — the chain in its smallest form
- [Rules](../documentation/security/rules.md) — the rule grammar used by `security-rules.ts`
- [Modules and the dependency graph](../documentation/fundamentals/modules-and-dependency-graph.md) — `exports`, `shared_providers`, and why order matters
- [Securing a REST API](api-resty-security.md) — the security starter, without the chat domain
