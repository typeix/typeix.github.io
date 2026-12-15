---
template: main.html
title: Verification Findings
description: >-
  The nine framework defects surfaced and fixed by the packages/testing verification suite, with
  root causes, fixes and the specs that pin each corrected behaviour.
---
# Verification Findings

The private verification suite in `packages/testing` pinned nine framework defects as current
behaviour in deterministic specs, then the fixes were applied and the specs flipped to assert the
corrected behaviour. All nine are fixed and covered by regression specs.

| ID | Severity | Area | Original defect | Fix |
| --- | --- | --- | --- | --- |
| M-1 | Medium | Modules / DI | a module provider injecting an exported provider of an imported module failed at boot | exported bindings are placed before the importing module's own providers |
| L-1 | Medium | DI lifecycle | a throwing `AfterConstruct` left the half-initialised instance bound | unbind the provider when interceptor setup or `AfterConstruct` fails |
| L-2 | Medium | DI lifecycle | `Injector.destroy()` did not cascade to children | `destroy()` recursively destroys tracked children |
| R-1 | High | Router | an unhandled handler error with no `@OnError` route answered `404` | preserve the original error status when an error-route lookup fails |
| S-1 | Medium | Security | an expired `Identity.expiresAt` was accepted | validate the identity with `isIdentityValid` in the guard chain |
| S-2 | High | Security | a throwing credential checker surfaced as `404` | catch checker failures and treat them as a failed authentication (`401`) |
| S-3 | High | Security / GraphQL | `@Guard` on a GraphQL resolver denied even a granted identity | resolver injectors inherit the HTTP request bindings |
| S-4 | Medium | GraphQL / Security | `@CurrentIdentity()` on a GraphQL resolver failed with `No provider Object` | the argument binder resolves any decorator carrying a token |
| A-1 | Low | AWS Lambda | the package root did not export `LambdaEvent` / `LambdaContext` | re-export both decorators from the package index |

No **Critical** finding was confirmed: no cross-request data leakage, authentication bypass or
privilege escalation was observed.

## Details

- **M-1 — Module provider injecting an imported export.** Exported providers were appended after the
  importing module's own providers, so a module provider injecting an imported export was constructed
  before the `useValue` binding existed. Fixed in `packages/modules/src/injector.ts` and
  `sync-injector.ts` by collecting exported bindings separately and placing them before local
  providers with `shiftRight`; a local declaration still wins on the same token.
- **L-1 — failed `AfterConstruct`.** `createInstance` still binds the instance before creating
  interceptors (they resolve it from the injector), but the binding is wrapped in try/catch: on failure
  `this.delete(provider.provide)` removes it before rethrowing. Fixed in async and sync injectors.
- **L-2 — recursive destroy.** `AbstractInjector.destroy()` now destroys a snapshot of its tracked
  children before detaching and clearing its maps.
- **R-1 — unhandled error status.** `Router.handleRequest` re-dispatches a handler exception to the
  error route. A failed error-route lookup no longer overwrites the response status; the original
  error status (`RouterError` code or `500`) is preserved.
- **S-1 — expired identity.** `GuardChain.resolveIdentity` validates the authenticated identity with
  `isIdentityValid`; expired or unauthenticated identities fall back to guest.
- **S-2 — throwing checker.** `resolveIdentity` catches credential-checker exceptions and treats them
  as a failed authentication; the exception no longer escapes the chain as a 404.
- **S-3 — GraphQL resolver `@Guard`.** The GraphQL handler passes the HTTP request injector into
  `RequestScope`; module-scoped resolver injectors copy the request injector's local bindings so
  `@Guard` sees the caller's identity.
- **S-4 — GraphQL `@CurrentIdentity()`.** The argument binder treats any parameter decorator carrying a
  `token` as an inject binding, so `@CurrentIdentity()` resolves the identity on resolver parameters.
- **A-1 — Lambda decorators.** `packages/resty-aws-lambda/src/index.ts` re-exports `LambdaEvent` and
  `LambdaContext` from the root barrel.

## How the findings were verified

Each item has a deterministic spec in `packages/testing/src` and a report in `packages/testing/docs/`:

- `architecture-analysis.md` — implementation paths and line references
- `isolation-test-report.md` — request/child-injector isolation and transport scope results
- `lifecycle-test-report.md` — cleanup, `AfterConstruct` and error-route behaviour
- `security-test-report.md` — identity/tenant concurrency, rules and GraphQL security
- `performance-report.md` — benchmarks and memory-stress measurements
- `findings.md` — full root cause, impact, suggested fix and prioritisation

After the fixes, `npm run build` succeeds over 22 projects, root `npm test` reports `lerna success`
over 23 packages, and the verification package runs 23 suites / 134 specs green with lint and
typecheck clean.
