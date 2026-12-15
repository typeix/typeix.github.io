---
template: main.html
title: Security usage
description: >-
  Using @typeix/resty-security: how the guard chain is installed, the order a request passes through
  it, what an identity is and where it lives, and how a rule is decided.
---
# Security usage

`@typeix/resty-security` adds two things to a resty application: a way to turn a **credential** into an
`Identity`, and a list of **rules** that decide which requests may proceed. Both are declared on the
root module, next to `@RootModule`.

The bootstrap does not change. `pipeServer(server, Application)` stays exactly as it was — the decorator
publishes the guard chain through module metadata and `pipeServer` picks it up. That is the whole design:
there is no second pipe, no wrapper and no route the chain can miss.

## Wiring

```ts
import {createServer} from "http";
import {Controller, GET, Injectable, pipeServer, RootModule} from "@typeix/resty";
import {
  DefaultAuthenticator, Guard, Identity, IdentityStore, LoginChecker,
  ScryptPasswordHasher, SecurityConfiguration, identityOf
} from "@typeix/resty-security";

@Injectable()
class UsersStore implements IdentityStore {
  async find(name: string): Promise<Identity | null> {
    return name === "ada" ? identityOf({name, grants: ["ROLE_EDITOR"]}) : null;
  }
}

@Controller({path: "/articles"})
class ArticlesController {
  @GET()
  list(): object {
    return {articles: []};
  }

  @GET("/draft")
  @Guard("inGrant('EDITOR')")
  draft(): object {
    return {draft: true};
  }
}

@SecurityConfiguration({
  authenticator: (store: UsersStore, authenticator: DefaultAuthenticator) => authenticator
    .add(new LoginChecker(store, new ScryptPasswordHasher())),
  guards: guards => guards
    .match("/health", "allow()")
    .anyRequest("identified()")
})
@RootModule({shared_providers: [UsersStore, DefaultAuthenticator], controllers: [ArticlesController]})
class Application {}

async function bootstrap() {
  const server = createServer();
  await pipeServer(server, Application);
  server.listen(3000);
}

bootstrap();
```

| `@SecurityConfiguration` does | Why it matters |
|---|---|
| builds the authenticator from a factory | the credential kinds are a list, not a subclass hierarchy |
| compiles every rule at boot | a request evaluates a lambda, it does not parse a string |
| installs one global interceptor | the chain covers **every** route, including the ones extension packages register |
| answers 401 and 403 itself | a refusal is a response, not an exception escaping the handler |

The fourth row is the one that makes this work across the framework: the chain is an application-wide
interceptor, so `pipeGraphQL`, `pipeSwagger` and `pipeAI` endpoints are covered by the same rules
without knowing the security package exists.

## Where a request passes through

```text
  request
    │
    ▼
  router ── route matched?  ── no ──▶ 404
    │ yes
    ▼
  global interceptor  ← the guard chain
    │
    ├─ a preflight OPTIONS with Origin + Access-Control-Request-Method ──▶ answered here
    │
    ├─ a rule matches the path ──▶ evaluate it
    │     ├─ false ──▶ 403, and 401 when nothing was presented
    │     └─ true  ──▶ the identity is set on the request injector
    │
    ├─ no rule matched ──▶ deny by default, unless a rule says otherwise
    │
    ▼
  controller interceptors ──▶ method interceptors
    │
    ▼
  @Body() prepare ──▶ the handler
```

Three consequences worth internalising:

- **The chain runs before the payload is read.** A request that is refused is never buffered, so a
  malformed body cannot be a side channel.
- **The identity is on the request injector,** set by the chain and read by the handler. It is not on a
  singleton service, which is why `@CurrentIdentity()` is a parameter decorator and not a property one.
  `@Guard` and `@CurrentIdentity()` also work on GraphQL resolver methods and parameters, because resolver
  injectors inherit the HTTP request injector's bindings.
- **A 404 carries no CORS headers.** The router matches methods strictly, so an `OPTIONS` against a
  `GET`-only route finds no rule at all — which is why the preflight is answered *inside* the chain,
  before routing can 404 it.

Identity resolution is defensive: an identity whose `expiresAt` has passed is rejected by `isIdentityValid` and
treated as a guest, and a credential checker that throws is caught and treated as a failed authentication. Both
answer `401` on an `identified()` rule rather than surfacing a `500` or `404`.

## Identity and grants

An `Identity` is what a credential turned into:

```ts
identityOf({name: "ada", grants: ["ROLE_EDITOR"], attributes: {tenant: "acme"}})
```

| field | meaning |
|---|---|
| `name` | who it is; what `identity.name` reads in a rule |
| `grants` | what it may do; what `inGrant(...)` and `hasGrant(...)` read |
| `attributes` | anything else the rule may read |

