---
template: main.html
title: Testing gRPC
description: >-
  Testing a resty-grpc service: a real client over a real socket, an ephemeral port, per-call
  isolation, deadlines, cancellation and the boot errors a wrong controller produces.
---
# Testing gRPC

A gRPC service is only proven by a real client over a real socket — the protocol layer, the binder,
the injector lifetime and the status mapping are all invisible to a unit test of the handler.

## Start a server on an ephemeral port

```ts
import {join} from "path";
import {Server, credentials, loadPackageDefinition} from "@grpc/grpc-js";
import {loadSync} from "@grpc/proto-loader";
import {RootModule} from "@typeix/resty";
import {GrpcConfiguration, grpcServer, pipeGrpc, shutdownGrpc} from "@typeix/resty-grpc";

const FIXTURES = join(import.meta.dirname, "..", "fixtures");
const definition = loadSync([join(FIXTURES, "hello.proto")], {
  keepCase: true, longs: String, enums: String, defaults: true, oneofs: true
});
const pkg: any = loadPackageDefinition(definition);

@GrpcConfiguration({protoPath: [join(FIXTURES, "hello.proto")]})
@RootModule({shared_providers: [], controllers: [GreeterController]})
class Application {}

let server: Server;
let port: number;

beforeAll(async () => {
  server = grpcServer({});
  const result = await pipeGrpc(server, Application);   // port 0: the OS chooses
  port = result.port;
});

afterAll(async () => {
  await shutdownGrpc(server, {timeoutMs: 500});
});
```

`port: 0` is what keeps parallel suites from colliding, and it is why `pipeGrpc` reports the bound
port rather than the requested one.

## A unary assertion

```ts
function unary(client: any, method: string, request: any = {}, metadata?: Metadata): Promise<any> {
  return new Promise((resolve, reject) => {
    const args: Array<any> = [request];
    if (metadata !== undefined) {
      args.push(metadata);
    }
    args.push((error: any, value: any) => error ? reject(error) : resolve(value));
    client[method](...args);
  });
}

it("should answer through DI", async () => {
  const client = new pkg.hello.HelloService(`127.0.0.1:${port}`, credentials.createInsecure());
  try {
    await expect(unary(client, "SayHello", {name: "ada"}))
      .resolves.toEqual({message: "Hello, ada"});
  } finally {
    client.close();
  }
});
```

Close the client in `finally`: an open client keeps the event loop alive, and a failing assertion
would then hang the suite instead of failing it.

## A status assertion

`rejects.toMatchObject({code})` is the idiom — a rejected gRPC call is an `Error` carrying `code` and
`details`:

```ts
it("should refuse an unknown token", async () => {
  const metadata = new Metadata();
  metadata.set("authorization", "Bearer nope");
  await expect(unary(client, "SayHello", {name: "ada"}, metadata))
    .rejects.toMatchObject({code: status.UNAUTHENTICATED});
});
```

## A stream assertion

A streaming call has no callback; the status arrives as an `error` event:

```ts
it("should keep the items sent before a failure", async () => {
  const outcome = await new Promise<{items: Array<string>; code?: number}>((resolve) => {
    const items: Array<string> = [];
    const call = client.Failing({id: "z"});
    call.on("data", (item: any) => items.push(item.data.toString("utf8")));
    call.on("error", (error: any) => resolve({items, code: error.code}));
  });
  expect(outcome.items).toEqual(["before"]);
  expect(outcome.code).toBe(status.ABORTED);
});
```

## Per-call isolation

The property worth a dedicated test, because a per-connection controller would pass every other test
and fail this one:

```ts
it("should give each concurrent call its own controller instance", async () => {
  const replies = await Promise.all([
    unary(client, "SayHello", {name: "one"}),
    unary(client, "SayHello", {name: "two"}),
    unary(client, "SayHello", {name: "three"})
  ]);
  expect(replies.map(item => item.message)).toEqual(["Hello, one", "Hello, two", "Hello, three"]);
});
```

A stronger version writes to a controller field and reads it back, which only passes if the instance
is per call.

## Deadlines and cancellation

Both are observable, and both are easy to get wrong in production, so assert them:

```ts
it("should abort the handler signal when the deadline passes", async () => {
  const error = await new Promise<any>(resolve => {
    const call = client.Download({id: "slow"}, {deadline: Date.now() + 100});
    call.on("data", () => undefined);
    call.on("error", (problem: any) => resolve(problem));
  });
  expect(error.code).toBe(status.DEADLINE_EXCEEDED);
});
```

The server-side flag may be set a tick after the client returns — the client's deadline and the
server's timer fire at the same instant — so poll for it rather than asserting immediately:

```ts
async function waitFor(predicate: () => boolean, timeout = 5000): Promise<void> {
  const started = Date.now();
  while (!predicate()) {
    if (Date.now() - started > timeout) {
      throw new Error("timed out waiting for the condition");
    }
    await new Promise(resolve => setTimeout(resolve, 10));
  }
}

await waitFor(() => observed.aborted === true);
```

## Boot errors

A wrong controller never reaches a socket, so it is a plain expectation — no server needed:

```ts
it("should reject an rpc the proto does not declare", async () => {
  const {moduleInjector} = await createModuleInjector(WrongApplication);
  const {definitions} = getGrpcDefinitions(moduleInjector);
  expect(() => validateDefinitions(definitions, protos.services))
    .toThrow(/@Unary\(\) stat on vault.VaultService: no rpc "stat"/);
});
```

`createModuleInjector` comes from `@typeix/resty`, `getGrpcDefinitions` and `validateDefinitions` from
this package — which is why both are exported.

## What the package suite covers

| Area | Specs |
|---|---|
| proto loading and the service index | `helpers/proto-spec` |
| discovery against a real module graph | `helpers/discovery-graph-spec` |
| boot validation, every error message | `helpers/discovery-spec` |
| `inferMethods` | `helpers/infer-spec` |
| configuration and merge rules | `decorators/configuration-spec` |
| the binder over a socket | `server/server-spec` |
| deadlines and cancellation | `server/deadline-spec` |
| interceptors, health, reflection | `server/interceptors-spec` |
| server options, TLS branch, port binding | `server/server-config-spec` |
| rules and the two denial statuses | `security/guard-spec` |

## Next

- [Operations](operations.md) — what the health and reflection specs assert
- [Security](security.md) — the rule adapter under test
- [Package reference](../../packages/resty-grpc.md) — the exports a test uses
