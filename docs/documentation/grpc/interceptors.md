---
template: main.html
title: Interceptors
description: >-
  Interceptors in resty-grpc: one function around an rpc, applied application wide then per
  controller, running before the controller is built.
---
# Interceptors

An interceptor wraps one rpc. It runs **before the controller is built**, so a refusal costs nothing,
and it can replace the reply, which is how a cache is written.

```ts
import {GrpcInterceptor} from "@typeix/resty-grpc";

export const timing: GrpcInterceptor = async (context, next) => {
  const started = Date.now();
  try {
    return await next();
  } finally {
    logger.debug(`${context.path} took ${Date.now() - started}ms`);
  }
};
```

## What the context carries

| Field | Value |
|---|---|
| `path` | `/vault.VaultService/Stats` |
| `rpc` | `Stats` |
| `metadata` | the incoming `Metadata` |
| `call` | the grpc-js call, with `cancelled` and `getDeadline()` |

## Applying them

Per controller — every rpc of that class:

```ts
@GrpcController({
  service: "vault.VaultService",
  interceptors: [timing]
})
export class VaultController {}
```

Application wide — every rpc mounted by that call:

```ts
await pipeGrpc(grpcServer(), Application, {interceptors: [audit]});
```

Both together run **application wide first, then the controller's**, the same order resty uses for an
http request. That is deliberate: the two pipelines read the same way.

They do **not** share interceptor instances, though. An http interceptor is a class implementing
`RequestInterceptor.invoke(request)` over `{handler, injector, route, request, response, args}`; a
gRPC one is a function `(context, next)` over `{path, rpc, metadata, call}`. What carries over is the
ordering and the around-middleware shape, not the code. For security there is a real bridge — see
[Security](security.md) — and for anything else, write one interceptor per transport.

## Three jobs an interceptor does well

### Timing and logging

```ts
export const timing: GrpcInterceptor = async (context, next) => {
  const started = Date.now();
  const outcome = await next().then(
    value => ({value}),
    error => ({error})
  );
  logger.info({
    rpc: context.path,
    ms: Date.now() - started,
    failed: "error" in outcome
  });
  if ("error" in outcome) {
    throw outcome.error;
  }
  return outcome.value;
};
```

### Refusing a call

```ts
export const requireTenant: GrpcInterceptor = async (context, next) => {
  if (context.metadata.get("x-tenant").length === 0) {
    throw new GrpcError(status.INVALID_ARGUMENT, "x-tenant is required");
  }
  return next();
};
```

Throwing refuses the call, and the thrown value goes through the same status mapping as a handler
throw — so a `GrpcError` reaches the client intact and an ordinary `Error` is masked.

### Replacing the reply

```ts
export const cache = (store: Map<string, unknown>): GrpcInterceptor => async (context, next) => {
  const key = context.path;
  if (store.has(key)) {
    return store.get(key);
  }
  const value = await next();
  store.set(key, value);
  return value;
};
```

## What an interceptor cannot do

| Not possible | Why |
|---|---|
| read the request body before the controller | it can read `metadata`, not the message — the binder decodes the request per rpc |
| change the status of a stream after it started | gRPC commits the status once the first message is sent |
| run per message inside a stream | it wraps the whole rpc, not each item |
| replace the controller's providers | a per-call provider belongs to the injector, which the handler's own scope owns |

For anything that needs the message, do it in the handler; for anything that needs each stream item,
do it inside the generator.

## Where `guard` fits

`guard` from `@typeix/resty-grpc` **is** an interceptor — see [Security](security.md):

```ts
@GrpcController({
  service: "vault.VaultService",
  interceptors: [guard("inGrant('ADMIN')")]
})
```

Because it is an ordinary interceptor, it composes with yours, and the order in the array is the
order it runs.

## Next

- [Security](security.md) — the rule adapter
- [Errors](errors.md) — the masking a thrown interceptor value goes through
- [Testing](testing.md) — asserting an interceptor ran, and that it refused
