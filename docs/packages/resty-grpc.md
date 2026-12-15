---
template: main.html
title: "@typeix/resty-grpc"
description: >-
  The @typeix/resty-grpc package: gRPC for resty, with typeix dependency injection, decorators and
  interceptors. Schema-first, validated against the proto before the port opens.
---
# @typeix/resty-grpc

gRPC for the [resty](resty.md) framework.

Write a `.proto` and a controller. `@grpc/grpc-js` owns the protocol — framing, TLS, deadlines,
cancellation, compression — and this package owns the integration: controllers discovered from the
module graph, one injector per call, and every rpc validated against the descriptor before the port
opens.

!!! info "Release"

    `@typeix/resty-grpc` ships with **Typeix 9.5.0**.

## Requirements

- Node.js `^26.0.0`
- `@typeix/resty` `^10.2.0`

## Install

```bash
npm i @typeix/resty-grpc
```

`@grpc/grpc-js`, `@grpc/proto-loader` and `@typeix/resty-security` come with it. `@grpc/reflection` is an
optional dependency: install it only if you set `reflection: true`.

## Quick start

```proto
// proto/hello.proto
syntax = "proto3";
package hello;

service HelloService {
  rpc SayHello (HelloRequest) returns (HelloReply);
}

message HelloRequest { string name = 1; }
message HelloReply   { string message = 1; }
```

```ts
import {Inject} from "@typeix/resty";
import {GrpcController, GrpcMessage, Unary} from "@typeix/resty-grpc";

@GrpcController({service: "hello.HelloService"})
export class GreeterController {
  @Inject() greeting: GreetingService;

  @Unary()
  async sayHello(@GrpcMessage() request: {name: string}): Promise<{message: string}> {
    return {message: this.greeting.for(request.name)};
  }
}
```

```ts
import {RootModule} from "@typeix/resty";
import {GrpcConfiguration, grpcServer, pipeGrpc} from "@typeix/resty-grpc";

@GrpcConfiguration({protoPath: ["proto/*.proto"], credentials: {mode: "insecure"}})
@RootModule({shared_providers: [GreetingService], controllers: [GreeterController]})
class Application {}

const server = grpcServer();
const {port} = await pipeGrpc(server, Application);
console.log(`gRPC listening on ${port}`);
```

```bash
grpcurl -plaintext -d '{"name":"ada"}' localhost:50051 hello.HelloService/SayHello
# { "message": "Hello, ada" }
```

There is no `protoLoader.loadSync`, no `server.addService`, no message encoder in your code.

## How it works

```text
  client ──▶ @grpc/grpc-js Server
                │  framing, TLS, deadlines, cancellation, flow control
                ▼
          buildServiceImplementation
                │  one function per rpc, built from the validated definition
                ▼
          child injector  ← created per CALL, destroyed when it ends
                │  GrpcCall · Metadata · the controller's own providers
                ▼
          interceptors → handler
```

Two properties follow from that shape:

- **One injector per call, not per connection.** gRPC multiplexes thousands of calls over one
  socket, so per-connection state would be shared between unrelated callers.
- **The proto decides what is possible.** A `@ServerStream()` on a unary rpc is a boot error, not a
  request that fails later.

## The four rpc shapes

| Shape | Parameter | Return | Binder behaviour |
|---|---|---|---|
| `@Unary` | `@GrpcMessage()` | value or `Promise` | awaits, sends one reply |
| `@ClientStream` | `@GrpcMessages()` | value or `Promise` | hands you the `AsyncIterable`, sends one reply |
| `@ServerStream` | `@GrpcMessage()` | value, `Promise` or `AsyncIterable` | writes each item, ends after the last |
| `@BidiStream` | `@GrpcCall()` | `void` | hands you the duplex call; you own it |

An rpc named `SayHello` is matched by a handler named `sayHello`; matching normalises case and
separators, so `say_hello` works too. A decorator argument overrides.

## Guides

| Guide | Covers |
|---|---|
| [Usage](../documentation/grpc/usage.md) | the map: where to start, the pipeline, how gRPC fits a typeix app |
| [Quick start](../documentation/grpc/quick-start.md) | three files to a running service, REST alongside, a gRPC-only service |
| [RPC shapes](../documentation/grpc/rpc-shapes.md) | unary, client streaming, server streaming, bidirectional, and how to choose |
| [Dependency injection](../documentation/grpc/dependency-injection.md) | per-call lifetime, `IAfterConstruct`, every parameter decorator |
| [Errors](../documentation/grpc/errors.md) | `GrpcError`, masking modes, the full outcome and status tables |
| [Interceptors](../documentation/grpc/interceptors.md) | the context, ordering, and the three jobs they do well |
| [Configuration](../documentation/grpc/configuration.md) | every option, loader defaults, `inferMethods`, boot errors |
| [Operations](../documentation/grpc/operations.md) | health and `Watch`, reflection, drain, deadlines, cancellation |
| [Security](../documentation/grpc/security.md) | `guard`, what a rule sees, `UNAUTHENTICATED` vs `PERMISSION_DENIED` |
| [Testing](../documentation/grpc/testing.md) | a real client, isolation, deadlines, boot errors |

