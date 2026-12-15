---
template: main.html
title: Testing
description: >-
  Testing Typeix applications with jest: unit testing through the injector and integration testing
  against a real HTTP server.
---
# Testing

Typeix uses [jest](https://jestjs.io/) as its default testing framework. The framework is designed so
tests exercise the same route, interceptor and injector code that production uses while keeping each
test isolated.

See the dedicated [Testing section](../../testing/index.md) for the full strategy, the framework
verification suite, isolation and lifecycle testing, security verification, stress tests, memory
checks and benchmarks.

## Test layers

| Layer | What it covers | Tool |
| --- | --- | --- |
| Unit | a service, controller or interceptor in isolation, with mocked providers | `Injector.createAndResolve` / `Injector.Sync.createAndResolve` |
| Integration | routing, request injection, interceptors, serialization, scope cleanup, security and transports | a real `http.Server` through `pipeServer(server, Application)` and a real HTTP client |
| Transport integration | WebSocket, Socket.IO, STOMP, gRPC, Kafka, BullMQ, GraphQL, Swagger, AI | real server/listener plus the transport's real client or test transport |
| Stress and memory | concurrent isolation, injected scope cleanup, heap growth | barriers, `STRESS_WORKLOADS`, separate-process memory script |

Start a real server on an ephemeral loopback port for integration tests:

```ts
import {createServer} from "http";
import {AddressInfo} from "net";
import {pipeServer} from "@typeix/resty";
import {ApplicationModule} from "@app/application.module";

const server = createServer();
await pipeServer(server, ApplicationModule);
await new Promise<void>(resolve => server.listen(0, "127.0.0.1", resolve));
const port = (server.address() as AddressInfo).port;
```

Always close the server in a `finally` block. Unit and integration examples continue in
[Unit testing](unit.md) and [Integration testing](integration.md).
