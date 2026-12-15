---
template: main.html
title: Framework Verification Suite
description: >-
  The private @typeix/testing package: structure, package coverage, suites, scripts and the
  architecture invariants it guards.
---
# Framework Verification Suite

The monorepo contains a private workspace package, `@typeix/testing` (`packages/testing`), dedicated to
cross-package verification. It is marked `"private": true`, has no build or publish configuration, and is
skipped by `lerna publish`. Nothing in it ships to npm.

Current state:

- **23 suites, 134 specs**, all passing
- lint and typecheck clean
- root `npm test` green across all 23 workspace packages
- Exercises every `resty-*` package plus `di`, `modules`, `metadata`, `router`, `utils` and `logger` — all 20
  runtime and base packages; only the two tooling packages `cli` and `schematics` rely on their own suites

## Why a separate package

Tests that verify the interaction between packages need to import every `resty-*` package, a real HTTP
client, WebSocket/socket.io clients, a gRPC server, and test doubles such as the Kafka memory broker and
the BullMQ memory transport. Putting those devDependencies into a published package would pollute its
manifest and package output. The private verification package keeps those dependencies isolated while
still running under the same lerna `npm test` gate.

## Directory layout

| Path | Contents |
| --- | --- |
| `src/helpers/` | deterministic primitives: `deferred()`, `barrier()`, seeded random, HTTP request helper, proto fixture |
| `src/unit/` | DI, metadata, modules, router, utils and logger specs |
| `src/isolation/` | HTTP request isolation through a real server |
| `src/lifecycle/` | `AfterConstruct`, scope destruction, error cleanup, boot failure |
| `src/security/` | identity/tenant isolation, rules, guards, GraphQL security |
| `src/graphql/` | resolver scope, context, operation concurrency, failures |
| `src/transports/` | WebSocket, Socket.IO, STOMP, Kafka, BullMQ, gRPC, AWS Lambda, Swagger, caching, observe, AI |
| `src/stress/` | configurable concurrency and child-injector stress |
| `scripts/memory-stress.js` | separate-process injector and 100,000-request memory workload |
| `scripts/benchmark.js` | microbenchmarks, full HTTP request and GraphQL resolver benchmarks |
| `docs/` | architecture analysis, isolation/security/lifecycle/performance reports and findings |

## Architecture invariants verified

The suite derives its expectations from the actual Typeix implementation, not from another framework's
semantics:

- **Request isolation** — the router creates a fresh child `Injector` per HTTP request, binds request and
  response constructors, and destroys the scope on `response.finish`. Concurrent requests cannot observe
  each other's controller or controller-scoped provider state.
- **No ambient lookup** — Typeix propagates the injector explicitly through handlers, interceptors and
  async continuations. There is no `AsyncLocalStorage` dependency lookup that could leak a request
  scope into another request.
- **Module graph** — module injectors are siblings under one shared injector; shared providers are
  published once and visible from all modules; imports initialize once; circular imports fail with the
  cycle path.
- **Metadata cache** — decorator metadata scans are cached and invalidated by a revision counter; a
  decorator applied after a scan is visible, and callers receive a fresh copy.
- **Lifecycle** — providers are unbound when `AfterConstruct` or interceptor creation fails; destroying
  a parent injector recursively destroys children.
- **Transport scopes** — GraphQL creates a per-operation resolver scope inheriting request bindings;
  WebSocket, Socket.IO and STOMP create connection scopes; Kafka has message/partition/singleton
  scopes; BullMQ has job/worker/singleton scopes; gRPC creates a child injector per call; Lambda
  creates a request injector per invocation over warm shared providers.
- **Security** — the guard chain runs before controller/method interceptors and before body parsing;
  identity lives on the request injector, never in process-wide state; expired identities, throwing
  credential checkers and GraphQL resolver guards behave consistently with REST controllers.

## Test organisation

| Spec | Focus |
| --- | --- |
| `unit/di-spec.ts` | class/value/factory/async providers, hierarchy, missing providers, mutable keys, concurrent singleton construction, retry, sibling destroy |
| `unit/modules-spec.ts` | imports/exports, shared providers, conflicts, diamonds, cycles, duplicate init, scopes |
| `unit/metadata-spec.ts` | decorator records, inheritance, shadowing, cache revision, concurrent scans |
| `unit/router-spec.ts` | direct router dispatch, 404, 500, concurrent requests, `RouterError` |
| `unit/utils-spec.ts` | type predicates, equality, flatten, uuid |
| `unit/logger-spec.ts` | pino destination/level filtering, chainable methods, provider registration |
| `isolation/request-isolation-spec.ts` | 50 concurrent requests, 20 users × 3 waves, interceptor/provider sharing, failure isolation, injector teardown |
| `lifecycle/lifecycle-spec.ts` | `AfterConstruct`, thrown/rejected handlers, interceptor failures, boot rejection, cascade destroy |
| `security/security-isolation-spec.ts` | 40 concurrent identities/tenants, 401/403 matrix, rule matching, body-before-parse denial |
| `security/graphql-security-spec.ts` | global GraphQL guard, resolver `@Guard`, `@CurrentIdentity()` |
| `graphql/graphql-isolation-spec.ts` | per-operation resolver scope, 40 concurrent operations, context, failure isolation |
| `transports/ws-spec.ts` | 20 concurrent WebSocket connections, per-connection state, disconnect cleanup |
| `transports/socket-io-spec.ts` | 20 concurrent Socket.IO connections, disconnect cleanup |
| `transports/stomp-spec.ts` | 20 concurrent STOMP connections, frame isolation, reconnect |
| `transports/kafka-spec.ts` | message/partition/singleton scope, dead letter, `@OnKafkaError` |
| `transports/bullmq-spec.ts` | job/worker/singleton scope, concurrency 20, retries, `@OnJobError` |
| `transports/grpc-spec.ts` | 20 concurrent RPC calls, per-call controller, error isolation, shutdown |
| `transports/aws-lambda-spec.ts` | 20 concurrent handler invocations, warm shared provider, gateway response |
| `transports/swagger-spec.ts` | OpenAPI JSON/YAML/UI on a real server, 20 concurrent document requests |
| `transports/caching-spec.ts` | `@Cached`/`@CacheWrite`/`@CacheDrop`, 20 concurrent reads, single-flight |
| `transports/observe-spec.ts` | server/request/method spans, 20 concurrent span sets |
| `transports/ai-spec.ts` | buffered/streamed AI routes, 20 concurrent calls, usage tracking |
| `stress/concurrency-spec.ts` | configurable `STRESS_WORKLOADS`, child injector stress, singleton races |

## Running individual groups

```bash
npm run test:unit --workspace @typeix/testing
npm run test:isolation --workspace @typeix/testing
npm run test:lifecycle --workspace @typeix/testing
npm run test:security --workspace @typeix/testing
npm run test:graphql --workspace @typeix/testing
npm run test:transports --workspace @typeix/testing
STRESS_WORKLOADS=20,100,1000 npm run test:stress --workspace @typeix/testing
```

Sibling packages resolve through their built `dist`, so run `npm run build` at the root after changing
a sibling package before re-running the verification suite.
