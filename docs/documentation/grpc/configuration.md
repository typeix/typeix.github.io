---
template: main.html
title: gRPC configuration
description: >-
  Every option of @GrpcConfiguration and pipeGrpc: proto loading, TLS, message limits, keepalive,
  health, reflection, masking, inference, and the boot errors a wrong value produces.
---
# Configuration

Configuration sits on the root module, like `@SwaggerConfiguration` and `@StompConfiguration`.
`pipeGrpc`'s third argument wins per key, which is what makes a second mount or a test with tighter
limits possible without editing the class.

```ts
@GrpcConfiguration({
  protoPath: ["proto/*.proto"],
  credentials: {mode: "insecure"}
})
@RootModule({shared_providers: [], controllers: [GreeterController]})
class Application {}
```

## Every option

| Option | Type | Default | Notes |
|---|---|---|---|
| `protoPath` | `string \| Array<string>` | **required** | globs, resolved from `process.cwd()` |
| `loader` | proto-loader options | `keepCase: true, longs: String, enums: String, defaults: true, oneofs: true` | see below |
| `credentials` | `{mode: "insecure"}` or `{mode: "tls", …}` | `insecure` | `tls` without key or cert throws at declaration |
| `maxReceiveMessageLength` | `number` | 4 MiB | exceed it and the client gets `RESOURCE_EXHAUSTED` |
| `maxSendMessageLength` | `number` | 4 MiB | |
| `maxConcurrentCallsPerConnection` | `number` | grpc-js default | backpressure per socket |
| `keepalive` | `{timeMs, timeoutMs, permitWithoutCalls}` | grpc-js defaults | behind a load balancer that drops idle connections |
| `health` | `boolean` | `true` | serves `grpc.health.v1.Health` |
| `reflection` | `boolean` | `false` | serve it and `grpcurl` works without stubs |
| `errorMasking` | `"status" \| "message" \| "full"` | `"status"` | what an unexpected throw reveals |
| `partialServices` | `boolean` | `false` | allow a service with some rpcs unimplemented |
| `inferMethods` | `boolean` | `false` | bind undecorated methods by rpc name |
| `security` | `boolean \| GuardOptions` | `true` | apply the `@SecurityConfiguration` rules to this port; see [Security](security.md) |

## `pipeGrpc` options

The listener address and application wide interceptors belong to the pipe, not to the application,
because the same application can be mounted on two ports.

| Option | Default | Notes |
|---|---|---|
| `host` | `0.0.0.0` | address to bind |
| `port` | `0` | `0` lets the OS choose, which is what a test wants |
| `interceptors` | – | `Array<GrpcInterceptor>`, run before every controller's own |

```ts
const server = grpcServer();
const {port, health, protos} = await pipeGrpc(server, Application, {
  host: "127.0.0.1",
  port: 50051,
  interceptors: [audit]
});
```

## `grpcServer` and transport limits

`maxReceiveMessageLength` and `keepalive` reach grpc-js through the **`Server` constructor**, and
`Server` has no `setOptions`. Create the server with `grpcServer`:

```ts
const server = grpcServer({
  maxReceiveMessageLength: 8 * 1024 * 1024,
  keepalive: {timeMs: 10_000, timeoutMs: 5_000, permitWithoutCalls: true}
});
await pipeGrpc(server, Application);
```

Passing those options to a plain `new Server()` is a **boot error** naming the option and the fix,
rather than a limit that silently does nothing:

```text
@GrpcConfiguration: grpc.max_receive_message_length must be passed to the Server constructor,
e.g. grpcServer(config) or new Server(serverOptions(config)) - grpc-js reads them once, at construction
```

`serverOptions(config)` gives you the object if you build the server yourself, and either construction
satisfies the check — it reads the options back off the server rather than trusting a marker only
`grpcServer` sets:

```ts
const server = new Server(serverOptions({maxReceiveMessageLength: 8 * 1024 * 1024}));
await pipeGrpc(server, Application);
```

## TLS

