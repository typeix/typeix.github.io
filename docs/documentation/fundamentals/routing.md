---
template: main.html
title: Routing
description: >-
  How a request becomes a handler call: path syntax and placeholders, the regular expressions behind
  them, match order, method dispatch, proxy-aware URL parsing, and the traps that make a route never
  match.
---

# Routing

Routing in Typeix is a **first-match walk over regular expressions**. One `RouteParser` per route
compiles the declared path into a single anchored regex, and the first rule whose regex matches *and*
whose method matches wins.

There is a fast candidate index in front of that walk. Since Typeix 10.2.0 the router groups rules by
method and builds a segment-prefix trie over their literal-safe leading segments; a request collects the
candidates along its pathname and merges them back in registration order before running the regexes. The
index only **narrows** candidates — it never decides a match, so regex templates (`<id:\d+>`, `*`),
custom `IRoute` implementations and declaration order behave exactly as before.

That is a short enough model to hold in your head, and it is also the source of every surprising
behaviour in this section. The rules are exact, not approximate — once you know the compile step, you can
predict any match.

## The two layers

| Layer | Owns | Package |
|---|---|---|
| `@Controller` / `@GET` / `PathParam` | declaring routes and binding parameters | `@typeix/resty` |
| `Router`, `RouteRule`, `RouteParser` | matching and dispatch | `@typeix/router` |

`@typeix/resty` never matches anything itself. It collects decorator metadata, joins the paths, and hands
`Router` a flat list of rules. Everything below that line is `@typeix/router`, which is usable on its own.

## Declaring routes

A path is the **controller path plus the method path**, joined segment by segment:

```ts
@Controller({path: "/users"})
class UserController {
  @GET()                    list() {}        // GET /users
  @GET("<id>")              get() {}         // GET /users/<id>
  @POST("<id>/activate")    activate() {}    // POST /users/<id>/activate
}
```

The join is `getRoutePath` in `@typeix/resty`, and it splits every segment on `/`, drops empty ones and
rejoins — which is why the leading slash on a method path is optional and a trailing slash on the
controller path is harmless. It also means a path declared as `users` (no leading slash) works, because the
controller prefix supplies it.

### The HTTP verbs

`GET`, `HEAD`, `POST`, `PUT`, `DELETE`, `CONNECT`, `OPTIONS`, `TRACE`, `PATCH`, and `OnError`. Every one
takes an optional `path` of `string | RegExp`.

