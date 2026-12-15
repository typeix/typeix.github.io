---
template: main.html
title: Security Verification
description: >-
  How identity, guard rules, CORS/CSRF and GraphQL resolver security are tested in Typeix: rule
  decisions without a server, real HTTP endpoint tests, concurrent identity isolation and expiry.
---
# Security Verification

Security behaviour is verified at two levels: rules as pure decisions, and the guard chain wired into a
real HTTP server and a real GraphQL endpoint. These tests complement the package-level suite in
`resty-security` and the application guidance in [Security Testing](../security/testing.md).

## Rule decisions without a server

`buildGuards(...)` returns the same object the chain uses. `allows(request, identity)` evaluates the
rule list with the request's path, method, params, headers and query, without I/O:

```ts
import {buildGuards, identityOf} from "@typeix/resty-security";

const guards = buildGuards(g => g
  .match("/articles", "may('article:write')", ["POST"])
  .match("/articles/<id>", "#id == 'public' or inGrant('EDITOR')")
  .anyRequest("identified()"));

const editor = identityOf({name: "ada", grants: ["ROLE_EDITOR", "article:write"]});
const viewer = identityOf({name: "bob", grants: ["ROLE_VIEWER"]});

expect(guards.allows({path: "/articles", method: "POST"}, editor).allowed).toBe(true);
expect(guards.allows({path: "/articles", method: "POST"}, viewer).allowed).toBe(false);
```

This covers first-match-wins order, wildcard and parameterized paths, `header(...)`, `query(...)`,
`path`, `method` and both 401/403 decisions.

## Real HTTP endpoint tests

The verification suite boots a real server with `@SecurityConfiguration` and a `DefaultAuthenticator`
whose `TokenChecker` resolves identities from bearer tokens. It asserts:

- an explicit `allow()` route answers `200` without a credential
- missing, malformed (`Basic abc`) and unknown bearer tokens answer `401`
- an identity with `expiresAt` in the past answers `401` after `isIdentityValid` validation
- a viewer on `@Guard("inGrant('EDITOR')")` answers `403` and the handler does not run
- an editor on the same route answers `200`
- an unmatched nested route under `inGrant('EDITOR')` denies anonymous callers with `401`
- a method guard on `POST` with `may('article:write')` denies viewers and allows editors
- a guarded `POST` with malformed JSON and a viewer token answers `403` before body parsing
- a credential checker that throws is treated as a failed authentication (`401`), not a `500` or `404`

The chain runs before `@Body()` decoding, so a refused request is never parsed. Denial responses are
returned as `{message, statusCode}` and stop the handler; the chain does not throw out to the router.

## Concurrent identity isolation

Forty concurrent requests authenticate with distinct identities and tenants using tokens of the form
`tenant:<name>:<tenant>:<grant>` behind a barrier. Each response must carry only its own name, tenant
and grants; a request id is echoed back and matched to the response to prove no context leaked between
requests.

The identity is stored on the request injector under `IDENTITY` and `IDENTITY_CONTEXT`. Because the
injector is per request, no singleton holds identity state and no ambient context exists.

## GraphQL security

The `/graphql` route is registered through resty's pipeline, so the same application-wide guard chain
protects it:

- an anonymous request to a secured endpoint answers `401`
- an authenticated viewer reaches a resolver that reads `@Context()` identity
- `@Guard("inGrant('EDITOR')")` on a resolver field denies viewers and allows editors
- `@CurrentIdentity()` resolves as a resolver parameter

Resolver injectors are children of the module injector, so the GraphQL handler passes the HTTP request
injector bindings (identity, identity context, request/response, resolved route) into the resolver
scope. This is the behaviour verified after finding `S-3`/`S-4` were fixed.

## CORS and CSRF

CORS preflight rules are registered on the router so `OPTIONS` is answered before strict method
matching can 404 it. CSRF protection is configured with `@SecurityConfiguration({csrf: ...})`; state
changing requests without a matching token answer `403`. The security package's own tests cover both,
including a header/cookie token comparison.

## What is not covered

There is no transport-level security bridge test for WebSocket, STOMP, Kafka or BullMQ in the cross
package suite; those transports rely on the REST/GraphQL pipeline or application code. The suite
documents this rather than claiming coverage it does not have. Findings and fixes are listed in
[Verification Findings](findings.md).
