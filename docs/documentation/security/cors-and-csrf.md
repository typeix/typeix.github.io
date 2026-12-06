---
template: main.html
title: CORS and CSRF
description: >-
  Cross-origin requests and cross-site request forgery protection in resty-security: the cors and csrf options, what
  the server writes, how a preflight is answered, and the client-side code that echoes the token.
---
# CORS and CSRF

Two problems that look similar and are not. CORS decides **which origins may read a response**; CSRF decides
**whether a state-changing request was really made by the user**. Neither is authorization — `@Guard` still decides who
gets data.

Both are declared on `@SecurityConfiguration`, next to the rules:

```ts
@SecurityConfiguration({
  cors: {origins: ["https://app.example.com"], credentials: true},
  csrf: {cookie: {name: "csrf", secure: true}},
  guards: guards => guards.anyRequest("identified()")
})
@RootModule({shared_providers: [], controllers: [ArticlesController]})
class Application {}
```

The bootstrap does not change: `pipeServer(server, Application)` still takes no options, because the decorator publishes
the chain through module metadata.

## CORS

### The smallest configuration that works

```ts
@SecurityConfiguration({
  cors: {origins: ["https://app.example.com"]},
  guards: guards => guards.anyRequest("allow()")
})
```

A browser on `https://app.example.com` may now read the response. Every other origin gets `Vary: Origin` and nothing
else, so the browser withholds the body — which is the intended signal, not an error to work around.

### Allowing several origins, or a family of them

```ts
@SecurityConfiguration({
  cors: {
    origins: [
      "https://app.example.com",
      "https://admin.example.com",
      /^https:\/\/preview-[a-z0-9]+\.example\.com$/
    ]
  },
  guards: guards => guards.anyRequest("identified()")
})
```

A `RegExp` entry is tested against the full origin, so anchor it with `^…$`. Calling `allowsOrigin` from application
code uses the same matcher:

```ts
import {allowsOrigin} from "@typeix/resty-security";

allowsOrigin({origins: ["https://app.example.com"]}, "https://app.example.com");   // true
```

### Cookies and `Authorization`

A credentialed request needs `credentials: true`, and then the origin **must be listed explicitly**:

```ts
@SecurityConfiguration({
  cors: {
    origins: ["https://app.example.com"],   // "*" throws here
    credentials: true
  },
  guards: guards => guards.anyRequest("identified()")
})
```

```text
@SecurityConfiguration: cors origins must be an explicit list when credentials is true
```

The refusal is at declaration, because `*` combined with credentials means "any site may send cookies" and a browser
rejects `Access-Control-Allow-Origin: *` on a credentialed response anyway. With `credentials: true` the origin is
echoed back, and `access-control-allow-credentials: true` is added.

### Methods, headers and exposed headers

```ts
@SecurityConfiguration({
  cors: {
    origins: ["https://app.example.com"],
    methods: ["GET", "POST", "PATCH", "DELETE"],
    headers: ["content-type", "authorization", "x-tenant"],
    exposeHeaders: ["x-total-count", "x-page"],
    maxAge: 600
  },
  guards: guards => guards.anyRequest("identified()")
})
```

`exposeHeaders` is what a browser needs before script can read a custom response header. Without it a `fetch` cannot
see `x-total-count`, even though the request succeeded.

`maxAge` is how long the browser may cache the preflight, in seconds. A large value spares one `OPTIONS` per request
but means a changed policy takes effect only after it expires.

### What the server writes

| Request | Headers |
|---|---|
| no `Origin` | none — same-origin or a non-browser client |
| allowed origin, simple request | `access-control-allow-origin`, `vary: origin` |
| allowed origin, preflight | the above plus `allow-methods`, `allow-headers`, `max-age` |
| rejected origin | `vary: origin` only |

| Detail | Why it is that way |
|---|---|
| `credentials: true` echoes the origin | a browser refuses `*` on a credentialed request |
| `Vary: Origin` always, even for a rejected origin | a shared cache must not serve one origin's response to another |
| `Vary` is **appended**, not replaced | it is a list; overwriting drops what a compression or proxy layer set |
| headers appear on `401` and `403` | otherwise the client sees a network error instead of the status |
| headers do **not** appear on `404` | the router answers before the chain runs — see below |

### Preflight, and why it needs its own rule

A preflight is an `OPTIONS` request that no route claims: `OPTIONS /articles` against a `GET /articles` route. The
router matches methods strictly, so it answers `404` before any interceptor runs — a CORS layer inside the chain alone
would never see the preflight, and the browser would never send the real request.

`@SecurityConfiguration({cors})` therefore also registers a `CorsPreflightRule` on the router, in the `OPTIONS` bucket:

| Request | Result |
|---|---|
| real preflight, allowed origin | `204` with the headers |
| real preflight, rejected origin | `403` without `allow-origin` |
| `OPTIONS` without `Origin` **and** `Access-Control-Request-Method` | not claimed; the request continues |

The last row is what keeps an application's own handler working:

```ts
@Controller({path: "/articles"})
class ArticlesController {
  /** a plain OPTIONS is not a preflight, so this still answers it */
  @OPTIONS()
  options(): object {
    return {methods: ["GET", "POST"]};
  }
}
```

Try it with `curl`:

```bash
# allowed origin: 204 with the echo
curl -i -X OPTIONS http://localhost:3000/articles \
  -H "Origin: https://app.example.com" \
  -H "Access-Control-Request-Method: POST"

# rejected origin: 403, no allow-origin
curl -i -X OPTIONS http://localhost:3000/articles \
  -H "Origin: https://evil.example.com" \
  -H "Access-Control-Request-Method: POST"
```

### The `404` caveat

An unknown path answers `404` from the router, before the chain, so it carries **no** CORS header and a browser reports
a network error rather than the status. If script must see that status, register an `@OnError` handler and set the
headers there.

## CSRF

Two independent checks, because either alone has a hole:

- **`Origin` / `Referer`** catches a cross-site form POST without any token — the classic attack.
- **Double-submit token** catches a request that reaches the browser on a path where `Origin` is absent or stripped.

### Enabling it

```ts
@SecurityConfiguration({
  csrf: {},
  guards: guards => guards.anyRequest("identified()")
})
```

That is the whole default: a `csrf` cookie (`SameSite=Lax`, readable by script), a `x-csrf-token` header, and protection
of `POST`, `PUT`, `PATCH` and `DELETE`.

### Configuring the cookie and the header

```ts
@SecurityConfiguration({
  csrf: {
    cookie: {
      name: "csrf",
      sameSite: "lax",
      secure: true,      // https only
      path: "/",
      maxAge: 7200
    },
    header: "x-csrf-token",
    methods: ["POST", "PUT", "PATCH", "DELETE"],
    tokenLength: 32
  },
  guards: guards => guards.anyRequest("identified()")
})
```

`httpOnly` must stay `false` — the page has to read the cookie to echo it. That is not a weakening: the token is only
usable together with the cookie, and an attacker who can read the cookie can already read the page.

### Narrowing what is protected

```ts
@SecurityConfiguration({
  /** only uploads and deletes need a token; a JSON API with bearer auth does not */
  csrf: {methods: ["POST", "PUT", "DELETE"]},
  guards: guards => guards.anyRequest("identified()")
})
```

A method not in the list is never checked, so this is the switch to turn CSRF off for `GET`-only routes it could not
have protected anyway.

### How a request is judged

| Request | Result |
|---|---|
| safe method (`GET`, `HEAD`) | issues the cookie when absent, never checked |
| state-changing, cross-site `Origin` | `403` `Forbidden: cross-origin request from "…"` |
| state-changing, no `Origin` and no `Referer` | `403` `Forbidden: missing origin` |
| state-changing, no token header | `403` `Forbidden: missing csrf token` |
| state-changing, token ≠ cookie | `403` `Forbidden: invalid csrf token` |
| state-changing, token = cookie | the handler runs |

The origin is checked first on purpose: a cross-site form POST carries no token at all, and reporting "missing token"
would hide the real reason.

The comparison uses `timingSafeEqual` after a length check, so a mismatch cannot be discovered byte by byte.

### A frontend on another origin

`checkOrigin` compares the request against its own `Host` header by default, which is what "same-origin" means. A SPA
served from a different host is a legitimate same-site caller, so name it:

```ts
@SecurityConfiguration({
  cors: {origins: ["https://app.example.com"], credentials: true},
  csrf: {
    allowedOrigins: ["https://app.example.com"],
    cookie: {name: "csrf", secure: true, sameSite: "none"}
  },
  guards: guards => guards.anyRequest("identified()")
})
```

`sameSite: "none"` is what a cross-site cookie needs, and it requires `secure: true`.

### Turning the origin check off

```ts
@SecurityConfiguration({
  /** a native client sends no Origin at all; the token alone carries the protection */
  csrf: {checkOrigin: false},
  guards: guards => guards.anyRequest("identified()")
})
```

## Client side

### Reading the token and echoing it

```ts
function csrfToken(): string {
  const entry = document.cookie
    .split("; ")
    .find(row => row.startsWith("csrf="));
  return entry === undefined ? "" : decodeURIComponent(entry.split("=")[1]);
}

await fetch("/articles", {
  method: "POST",
  headers: {"content-type": "application/json", "x-csrf-token": csrfToken()},
  body: JSON.stringify({title: "hello"})
});
```

### With `axios`

```ts
import axios from "axios";

axios.defaults.withCredentials = true;

axios.interceptors.request.use(config => {
  const method = (config.method ?? "get").toUpperCase();
  if (["POST", "PUT", "PATCH", "DELETE"].includes(method)) {
    config.headers["x-csrf-token"] = csrfToken();
  }
  return config;
});
```

### Serving the token explicitly