```ts
@GrpcConfiguration({
  protoPath: ["proto/*.proto"],
  credentials: {
    mode: "tls",
    key: readFileSync("certs/server.key"),
    cert: readFileSync("certs/server.crt"),
    rootCert: readFileSync("certs/ca.crt"),        // for mutual TLS
    checkClientCertificate: true
  }
})
```

`checkClientCertificate` requires a client certificate and verifies it against `rootCert`. A `tls`
mode without `key` or `cert` throws when the class is defined.

## Loader defaults

| Option | Default here | Why |
|---|---|---|
| `keepCase` | `true` | the proto field name is what the client sees; camel-casing renames every field |
| `longs` | `String` | a `Long` object serializes to `{low, high, unsigned}` in JSON |
| `enums` | `String` | the proto name is what a caller reads in a log |
| `defaults` | `true` | an absent scalar arrives as `0`, matching proto3 |
| `oneofs` | `true` | the selected field name is available without a second look |

Override per key:

```ts
@GrpcConfiguration({
  protoPath: ["proto/*.proto"],
  loader: {keepCase: false}      // every other default is kept
})
```

`keepCase` is a one-way door: switching it later renames every field, so decide once.

## `inferMethods`

For a proto with many rpcs, annotating every method is noise — the descriptor already says which rpcs
are streaming. `inferMethods: true` binds a method that carries **no** shape decorator, by name:

```ts
@GrpcController({service: "vault.VaultService"})
export class VaultController {
  /** no decorator: the descriptor says this is unary */
  async stats(@GrpcMessage() request: StatsRequest): Promise<StatsReply> {
    return this.vault.stats();
  }

  /** still decorated, because intent is worth writing down */
  @ServerStream()
  async *download(@GrpcMessage() request: DownloadRequest): AsyncIterable<Chunk> {}
}
```

The rule is deliberately narrow: inference only **binds an existing method**, never invents one. An
rpc with no matching method is still a boot error unless `partialServices` is set.

Trade-off: less typing, but the decorator no longer documents the shape at the call site. It is off by
default so the shape is explicit and a boot error can name the decorator that disagrees.

## `partialServices`

By default every rpc of a declared service must have a handler. For an incremental migration:

```ts
@GrpcConfiguration({protoPath: ["proto/*.proto"], partialServices: true})
```

An unimplemented rpc then answers `UNIMPLEMENTED` at runtime instead of failing boot.

## Boot errors

| Trigger | Message |
|---|---|
| no proto matched | `@GrpcConfiguration: protoPath matched no files: ["proto/*.proto"]` |
| unknown service | `@GrpcController: service "vault.Vault" is not in the loaded protos; available: vault.VaultService` |
| unknown rpc | `@Unary() stat on vault.VaultService: no rpc "stat"; available: Stats, Upload` |
| shape mismatch | `@ServerStream() stats: rpc Stats is unary, handler declared server-stream` |
| duplicate service | `service "vault.VaultService" is claimed by VaultController and BackupController` |
| unimplemented rpc | `vault.VaultService.Purge has no handler; implement it, or set partialServices: true` |
| TLS without material | `@GrpcConfiguration: credentials mode "tls" needs key and cert` |
| unknown masking mode | `@GrpcConfiguration: errorMasking must be "status", "message" or "full"` |
| non-positive limit | `@GrpcConfiguration: maxReceiveMessageLength must be a positive integer, received 0` |
| transport option on a plain `Server` | `… must be passed to the Server constructor` |
| reflection without the package | `@GrpcConfiguration: reflection needs @grpc/reflection, install it or set reflection: false` |
| no proto and no decorator | `@GrpcConfiguration: protoPath is required - declare it on the root module, or pass it to pipeGrpc` |
| security rules but no resolvable authenticator | `… the security bridge could not resolve the authenticator declared by @SecurityConfiguration` |

## Next

- [Operations](operations.md) — health, reflection and shutdown
- [Security](security.md) — rules and credential source
- [Package reference](../../packages/resty-grpc.md) — every export
