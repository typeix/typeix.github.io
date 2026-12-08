---
template: main.html
title: gRPC security
description: >-
  Rules on gRPC with resty-security: the guard adapter, what a rule sees, the UNAUTHENTICATED versus
  PERMISSION_DENIED split, and configuring the credential source.
---
# gRPC security

`@typeix/resty-security` owns the rule grammar, the identity model and the authenticator. This
package adds the **transport adapter** — metadata instead of headers, a status instead of an http code
— so a rule written for HTTP transfers unchanged.

## The rules you already wrote

When the root module carries `@SecurityConfiguration`, `pipeGrpc` applies **those same rules** to the
gRPC port. A controller declares nothing about security:

```ts
@SecurityConfiguration({
  guards: guards => guards.anyRequest("identified()"),
  authenticator: (authenticator: DefaultAuthenticator) => authenticator
    .add(new LoginChecker(store, new ScryptPasswordHasher()))
})
@GrpcConfiguration({protoPath: ["proto/*.proto"]})
@RootModule({shared_providers: [DefaultAuthenticator, UsersStore], controllers: [VaultController]})
class Application {}
```

The authenticator is the same instance the HTTP chain uses, read off the module injector, so a token
verified for REST is verified for gRPC. Nothing is duplicated and nothing can drift.

!!! note "What carries over"
    Only the rules and the credential source. `cors`, `csrf`, `challengeMessage` and `guestFactory`
    are HTTP only and are **not** applied: a gRPC call has no origin, no cookie jar, and no redirect
    to challenge.

Two ways to change that:

```ts
// leave the port to the controllers
await pipeGrpc(grpcServer(), Application, {security: false});

// or override where the credential is read from
await pipeGrpc(grpcServer(), Application, {security: {tokenHeader: "x-token", tokenPrefix: "Token "}});
```

`securityBridge(Class, injector, options?)` is the same thing as a function, for building the
interceptor by hand. It returns `undefined` when the root module declares no rules. When rules *are*
declared but the authenticator cannot be resolved, boot fails and names both ways out rather than
answering every call as a guest — a silent guest would deny everything for a reason you could not
see.

Everything below is for a rule that belongs to **one controller** rather than the application.

## One line

```ts
import {guard} from "@typeix/resty-grpc";

@GrpcController({
  service: "vault.VaultService",
  interceptors: [guard("inGrant('ADMIN')")]
})
export class VaultController {}
```

The rule is the same expression an http `match()` takes: `identified()`, `inGrant('EDITOR')`,
`may('article:write')`, `header('x-tenant') == 'acme'`, composed with `and`, `or`, `not`. The
[rule reference](../security/rules.md) is the same document.

## A rule list

For more than one rule, or for a rule that depends on the path:

```ts
@GrpcController({
  service: "vault.VaultService",
  interceptors: [buildGuard(guards => guards
    .match("/vault.VaultService/Purge", "inGrant('ADMIN')")
    .anyRequest("identified()")
  )]
})
export class VaultController {}
```

`guardsFrom(builder)` adapts a `GuardBuilder` you already built elsewhere. For an application that
declares its rules once for both transports, prefer the `@SecurityConfiguration` bridge above — it
picks the rules up automatically instead of asking you to wire them twice.

## What a rule sees

| Rule symbol | gRPC value |
|---|---|
| `path` | the rpc path, `/vault.VaultService/Stats` |
| `method` | always `"POST"`, because every rpc is a POST on the wire |
| `header('x-tenant')` | the metadata entry, case-insensitive |

So a rule can match a specific rpc by path, or a whole service by prefix:

```ts
guards => guards
  .match("/vault.VaultService/**", "inGrant('VAULT')")
  .anyRequest("identified()")
```

## Where the credential comes from

`authorization: Bearer <token>` by default, configurable:

```ts
guard("may('vault:write')", {
  tokenHeader: "x-token",
  tokenPrefix: "Token "
})
```

Provide the authenticator explicitly, or omit it and the caller is a guest:

```ts
guard("identified()", {authenticator: () => authenticator})
```

| Configuration | Result |
|---|---|
| `authenticator` given | the credential is resolved through it |
| omitted | every caller is a **guest**, exactly as the HTTP chain treats an unconfigured service |

A guest is not an error: a rule that only needs `allow()` keeps working, and `identified()` answers
false.

`@typeix/resty-security` is a regular dependency: `@typeix/resty-grpc` re-exports `guard`, so importing
the package loads it.

## Denials

| Caller | Status |
|---|---|
| anonymous, denied | `UNAUTHENTICATED` (16) |
| identified, denied | `PERMISSION_DENIED` (7) |

That is the 401/403 split the HTTP chain makes, in gRPC terms. The distinction matters to a client: the
first is "get a token and retry", the second is "your token will never be enough".

## Failing at boot

A malformed rule is rejected when the module **loads**, with the same message an HTTP rule produces:

```text
unknown rule function "hasRole" - expected one of allow, deny, identified, guest, inGrant, …
```

## Composing with other interceptors

`guard` is an ordinary interceptor, so the array order is the run order:

```ts
@GrpcController({
  service: "vault.VaultService",
  interceptors: [
    metrics,                        // runs first, so a denial is still counted
    guard("identified()"),
    requireTenant
  ]
})
```

Putting metrics first is deliberate: an interceptor later in the list never runs when an earlier one
throws, so a denial would otherwise be invisible in your counters.

## What this does not cover

| Not covered | Why |
|---|---|
| per-message authorisation in a stream | a rule runs once per rpc, not per item |
| field-level rules | gRPC has no field selection to guard |
| transport security | that is TLS, see [Configuration](configuration.md#tls) |
| rate limiting | an interceptor's job, or a proxy's |

For per-message authorisation, check inside the handler — you have the identity through
`@GrpcMetadataValue` or an interceptor that stores it on the call.

## Next

- [Rules](../security/rules.md) — the complete expression reference
- [The authenticator](../security/authenticator.md) — how `DefaultAuthenticator` is built
- [Interceptors](interceptors.md) — ordering and what an interceptor can see
