---
template: main.html
title: Observe span reference
description: >-
  Every span emitted by the typeix packages through the TELEMETRY contract: names, kinds and
  attributes for HTTP, AI, GraphQL, gRPC, Kafka, BullMQ, STOMP, Socket.IO, WebSocket, caching and
  the @TracedRequest / @TracedMethod decorators.
---
# Span reference

Every span below is started through `runInTelemetrySpan` against the provider published under
`TELEMETRY`. A span is only created when a provider is published; without one these packages allocate
no spans. For every span, a thrown error is recorded with `recordException`, the status becomes
`{code: "error", message}` and the original error is rethrown unchanged; the span always ends.

Child spans receive the active parent context and share its trace id.

## HTTP server span — `@typeix/resty`

| | |
|---|---|
| Name | `HTTP <METHOD> <pathname>` (query and fragment stripped) |
| Kind | `server` |
| Started | before routing, by the typeix-internal global middleware registered by `pipeServer` |
| Ended | after the response is written |
| Coverage | matched routes, unmatched routes (404) and `OPTIONS` preflights |

| Attribute | Set when |
|---|---|
| `http.request.method` | at start |
| `url.path` | at start |
| `http.route` | after routing, when a route matched |
| `typeix.controller` | after the handler published route info |
| `typeix.handler` | after the handler published route info |
| `http.response.status_code` | after the response is written |

On success the status is `ok`, or `error` when the status code is at least 500. On a handler error the
error is recorded with an error status. A direct `Router.requestHandler` call keeps a route-level
fallback span when no global telemetry middleware is active.

## Annotated spans — `@typeix/resty-observe`

| Decorator | Name | Kind | Attributes |
|---|---|---|---|
| `@TracedRequest` | the `name` option | `internal` by default | `attributes`, `resultAttributes`, `errorAttributes` |
| `@TracedMethod` | the `name` option | `internal` by default | `attributes`, `resultAttributes`, `errorAttributes` |

Both wrap only the handler or method, not routing or serialisation.

## AI — `@typeix/resty-ai`

| Span | Kind | Attributes |
|---|---|---|
| `ai.chat <path>` / `ai.complete <path>` | `server` | `http.route`, `ai.route`, `ai.kind`, `ai.model`, `typeix.handler`; `http.response.status_code` on a buffered result |
| `tool <name>` | `internal` | `gen_ai.tool.name`, `typeix.tool` |

The AI route span runs inside the HTTP server span when called over HTTP. Tool spans wrap tool
execution and record a failed tool with an error status.

## GraphQL — `@typeix/resty-graphql`

| Span | Kind | Attributes |
|---|---|---|
| `graphql.operation <name>` | `internal` | `graphql.operation.type` (`query` / `mutation`), `graphql.operation.name` (`anonymous` when unnamed) |
| `graphql <Type>.<field>` | `internal` | `graphql.type.name`, `graphql.field.name`, `typeix.graphql.resolver` |

One field span is created per resolver field, including nested fields, under the operation span.

## gRPC — `@typeix/resty-grpc`

| | |
|---|---|
| Name | `grpc <service>/<method>` |
| Kind | `server` |
| Attributes | `rpc.system: "grpc"`, `rpc.service`, `rpc.method`, `typeix.grpc.controller` |

The span wraps the interceptor chain, the per-call child injector and the handler.

## Kafka — `@typeix/resty-kafka`

| | |
|---|---|
| Name | `kafka.process <topic>` |
| Kind | `internal` |
| Attributes | `messaging.system: "kafka"`, `messaging.destination.name`, `messaging.kafka.partition`, `messaging.kafka.offset`, `messaging.kafka.consumer.group`, `messaging.kafka.message.attempt`, `messaging.batch.message_count`, `typeix.kafka.controller` |

The span wraps the interceptor chain and the handler and runs again on each retry attempt.

## BullMQ — `@typeix/resty-bullmq`

| | |
|---|---|
| Name | `bullmq.process <queue>` |
| Kind | `internal` |
| Attributes | `messaging.system: "bullmq"`, `messaging.destination.name`, `bullmq.job.name`, `bullmq.job.id`, `bullmq.attempt`, `typeix.bullmq.controller` |

The span wraps the interceptor chain and the handler.

## STOMP — `@typeix/resty-stomp`

| Span | Kind | Attributes |
|---|---|---|
| `stomp connection` | `server` | `network.protocol.name: "stomp"`, `typeix.stomp.controller` |
| `stomp <COMMAND>` / `stomp <COMMAND> <destination>` | `internal`, child of the connection span | `network.protocol.name`, `messaging.system: "stomp"`, `stomp.command`, `messaging.destination.name` when present, `typeix.stomp.handler`, `typeix.stomp.controller` |

The connection span ends when the connection closes; every handler and lifecycle frame runs in a
frame span.

## Socket.IO — `@typeix/resty-socket-io`

| Span | Kind | Attributes |
|---|---|---|
| `socket.io connection` | `server` | `network.protocol.name: "socket.io"`, `typeix.socket.controller` |
| `socket.io.middleware <ClassName>` | `internal` | `network.protocol.name`, `typeix.middleware`, `typeix.middleware.kind: "socket.io"` |
| `socket.io.event <event>` | `internal`, child of the connection span | `network.protocol.name`, `typeix.socket.event`, `typeix.socket.controller` |

The connection span ends on `disconnect`. Every registered middleware `use(...)` is wrapped; `next(err)`
still reaches Socket.IO unchanged.

## WebSocket — `@typeix/resty-ws`

| Span | Kind | Attributes |
|---|---|---|
| `ws connection` | `server` | `network.protocol.name: "ws"`, `typeix.socket.controller` |
| `ws.event <event>` | `internal`, child of the connection span | `network.protocol.name`, `typeix.socket.event`, `typeix.socket.controller` |

The connection span ends on `close`.

## Caching — `@typeix/resty-caching`

| Span | Attributes |
|---|---|
| `cache.read <policy>` | `cache.policy`, `cache.operation: "read"`, `cache.operation.method`, `cache.hit`, `cache.negative: true` for a remembered `null` |
| `cache.write <policy>` | `cache.policy`, `cache.operation: "write"`, `cache.operation.method`, `cache.written: true` when a value was stored |
| `cache.drop <policy>` | `cache.policy`, `cache.operation: "drop"`, `cache.operation.method`, `cache.before` |

All three are kind `internal` and nest under the active HTTP, job, record or RPC span.

## Next

- [Usage](usage.md)
- [Decorators](decorators.md)
- [Configuration](configuration.md)
- [Testing](testing.md)