## API reference

### Entry points

| Export | Kind | Purpose |
|---|---|---|
| `grpcServer(config?)` | function | the transport object; options belong here, not in the pipe |
| `pipeGrpc(server, Class, config?)` | function | mount the controllers, returns `{moduleInjector, port, health}` |
| `shutdownGrpc(server)` | function | stop accepting and drain |
| `serverOptions(config)` | function | the `grpc-js` options a configuration produces |
| `PipeGrpcConfig`, `PipeGrpcResult` | type | what the pipe takes and returns |
| `@GrpcConfiguration(config)`, `GrpcConfig`, `GrpcLoaderOptions`, `GrpcCredentials`, `DEFAULT_LOADER_OPTIONS` | decorator / types / const | transport configuration |

### Decorators

| Export | Kind | Purpose |
|---|---|---|
| `@GrpcController({service, providers?, interceptors?})` | decorator | a service controller |
| `GrpcControllerOptions` | type | its options |
| `@Unary`, `@ServerStream`, `@ClientStream`, `@BidiStream` | decorator | the four rpc shapes, with an optional rpc-name override |
| `@GrpcMessage`, `@GrpcMessages`, `@GrpcMetadata`, `@GrpcMetadataValue`, `@GrpcCall`, `@GrpcMethod`, `@GrpcDeadline` | decorator | handler parameters |
| `CallContext` | type | the call a handler can act on |

### Errors

| Export | Kind | Purpose |
|---|---|---|
| `GrpcError` | class | a status, a message, details and metadata |
| `ErrorMasking` | type | `"status"`, `"message"` or `"full"` |
| `MaskedStatus` | type | what a masked throw becomes |
| `toStatus` | function | map a throw to a gRPC status |

### Health and reflection

| Export | Kind | Purpose |
|---|---|---|
| `HealthHandle`, `registerHealth` | type / function | the `grpc.health.v1.Health` service |
| `GrpcServiceDescriptor`, `GrpcMethodDescriptor`, `LoadedProtos`, `GrpcProtoError` | type / class | the descriptor model and its load failure |
| `loadProtos`, `resolveProtoFiles`, `indexServices`, `describeMethods` | function | proto loading and inspection |

### Interceptors

| Export | Kind | Purpose |
|---|---|---|
| `GrpcInterceptor`, `applyInterceptors` | type / function | the per-call chain |
| `guard`, `guardsFrom`, `buildGuard`, `credentialOf`, `guardScope`, `GuardOptions` | function / type | rules from `@typeix/resty-security` |
| `securityBridge` | function | the bridge `pipeGrpc` builds when `security` is on |

### Extension points

These are exported so a package can build its own binder or dispatcher on the same rules. Most
applications never touch them.

| Export | Kind | Purpose |
|---|---|---|
| `buildServiceImplementation`, `BinderDependencies`, `callMetadata` | function / types | bind a controller to a service implementation |
| `CallScope`, `parameterTokens`, `resolveArguments`, `scopeProviders` | types / function | how handler arguments are resolved per call |
| `getGrpcDefinitions`, `validateDefinitions` | function | discovery and boot validation |

## Relation to other packages

| Package | What it contributes |
|---|---|
| [`@typeix/resty`](resty.md) | `createModuleInjector` — the application graph a gRPC-only service builds without an http server |
| [`@typeix/resty-security`](resty-security.md) | the rule grammar and authenticator behind `guard` |
| [`@typeix/di`](di.md) | the per-call child injector and `@Inject()` |

## Not in v1

| Item | Position |
|---|---|
| gRPC-Web (browser) | needs framing translation or Envoy |
| one port for REST and gRPC | grpc-js owns its listener |
| code-first schema (decorators → proto) | the `.proto` stays the source of truth |
| generated client stubs, service-to-service injection | a separate package concern |

**Interop is inherited, not proven.** `@grpc/grpc-js` is the reference implementation, so the wire
format is correct by construction; what this package owns — the binder, the status mapping, the
cancellation cleanup — is covered by its own specs against a real client, not against Go or Java.
