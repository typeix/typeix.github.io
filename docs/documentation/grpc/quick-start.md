---
template: main.html
title: gRPC quick start
description: >-
  A working gRPC service with typeix in five minutes: the proto, the controller, the bootstrap, and
  what a client sees — including the difference between a grpc-js service and a gRPC-only one.
---
# gRPC quick start

Three files: a `.proto`, a controller, and a bootstrap. No `protoLoader.loadSync`, no
`server.addService`, no message encoder in your code.

## 1. The service definition

`proto/hello.proto`

```proto
syntax = "proto3";

package hello;

service HelloService {
  rpc SayHello (HelloRequest) returns (HelloReply);
}

message HelloRequest {
  string name = 1;
}

message HelloReply {
  string message = 1;
}
```

The `.proto` is the source of truth. It decides which rpcs exist, whether each is streaming, and
what a message contains — the controller cannot disagree with it, because `pipeGrpc` validates one
against the other before the port opens.

## 2. The controller

```ts
import {Inject} from "@typeix/resty";
import {GrpcController, GrpcMessage, Unary} from "@typeix/resty-grpc";

export interface HelloRequest {
  name: string;
}

export interface HelloReply {
  message: string;
}

@GrpcController({service: "hello.HelloService"})
export class GreeterController {
  @Inject() greeting: GreetingService;

  @Unary()
  async sayHello(@GrpcMessage() request: HelloRequest): Promise<HelloReply> {
    return {message: this.greeting.for(request.name)};
  }
}
```

Three things are happening:

1. `service: "hello.HelloService"` is the fully qualified name — `package` plus `service`.
2. `@Unary()` declares the shape, and a mismatch with the proto is a **boot error**.
3. `@Inject()` works because the controller is built by the injector, once per call.

The message interfaces are yours to write or generate (`ts-proto`, `protoc-gen-es`, …). This package
never needs them at runtime — the descriptor carries the codecs — but the handler's parameters are
typed by them.

## 3. The bootstrap

```ts
import {RootModule} from "@typeix/resty";
import {GrpcConfiguration, grpcServer, pipeGrpc} from "@typeix/resty-grpc";

@GrpcConfiguration({
  protoPath: ["proto/*.proto"],
  credentials: {mode: "insecure"}      // local development; TLS in production
})
@RootModule({
  shared_providers: [GreetingService],  // one instance for the application
  controllers: [GreeterController]
})
class Application {}

const server = grpcServer();
const {port} = await pipeGrpc(server, Application);
console.log(`gRPC listening on ${port}`);
```

`grpcServer()` rather than `new Server()` is deliberate: transport options such as
`maxReceiveMessageLength` reach grpc-js through the **constructor**, and `grpcServer` is what carries
them.

## 4. Calling it

With `grpcurl`, no stubs needed:

```bash
grpcurl -plaintext -d '{"name":"ada"}' localhost:50051 hello.HelloService/SayHello
# { "message": "Hello, ada" }
```

From Node, with the same proto:

```ts
import {credentials, loadPackageDefinition} from "@grpc/grpc-js";
import {loadSync} from "@grpc/proto-loader";

const definition = loadSync("proto/hello.proto", {
  keepCase: true, longs: String, enums: String, defaults: true
});
const pkg: any = loadPackageDefinition(definition);
const client = new pkg.hello.HelloService("localhost:50051", credentials.createInsecure());

client.SayHello({name: "ada"}, (error: any, reply: any) => {
  if (error) {
    throw error;
  }
  console.log(reply.message);
});
```

## Adding gRPC to an existing resty application

The common migration shape — keep the HTTP API, add gRPC beside it:

```ts
import {createServer} from "http";
import {pipeServer, RootModule} from "@typeix/resty";
import {GrpcConfiguration, grpcServer, pipeGrpc} from "@typeix/resty-grpc";

@GrpcConfiguration({protoPath: ["proto/*.proto"], health: true, reflection: true})
@RootModule({
  shared_providers: [Database, GreetingService],
  controllers: [GreeterController, ArticlesController]   // gRPC and REST in one list
})
class Application {}

async function bootstrap() {
  const http = createServer();
  const grpc = grpcServer();

  await pipeServer(http, Application);        // builds the module injector
  const {port} = await pipeGrpc(grpc, Application);

  http.listen(3000);
}

bootstrap();
```

One module graph, one set of singletons, two transports. `ArticlesController` is an ordinary REST
controller and is untouched — `controllers` is a flat list and each class carries its own decorator.

## A gRPC-only service

`pipeServer` is not required. `pipeGrpc` builds the injector itself through
`createModuleInjector`, exported by `@typeix/resty` since 9.5.0 for exactly this case:

```ts
const server = grpcServer();
const {port} = await pipeGrpc(server, Application);
```

No dummy HTTP server, no sealed-class ordering surprise.

## What fails at boot

Every rpc is validated against the descriptor before `bindAsync` runs, so a mistake is a startup
failure with the fix in the message rather than an `UNIMPLEMENTED` a client has to discover:

```text
@GrpcController: service "hello.Greeter" is not in the loaded protos; available: hello.HelloService
@Unary() sayHi on hello.HelloService: no rpc "sayHi"; available: SayHello, Whoami
@ServerStream() sayHello: rpc SayHello is unary, handler declared server-stream
hello.HelloService.Whoami has no handler; implement it, or set partialServices: true
@GrpcConfiguration: protoPath matched no files: ["proto/*.proto"]
```

## Next

- [RPC shapes](rpc-shapes.md) — unary, client streaming, server streaming, bidirectional
- [Dependency injection](dependency-injection.md) — what is per call and what is shared
- [Configuration](configuration.md) — every option and its default