Reading `document.cookie` fails when the cookie is scoped to a path the page cannot see, or when the API is served from
a different host. Expose the value through an endpoint instead: `csrfTokenOf` reads the cookie the request already
carries and issues one when it is absent, and the chain writes the matching `set-cookie` for a safe method — so the two
always agree.

```ts
import {Controller, GET, Inject} from "@typeix/resty";
import {IncomingMessage} from "http";
import {CsrfConfig, csrfTokenOf, parseCookies} from "@typeix/resty-security";

@Controller({path: "/session"})
class SessionController {
  @Inject() request: IncomingMessage;

  /** the same policy the chain uses; keep the cookie config in one place */
  private readonly policy: CsrfConfig = {cookie: {name: "csrf"}};

  @GET("/csrf")
  csrf(): object {
    const cookies = parseCookies(this.request.headers.cookie);
    return {token: csrfTokenOf(this.policy, cookies).token};
  }
}
```

A `GET` is a safe method, so the chain already issues the cookie when the request arrives without one — the endpoint
only has to report the value the browser now holds.

The simpler form, without a dedicated endpoint, is to let the client call any safe endpoint first and read the cookie
the response set with `credentials: "include"`.

### A complete SPA setup

Server:

```ts
@SecurityConfiguration({
  cors: {origins: ["https://app.example.com"], credentials: true},
  csrf: {
    allowedOrigins: ["https://app.example.com"],
    cookie: {name: "csrf", secure: true, sameSite: "none", maxAge: 7200}
  },
  authenticator: (store: UsersStore, authenticator: DefaultAuthenticator) => authenticator
    .add(new LoginChecker(store, new ScryptPasswordHasher())),
  guards: guards => guards
    .match("/auth/login", "allow()")
    .anyRequest("identified()")
})
@RootModule({shared_providers: [UsersStore, DefaultAuthenticator], controllers: [ArticlesController]})
class Application {}
```

Browser:

```ts
/** 1. a safe request first: it issues the csrf cookie */
await fetch("https://api.example.com/session/me", {credentials: "include"});

/** 2. the state-changing request echoes it */
await fetch("https://api.example.com/articles", {
  method: "POST",
  credentials: "include",
  headers: {"content-type": "application/json", "x-csrf-token": csrfToken()},
  body: JSON.stringify({title: "hello"})
});
```

## Testing

Both policies are observable over real http, so the assertions are ordinary status and header checks.

```ts
import {createServer, request} from "http";
import {pipeServer} from "@typeix/resty";

const server = createServer();
await pipeServer(server, Application);
await new Promise<void>(resolve => server.listen(0, () => resolve()));
const port = (server.address() as AddressInfo).port;

/** the preflight a browser would send */
const preflight = await call(port, "OPTIONS", "/articles", {
  origin: "https://app.example.com",
  "access-control-request-method": "POST"
});
expect(preflight.status).toBe(204);
expect(preflight.headers["access-control-allow-origin"]).toBe("https://app.example.com");

/** a state-changing request with no token */
const denied = await call(port, "POST", "/articles", {host: "api.example.com"});
expect(denied.status).toBe(403);
expect(denied.body.message).toMatch(/missing origin/);
```

The package suite uses the same shape: `src/http/cors-http-spec.ts`, `csrf-http-spec.ts` and the unit specs beside
each module.

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| preflight answers `404` | the request carried no `Origin` or no `Access-Control-Request-Method` | it is not a preflight; send it as a browser would |
| preflight answers `403` | the origin is not in `origins` | add it, or use a `RegExp` for a family |
| browser hides the body of a `401` | headers missing on the denial | they are set — check that the request carries `Origin` at all |
| cookies not sent | `credentials: true` missing, or the cookie is `SameSite=Lax` on a cross-site call | enable credentials and use `sameSite: "none"` with `secure: true` |
| `origins must be an explicit list` at boot | `origins: "*"` with `credentials: true` | list the origins |
| every `POST` answers `403 missing origin` | a client that sends neither `Origin` nor `Referer` | set `checkOrigin: false`, or `allowedOrigins` |
| token rejected although the cookie is there | the header name differs | match `csrf.header` |
| `document.cookie` is empty | the cookie is scoped to another path or host | serve the token from an endpoint, or widen `cookie.path` |

## What these do not do

!!! warning "CORS is not authorization"

    It tells a browser whether to hand a response to script. `curl`, a server-side client and a native app ignore every
    header above. `@Guard` still decides who gets data.

!!! warning "CSRF protection is one layer"

    - `SameSite=Lax` already blocks the classic cross-site form POST in every current browser. Set it, and this layer is
      the second line rather than the first.
    - A **synchronizer token** needs server-side session state, which typeix has no store for. This is a double-submit
      plus origin check, not a session-bound token.
    - No CSRF scheme survives same-site XSS — that is a CSP and output-encoding problem.

## Next

- [Rules](rules.md) — `@Guard` is what actually decides access
- [Credentials](credentials.md) — where the identity comes from
- [Protecting every endpoint](protecting-endpoints.md) — the pipeline the chain sits in
