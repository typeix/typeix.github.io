---
template: main.html
title: Upgrading to 10.0.0
description: >-
  What changed in Typeix 10.0.0: Node 26 and TypeScript 6 build settings, isolatedModules type-only
  exports, the nine behaviour fixes from the verification suite, and the upgrade checklist.
---
# Upgrading to 10.0.0

Typeix 10.0.0 is the first major release in the TypeScript 6 / Node 26 line. It raises the build
toolchain to strict TypeScript 6 with `isolatedModules`, fixes nine framework defects surfaced by the new
verification suite, and adds a small number of lifecycle and identity behaviours that applications may notice.

## Requirements

| | |
|---|---|
| Node.js | `^26.0.0` (LTS only) |
| TypeScript | 6.x |
| Framework build | `module` + `moduleResolution` `Node16`, `target` `ES2023`, `strict`, `isolatedModules`, `experimentalDecorators`, `emitDecoratorMetadata`, `useDefineForClassFields: false`, `importHelpers` with `tslib` |
| Framework tests | Jest 30 with `ts-jest` |

An application does not have to copy every framework compiler option, but it must keep
`experimentalDecorators` and `emitDecoratorMetadata` enabled. Typeix packages remain CommonJS output
(`require` / `exports`), so a CommonJS Node 26 application loads them without an ESM interop layer; an
application built with `isolatedModules` also works because the framework's type-only exports and imports
are explicit (`export type` / `import type`).

## Recommended `tsconfig.json`

```json
{
  "compilerOptions": {
    "module": "Node16",
    "moduleResolution": "Node16",
    "target": "ES2023",
    "strict": true,
    "isolatedModules": true,
    "experimentalDecorators": true,
    "emitDecoratorMetadata": true,
    "useDefineForClassFields": false,
    "importHelpers": true,
    "skipLibCheck": true
  }
}
```

`useDefineForClassFields: false` matters when a subclass re-declares a decorated field the base class also
declares; with ES2023 targets the default `true` changes that override semantics. `tslib` is a dependency of
the framework packages and of an application using `importHelpers`.

## Behaviour changes

These are the fixes from the `packages/testing` verification suite. Each was a defect that is now pinned to
the corrected behaviour by a regression spec.

### Injector lifecycle

- **`Injector.destroy()` cascades to children.** Destroying a parent injector recursively destroys every
  tracked child injector before detaching itself and clearing its providers and children. A child no longer
  survives its parent with a dangling parent link.
- **A failed `@AfterConstruct()` or interceptor setup unbinds the provider.** When the hook or interceptor
  creation throws, `createAndResolve` rejects and removes the provider binding; a later resolve does not
  return the half-initialised instance in either the async or the sync injector.
- **New injector methods:** `delete(key)` removes a single binding and returns whether one existed, and
  `getLocalProviders()` lists the bindings owned by this injector without parent bindings.

### Modules

- **Imported exports are bound before the importing module's own providers.** A provider declared in a
  module can now inject a provider exported by an imported module at boot. When the importing module
  declares the same token itself, the local declaration still wins.

### Router errors

- **An unhandled handler error keeps its status.** When no `@OnError` route matches, the response answers
  with the `RouterError`'s own status code or **500** for any other thrown error. A failed error-route
  lookup no longer overwrites that status with a `404`. A `RouterError` thrown by an interceptor or a
  method guard (for example `@Guard`) therefore surfaces as `403` instead of `404`.

### Security

- **Expired identities are rejected.** `GuardChain` validates the authenticated identity with
  `isIdentityValid`; an identity whose `expiresAt` is in the past falls back to the guest identity and an
  `identified()` rule answers `401`.
- **A throwing credential checker is a failed authentication.** A checker exception is caught inside
  identity resolution and treated as a guest; it answers `401` instead of escaping the chain and surfacing
  as a `404` or `500`.
- **GraphQL resolver security works.** Resolver injectors inherit the HTTP request injector's local
  bindings (identity, identity context, request, response, resolved route), so `@Guard` / `@GuardResult`
  evaluate the caller's identity on resolver methods and `@CurrentIdentity()` resolves on resolver
  parameters. The GraphQL argument binder now treats any parameter decorator carrying a `token` as an inject
  binding, not only `@Inject`.

### AWS Lambda

- **`LambdaEvent()` and `LambdaContext()` are exported from the package root**
  (`@typeix/resty-aws-lambda`) rather than only reachable through a deep path.

### Tooling and verification

- **`packages/testing` is a new private, unpublished workspace package.** It holds cross-package
  verification suites (unit, isolation, lifecycle, security, GraphQL, transports, stress) plus memory and
  benchmark scripts. It is marked `"private": true`, has no build or publish target, and `coveralls-merge`
  excludes it. See [Testing](testing/index.md).
- **The scaffolded TypeScript application `.eslintrc.js` adds `no-restricted-imports` for
  `@typeix/router/internal`**, matching the packages: global middleware is an internal typeix API.

## Verification status

- `npm run build` builds 22 projects.
- Root `npm test` reports `lerna success` over 23 workspace packages.
- `packages/testing` runs 23 suites / 134 specs, all green, with lint and typecheck clean.
- Every runtime test boots a real server or listener and uses real clients; every concurrency scenario uses
  at least 20 concurrent users/requests/connections.
- The nine findings and their fixes are detailed in
  [Verification Findings](testing/findings.md).

## Upgrade checklist

1. Upgrade Node to `^26.0.0` and TypeScript to `6.x`.
2. Update the `@typeix/*` dependencies to `^10.0.0`.
3. If you rely on `isolatedModules`, make sure your re-exports use `export type` and your decorated-signature
   types use `import type`.
4. If you inject `IncomingMessage` or `@CurrentIdentity()` into a GraphQL resolver, check that the resolver is
   request-scoped (the default) and declared in `controllers` when it needs the request at construction time.
5. If you previously relied on destroying a parent injector while reusing a child, destroy the child explicitly
   or let the cascade handle it.
6. Re-run your tests: an unhandled handler error that used to answer `404` now answers `500`, and an expired
   identity that used to be accepted now answers `401`.
