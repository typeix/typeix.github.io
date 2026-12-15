---
template: main.html
title: Testing Overview
description: >-
  How Typeix is tested: unit tests through the injector, integration tests against real HTTP servers,
  transport tests, concurrency stress, memory checks and benchmarks.
---
# Testing Overview

Typeix separates the parts of an application that are pure dependency injection from the parts that
perform I/O. That separation makes the framework unusually testable: a controller, provider or
interceptor can be resolved and driven without a server, while route, transport and security behaviour
can be verified against a real listening server.

The documentation has two audiences:

- **Application developers** writing tests for their own Typeix applications — see
  [Writing Tests](writing-tests.md).
- **Framework contributors** verifying the packages themselves — see
  [Framework Verification Suite](verification.md).

Both follow the same rules.

## Core testing rules

1. **Use the injector for unit tests.** `Injector.createAndResolve` resolves a class, its constructor
   and property dependencies, and any provider overrides without starting an HTTP server.
2. **Start a real server for integration tests.** Route matching, request injection, interceptors,
   response serialization and scope cleanup are exercised through `http.createServer()` +
   `pipeServer(...)` on an ephemeral loopback port. Tests must not use `fakeHttpServer` for runtime
   behaviour; the real server is the user simulation path.
3. **Use the real transport client for transport tests.** WebSocket tests open real `ws` or
   `socket.io-client` connections, STOMP tests use the frame codec over a real WebSocket, gRPC tests
   bind a real port, Kafka tests use the in-memory broker transport, and BullMQ tests use
   `MemoryQueueTransport`.
4. **Exercise concurrency deterministically.** Concurrency scenarios use at least **20 concurrent
   users, requests, connections or calls**, synchronized with barriers or deferred promises instead
   of relying on timing sleeps. Random inputs come from a seeded generator so failures reproduce.
5. **Always clean up.** Every server, socket and client is closed in a `finally` block; request
   scopes are destroyed on response finish and tests verify that they really are gone.

## Test layers

| Layer | What it proves | Typical tool |
| --- | --- | --- |
| Unit — DI | provider resolution, caching, hierarchy, retries, module graph, metadata | `Injector`, `ModuleInjector`, `getAllMetadataForTarget` |
| Unit — framework helpers | router, utils, logger behaviour | direct API calls |
| Integration — HTTP | request isolation, lifecycle, error statuses, security, GraphQL, Swagger, caching, observe, AI | real `http.Server` + `pipeServer` + `pipeX` |
| Integration — transports | per-connection, per-call, per-message and per-job isolation and cleanup | real clients or the package's transport double |
| Stress | 20 / 100 / 1,000+ concurrent requests and injectors, child-injector leaks, singleton races | `STRESS_WORKLOADS` + barriers |
| Memory | no unbounded heap growth over 100,000 HTTP requests and 100,000 injector cycles | separate process with `--expose-gc` |
| Benchmarks | injector, provider, metadata, controller, HTTP and GraphQL throughput and latency | `scripts/benchmark.js` |

## Running the framework verification suite

From the repository root, after `npm run build`:

```bash
npm test --workspace @typeix/testing
npm run test:unit --workspace @typeix/testing
npm run test:isolation --workspace @typeix/testing
npm run test:lifecycle --workspace @typeix/testing
npm run test:security --workspace @typeix/testing
npm run test:graphql --workspace @typeix/testing
npm run test:transports --workspace @typeix/testing
STRESS_WORKLOADS=20,100,1000 npm run test:stress --workspace @typeix/testing
npm run stress:memory --workspace @typeix/testing
npm run benchmark --workspace @typeix/testing
```

The ordinary suite is fast and runs in the monorepo gate (`npm test`). Expensive stress workloads
are opt-in through `STRESS_WORKLOADS`; the memory workload runs in its own Node process so garbage
collection timing cannot contaminate functional tests.

## Current verification status

- **23 suites, 134 specs**, all passing.
- Covers every `@typeix/resty-*` package plus `di`, `modules`, `metadata`, `router`, `utils` and
  `logger`.
- Every runtime test boots a real server/listener and uses real clients.
- Every concurrency scenario uses at least 20 concurrent users/requests/connections.
- `packages/testing` is private and unpublished; it never ships to npm and contributes no coverage
  target to the coveralls merge.

## Pages in this section

- [Framework Verification Suite](verification.md) — what the private suite contains and how it is
  organized.
- [Writing Tests](writing-tests.md) — practical patterns for testing your own application.
- [Isolation and Lifecycle](isolation-and-lifecycle.md) — how request scopes are verified.
- [Security Verification](security-testing.md) — rule, identity and GraphQL security tests.
- [Stress, Memory and Benchmarks](stress-memory-benchmarks.md) — workload controls, measurements and
  budget policy.
- [Verification Findings](findings.md) — defects the suite surfaced and the fixes that pinned them.