Reading it in a handler is a parameter decorator, because the value is set after the controller
instance is constructed:

```ts
import {CurrentIdentity, Identity} from "@typeix/resty-security";

@GET("/me")
me(@CurrentIdentity() identity: Identity): object {
  return {name: identity.name, grants: identity.grants};
}
```

!!! warning "A singleton cannot see the request identity"

    The identity lives on the **request** injector. A service injected into a controller is a singleton
    and has no path to it — pass the identity in as an argument, or take it as a parameter decorator on
    the method that needs it.

## The rule language

A rule is a small expression over the request and the identity, compiled once at boot:

| rule | decides |
|---|---|
| `allow()` | always — everyone, including nobody presented |
| `deny()` | never |
| `identified()` | the caller presented a credential that resolved |
| `guest()` | the caller did not |
| `inGrant('EDITOR')` | the identity holds one of these grants |
| `inAnyGrant('EDITOR', 'ADMIN')` | the identity holds any of these grants |
| `may('articles.write')` | the identity holds a **permission** rather than a role |
| `identity.name == 'ada'` | a named principal, by comparison |
| `header('x-tenant') == identity.attributes.tenant` | a request value against the identity |

`and`, `or` and `not` compose them, and a comparison compares two operands — a literal, `identity.*`,
a header, a query parameter or a route parameter. A role is compared with a `ROLE_` prefix unless the
application changes `rolePrefix`, so `inGrant('EDITOR')` looks for `ROLE_EDITOR`.

Rules are declared as an ordered list of path patterns, and the **first match wins**:

```ts
guards: guards => guards
  .match("/health", "allow()")
  .match("/admin/**", "inGrant('ADMIN')")
  .anyRequest("identified()")
```

`anyRequest` is the fallback. Leaving it out means a path no pattern matched is refused — deny by
default is the safe default, and an application that wants the opposite says so explicitly.

The full grammar, and what a rule may read, is in [Rules](rules.md).

## Credential kinds

An authenticator is a list of checkers, tried in order until one resolves an identity:

```ts
authenticator: (store: UsersStore, authenticator: DefaultAuthenticator) => authenticator
  .add(new LoginChecker(store, new ScryptPasswordHasher()))   // a password, at the login route
  .add(new TokenChecker(store, verify))                        // Authorization: Bearer <token>
  .add(new JwtTokenChecker(verifier))                          // the same header, signature verified
```

The package ships three checkers, and they are tried **in order** until one resolves an identity:

| checker | credential |
|---|---|
| `LoginChecker` | a user and password, posted to the login route, answered with a token |
| `TokenChecker` | a bearer token, matched against what the store issued |
| `JwtTokenChecker` | a bearer token whose signature a `JwtVerifier` checks |

Anything else — an API key in a custom header, a signed cookie, an HMAC — is a `CredentialChecker` you
write, or a rule that compares the header:

```ts
guards: guards => guards.match("/api/**", "header('x-api-key') == 'secret-key'")
```

The factory receives the injector's providers, so a checker can inject a store. [Credentials](credentials.md)
covers writing one, and [JWT](jwt.md) the signed-token case.

## What it decides for you

| decision | default | change it with |
|---|---|---|
| a path no pattern matched | **denied** | a final `anyRequest(...)` |
| 401 versus 403 | 401 when nothing was presented, 403 when it was | not configurable — it follows from the two |
| the 401 and 403 bodies | the SDK's own | `challengeMessage`, `denialMessage` |
| the token header | `authorization`, prefix `Bearer ` | `tokenHeader`, `tokenPrefix` |
| the guest identity | a bare anonymous one | `guestFactory`, to attach attributes for open routes |
| CORS | off | `cors`, see [CORS and CSRF](cors-and-csrf.md) |
| CSRF | off | `csrf` — opt in, since a token needs a cookie to live in |

`guards` is **required**: the configuration will not build without a rule list, which is what makes
"deny by default" a property of the package rather than a habit.

## Guides

- [Quick start](quick-start.md) — a secured application, end to end
- [Rules](rules.md) — the rule language and how it is compiled
- [Authenticator](authenticator.md) — the checker chain
- [Credentials](credentials.md) — password login, tokens, API keys
- [JWT](jwt.md) — signed tokens
- [Method Rules](method-rules.md) — `@Guard` and `@GuardResult` on a method
- [CORS and CSRF](cors-and-csrf.md) — the browser cases, including preflight
- [Protecting Endpoints](protecting-endpoints.md) — covering a whole surface
- [Testing](testing.md) — a rule without a server
- [`@typeix/resty-security`](../../packages/resty-security.md) — the API reference