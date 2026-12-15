---
template: main.html
title: Isolation and Lifecycle
description: >-
  How Typeix proves per-request isolation, per-transport scoping, deterministic concurrency and
  lifecycle cleanup across HTTP, GraphQL, WebSocket, STOMP, Kafka, BullMQ and gRPC.
---
# Isolation and Lifecycle

Isolation is Typeix's main architectural guarantee. The verification suite treats it as an invariant
rather than a feature to sample.


## The request scope

Every HTTP request gets a fresh child `Injector` in `Router.pipe()`. The router binds the request and
response objects to that injector, attaches the matched route injector as its parent, and registers a
`finish` listener that destroys it. A controller and its `@Controller({providers})` entries are built in
that child injector, so they are created per request and shared only with that request's interceptors.

```text
HTTP request
   │
   ├─ new Injector()                         per-request scope
   ├─ injector.set(IncomingMessage, req)
   ├─ injector.set(ServerResponse, res)
   ├─ route matched → parent module injector attached
   ├─ controller providers + controller created in request injector
   ├─ interceptors run in the same request injector
   ├─ handler runs
   └─ response.finish → injector.destroy()   recursive scope teardown
```

Application-wide state belongs in `shared_providers` or module `providers`; those are built once at
boot. There is no `AsyncLocalStorage` and no ambient dependency lookup. The injector is passed
explicitly through handlers, interceptors and async continuations, so a `Promise.all` fan-out inside a
request resolves only that request's providers.

## Transport scopes

Each transport has a documented unit of isolation and a lifetime:

| Transport | Isolation unit | Lifetime |
| --- | --- | --- |
| HTTP (`resty` / `router`) | child injector per request | destroyed on `response.finish` |
| GraphQL (`resty-graphql`) | resolver instance and child injector per operation, inheriting HTTP request bindings | destroyed on `finish` / `close` |
| WebSocket (`resty-ws`) | controller and child injector per connection | destroyed on socket close |
| Socket.IO (`resty-socket-io`) | controller and child injector per connection | destroyed on disconnect |
| STOMP (`resty-stomp`) | child injector per connection and another per frame | destroyed on disconnect |
| Kafka (`resty-kafka`) | `scope: "partition"` (default), `"message"` or `"singleton"` | controller created on partition assign, destroyed on revoke |
| BullMQ (`resty-bullmq`) | `scope: "job"` (default child injector per job), `"worker"` or `"singleton"` | destroyed when the job finishes |
| gRPC (`resty-grpc`) | controller and child injector per call | destroyed when the call ends |
| AWS Lambda (`resty-aws-lambda`) | request injector per invocation, shared providers retained in warm container | per invocation |

## Deterministic concurrency

Concurrency tests use at least **20 concurrent users, requests, connections or calls**. To force real
overlap instead of hoping for it, the suite uses barriers:

```ts
export function barrier(parties: number) {
  let arrived = 0;
  let release!: () => void;
  const gate = new Promise<void>(resolve => { release = resolve; });
  return {
    wait(): Promise<void> {
      arrived += 1;
      if (arrived >= parties) {
        release();
      }
      return gate;
    }
  };
}
```

A 20-way test creates the barrier, starts all requests, each request updates its request-scoped state
and waits, then releases together. It asserts that every request still sees only its own state. A
50-way HTTP test and a 40-way GraphQL operation test follow the same pattern.

Seeded random inputs (`seededRandom(seed)`) generate tenants and request ids so a failure is
reproducible from a seed.

## What the lifecycle tests cover

The lifecycle suite verifies that request-scoped dependencies are released when execution ends:

- successful request completion
- controller exceptions and rejected handler promises
- request interceptor failures
- handler errors when no `@OnError` route exists (the original error status is preserved)
- binary response completion
- `AfterConstruct` throwing (the provider is unbound, not left half-initialized)
- async provider factory rejection during boot
- parent injector destroyed while a child exists
- WebSocket close, Socket.IO disconnect, STOMP reconnect
- Kafka failed record dead-lettering and continuation
- BullMQ retries and `@OnJobError`
- gRPC handler errors and shutdown
- Lambda warm invocations

## Cleanup assertions

A cleanup test captures the request injector inside the handler and inspects it after the response:

```ts
expect(injector.has(TrackedService)).toBe(false);
expect(injector.has(IncomingMessage)).toBe(false);
expect(injector.getParent()).toBeUndefined();
```

The same checks run for connection scopes, resolver scopes and job scopes. The transport tests close
clients in `finally` so an open socket never turns a failed assertion into a timeout.

## Memory cleanup

`npm run stress:memory --workspace @typeix/testing` runs in a separate process with `--expose-gc`:

1. 5 batches × 20,000 create/destroy injector cycles plus child add/destroy loops, asserting no live
   children remain and post-GC heap growth is under 100 MB.
2. 100,000 sequential real HTTP requests against a listening `pipeServer` instance, logging heap/RSS
   every 20,000 requests and asserting post-GC heap growth is under 100 MB.

Latest measured run: injector-cycle heap growth `-1.16 MB`, 100,000 HTTP requests in `4,182 ms` with
heap growth `+2.86 MB`. PASS.

## Known limits

Typeix has no per-provider destroy callback, no framework-level request cancellation path that runs
provider callbacks and no streaming-provider destroy hook. Lifecycle verification therefore covers
scope destruction and `AfterConstruct` invocation, not custom destructors. This is documented as an
absence of the feature rather than a failing test.