`OnError` is the odd one. It registers a rule for the internal method `"@typeix:TRACE"` rather than a real
verb, and the router dispatches to it when rendering an error — see [Error dispatch](#error-dispatch).

### A `RegExp` is a path

```ts
@GET(/^\/reports\/\d{4}-\d{2}$/)
reports() {}
```

`getPath` calls `.source` on a `RegExp`, so the pattern is inserted into the parser **verbatim** — the
anchors you wrote survive, and `/^\/reports\/\d{4}-\d{2}$/` becomes `^\/reports\/\d{4}-\d{2}$` inside a new
`RegExp("^" + source + "$")`. Redundant anchors are harmless; a `/g` flag would not be.

## Path syntax

Four forms, and the differences between them are the whole subject.

| Pattern | Compiles to | Matches |
|---|---|---|
| `/users` | `^\/users$` | exactly `/users` |
| `/users/<id>` | `^\/users\/([\s\S]+)$` | `/users/anything`, **slashes included** |
| `/users/<id:\d+>` | `^\/users\/(\d+)$` | `/users/42` only |
| `*` | `^([\s\S]+)$` | everything, captures nothing |

The whole pattern is anchored with `^` and `$`. There is **no** partial or prefix matching, which is why
`/users` does not match `/users/` and `/health` does not match `/health/deep`.

A path must start with `/`, `*`, or be falsy — anything else throws at construction:

```
Url must start with / or it has to be * which match all patterns
```

### Placeholders capture greedily, across slashes

This is the single most surprising rule, and it bites everyone once:

```ts
@GET("<id>") get() {}      // GET /users/42/orders  ->  id === "42/orders"
```

An unqualified `<id>` becomes `([\s\S]+)`, which is greedy and crosses `/`. It is **not** "one segment".
`/users/<id>` matches `/users/42/orders` with `id = "42/orders"`.

Two consequences:

- A trailing slash makes a bare placeholder fail. `/users/<id>` does **not** match `/users/` — the capture
  needs at least one character.
- A greedy placeholder shadows every later route that could have matched the same URL.

### Constrain it when it matters

```ts
@GET("<id:\\d+>")              get() {}   // digits only
@GET("<id:([\\w-]+)>")         get() {}   // no slash, so /orders/stats is reachable
@GET("<v:(v[0-9]+)>")          get() {}   // an anchored group, used verbatim
```

Three shapes the parser distinguishes:

- **`<name:pattern>`** — `pattern` is used verbatim as the capture group.
- **`<name:(…)>`** — if the pattern already starts with `(` and ends with `)`, it is wrapped **once**;
  otherwise the parser adds the parentheses for you.
- **`<pattern>`** — no name, and the key becomes the pattern text itself.

The constrained form is what makes a mixed static/param API work. `kafka-resty` needs it, and the order is
the point:

```ts
@Controller({path: "/orders"})
class OrdersController {
  @GET("<id>/consumed")   consumed() {}           // a literal tail keeps it off /stats
  @GET("/stats")          stats() {}              // static beats the placeholder below
  @GET("<id:([\\w-]+)>") published() {}           // declared last — it is the catch-all
}
```

`published` is last because it is the catch-all, and it is constrained so that `/orders/stats` can never
reach it. Swap the last two lines and `/orders/stats` is served by `published` with `id = "stats"`.

### `<>` is not a wildcard

Worth stating because it reads like one. The placeholder regex is `/<((\w+):)?([^>]+)>/`, and the name
group requires `\w+` before a colon — so `<>` **does not parse as a placeholder at all**. It stays a
literal `<>` in the pattern and matches only the URL `/files/<>`:

```ts
@GET("/files/<>")   // matches the literal URL "/files/<>" and nothing else
```

Use `<name>` or `*`. For "any remaining path", `*` is the form that means it.

### Static text is not escaped

A literal path is inserted into the regex as-is, so metacharacters keep their meaning:

```ts
@GET("/a.b")   // matches "/axb" — the dot is still "any character"
```

Escape what you mean literally: `/a\\.b`.

### Multiple placeholders

```ts
@GET("/x/<a>/y/<b>")   // /x/1/y/2 -> {a: "1", b: "2"}
```

Each capture gets an index into the match array, and `getParams` walks the declared variables in order.
Because captures are greedy, the first one can swallow text that a later segment should have matched —
the same shadowing problem as above.

## Match order: first rule wins

`Router#parseRequest` walks the candidate rules in **declaration order** and returns the first match:

```ts
for (const route of routes) {
  const result = await route.rule.parseRequest(uri, method, headers);
  if (isObject(result)) { … return result; }
}
```

The candidate list comes from the per-method route index, which preserves declaration order when merging
buckets — so the rule order below is still the whole story.

There is no specificity scoring. Two controllers that differ only in the order of the same two routes:

```ts
/** the constrained route is declared first */
@Controller({path: "/tight"})
class TightFirst {
  @GET("<id:([\\w-]+)>") get()   { return "TIGHT"; }
  @GET("<id>")          greedy() { return "GREEDY"; }
}

/** the same two routes, in the other order */
@Controller({path: "/loose"})
class LooseFirst {
  @GET("<id>")          greedy() { return "GREEDY"; }
  @GET("<id:([\\w-]+)>") get()   { return "TIGHT"; }
}
```

Measured against a running server:

| URL | `/tight` | `/loose` |
|---|---|---|
| `/tight/42` · `/loose/42` | `TIGHT:42` | `GREEDY:42` |
| `/tight/42/orders` · `/loose/42/orders` | `GREEDY:42/orders` | `GREEDY:42/orders` |

The second row is the point: `/loose/42` never reaches `get`, so that endpoint is **dead**, not slow. The
identical code in the other order works. Nothing about the paths changed — only their order.

**Declare static and constrained routes before the placeholders that could shadow them.** This is not a
stylistic preference; it is the difference between two working endpoints and one dead one.

### The method and route indexes

The walk is normally narrowed twice: by verb and by path prefix. Every rule is grouped by method once, and
a per-method segment-prefix trie is built from each route's literal-safe leading path segments when the
rule list is resolved. Both are rebuilt whenever a rule is added, so a request only walks the candidates
under its own method and prefix — order *within* a method is preserved by merging buckets by registration
index, so the rule above still applies.

The trie only narrows the candidates. A template segment is indexed only when it is purely literal
(`[A-Za-z0-9_-]+`); `<param>`, inline regex (`<id:\d+>`), `*`, a template starting with a parameter and any
regex metacharacter such as the dot in `/v1.0/items` stop the prefix and keep that route in the
always-checked list at the node where the safe prefix ends. A custom `IRoute`, or a rule added without a
config (no method, no template), is always checked too. The regex still makes the final decision.

Both indexes are **skipped entirely** when any rule has no method, which happens if a custom rule is added
without a config. In that case the router scans the full list, keeping "first rule wins" exact rather than
risking a skipped rule.

`RouteRule#parseRequest` also checks the method before running its pattern and uses a single regex
execution per candidate: `RouteParser#match(path)` returns the params or `null`, instead of `isValid()`
followed by `getParams()` running the same regex twice.

The measurable effect (Node 26, target route registered last, `npm run bench:routing --workspace @typeix/router`):

| Routes | Scenario | Before | After |
| ---: | --- | ---: | ---: |
| 51 | static route hit | 3.37 µs | 0.61 µs |
| 201 | static route hit | 14.28 µs | 0.60 µs |
| 401 | static route hit | 29.92 µs | 0.70 µs |
| 401 | 404 unmatched path | 33.73 µs | 1.21 µs |

A rule matches only its own method, so `/users` for `GET` and `POST` are two rules, and a `DELETE` to a
`GET` path is a **404 from the walk**, not a 405.

## Parameters

`PathParam` binds a capture by name. It is an `Inject` of a token built from the name:

```ts
@GET("<id:\\d+>/partner")
getPartner(@PathParam("id") id: number) {}
```

The token is `"@typeix:param:" + name`, so the name must match the `<…>` key exactly. Values arrive as
**strings** — a numeric annotation is a hint to the injector, not a conversion you should rely on for
validation.

Two more injections come off the resolved route:

```ts
@GET("/search")
search(@ResolvedRoute() route: IResolvedRoute) {
  route.url.searchParams.get("q");   // the query string
  route.pathname;                    // the matched path
  route.params;                      // every capture
}
```

`@ResolvedRoute()` injects the `IResolvedRoute` the router set on the request injector, and
`@RouteConfig()` injects the rule's own config. `IResolvedRoute` is **type-only** — `typeof` on it is
`undefined`, which is expected and not a missing export.

There is **no `@Query` or `@Body` decorator for query strings**; `@ResolvedRoute()` is how a query
parameter is read. (`@Body()` does exist since 9.5.0, for payloads — see
[Request body](../rest/request-body.md).)

## URL parsing and proxies

`Router.parseURI` rebuilds an absolute URL before matching, because `request.url` is only a path:

```ts
Router.parseURI("/users?q=1", {host: "example.com", "x-forwarded-proto": "https"});
// {pathname: "/users", searchParams: URLSearchParams{q: 1}, protocol: "https", …}
```

Two details matter operationally:

- **The scheme comes from `x-forwarded-proto`, then `x-forwarded-protocol`**, falling back to `http`. Both
  are read with `Reflect.has`, so the header names are lowercased as Node delivers them. Without this, a
  service behind a TLS-terminating proxy reports every request as plain `http`.
- The **`Host` header** supplies the host, defaulting to `localhost`.

Only `uri.pathname` is matched. The query string, hash and host never affect routing.

## Error dispatch

When a handler throws, `Router#requestHandler` catches it, records the error under the `RouterError`
token, and **re-runs the dispatch** with the method replaced by `"@typeix:TRACE"`:

```ts
const route = await this.parseRequest(injector, request.url, !!error ? Router.ERROR : request.method, …);
```

So an `@OnError()` route is matched by path, not by verb, and it can render a different response per URL.

### The error route is matched against the original URL

The re-dispatch uses the **same** `request.url`, so the `@OnError` path has to match the URL that failed —
and it is joined like any other path. A bare `@OnError()` therefore resolves to the controller path and
matches **only that exact URL**:

```ts
@Controller({path: "/health"})
class HealthController {
  @GET()                 live() { … }   // GET /health
  @OnError()             fail() { … }   // matches /health only — not /health/deep
  @OnError("<sub>")      deep() { … }   // matches /health/<anything>
}
```

When no error rule matches, the fallback writes the **original** error message and status: the failed
error-route lookup no longer overwrites the status the first pass set — a `RouterError` keeps its own
code and any other thrown error answers **500** (since Typeix 10.0.0).

### A reused placeholder name kills the handler

This is the one that costs an hour. The request injector is created once per request and **reused** for the
re-dispatch, and every capture is bound as `@typeix:param:<name>` before the handler runs. If the error
route declares the *same placeholder name* as the route that failed, the second bind hits a token that is
already defined and the DI layer refuses it:

```
TypeError: @typeix:param:aaa is already defined in injector, value: 7
```

```ts
@Controller({path: "/users"})
class UserController {
  @GET("<id>")        get(@PathParam("id") id: string) { … }
  @OnError("<id>")    fail(@PathParam("id") id: string) { … }   // never runs
}
```

The handler body is never entered, the `TypeError` is not a `RouterError` so no status is applied, and the
client receives the original error **with a 200**. Rename the capture and it works:

```ts
@GET("<id>")        get(@PathParam("id") id: string) { … }
@OnError("<any>")   fail(@PathParam("any") any: string) { … }   // runs, any === "42/orders"
```

Use a distinct name in every `@OnError` route. The capture is still the failing request's, greedy and
slash-crossing included.

### What the client actually sees

| Original failure | Error rule matches? | Status | Body |
|---|---|---|---|
| handler throws, plain `Error` | yes | `200` | the handler's return |
| no route for the URL | yes | `404` | the handler's return |
| handler throws, plain `Error` | no | `500` | the original error |
| no route for the URL | no | `404` | the original error |
| handler throws | yes, but a **name collision** | `200` | the original error |

The status column is the part to internalise: a successful error handler does **not** reset the status that
the first pass already set, so "the handler ran" and "the status is right" are two separate questions.

## Traps, in the order they usually bite

| Symptom | Cause |
|---|---|
| A route never matches | declaration order — an earlier greedy placeholder won |
| `id` contains a slash | an unqualified `<id>` is `([\s\S]+)`, which crosses `/` |
| `<>` matches nothing | it is not a placeholder; the name group requires `\w+` |
| `/users` does not match `/users/` | the pattern is fully anchored, slashes are not optional |
| `/a.b` matches `/axb` | static text is not escaped |
| A `DELETE` to a `GET` path 404s | rules match their own method; there is no 405 |
| A param name is `undefined` | the `@PathParam` token must equal the `<…>` key exactly |
| An `@OnError` handler never runs | its path misses the original URL, or it reuses the failed route's placeholder name |
| A `200` carrying the old error body | the name-collision `TypeError` from the re-dispatch |
| A working error handler still reports `404` | the first pass set the status; a successful handler does not reset it |
| Every request looks like `http` | no `x-forwarded-proto` from the proxy |

## Testing a pattern directly

`RouteParser` is exported, and it is the fastest way to settle a matching question without booting a
server:

```ts
import {RouteParser} from "@typeix/router";

const parser = new RouteParser("/users/<id:([\\w-]+)>");
parser.isValid("/users/42");        // true
parser.getParams("/users/42");      // {id: "42"}
parser.match("/users/42");          // {id: "42"} — one regex run, null on a miss
```

`isValid`, `getParams` and `match` are public; the compiled regex is not. Reach for this before adding a
fourth route to a controller that already has three.

## Where to go next

- [Controllers](../rest/controllers.md) — decorators, provider scoping and route registration
- [Request lifecycle](request-lifecycle.md) — where routing sits between socket and handler
- [Model View Controller](model-view-controller.md) — what a handler returns
- [Request body](../rest/request-body.md) — `@Body()`, and how it documents itself in OpenAPI
- [REST and gRPC](../../tutorials/grpc-resty.md) — two routers, one module graph