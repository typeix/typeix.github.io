---
template: main.html
title: Errors
description: >-
  Errors in resty-grpc: GrpcError for anything a caller should act on, masking for everything else,
  and the exact status a client receives for each case.
---
# Errors

A gRPC call ends with a status, not an http code. The rule is narrow on purpose: **a `GrpcError` is a
decision, anything else is a bug.**

```ts
import {status} from "@grpc/grpc-js";
import {GrpcError} from "@typeix/resty-grpc";
```

## The one error a caller should see

```ts
@Unary()
async get(@GrpcMessage() request: GetRequest): Promise<GetReply> {
  const file = await this.vault.find(request.id);
  if (file === null) {
    throw new GrpcError(status.NOT_FOUND, `no file with id ${request.id}`);
  }
  return file;
}
```

Its status and message reach the client unchanged. `details` are optional and become
`grpc-status-details-bin`:

```ts
throw new GrpcError(status.RESOURCE_EXHAUSTED, "quota exceeded", [
  {type: "text/plain", value: Buffer.from("retry-after: 60")}
]);
```

## Everything else is masked

An unexpected throw is a defect, and a caller of an internal service should not learn that the
database refused a connection to `10.0.0.4`. `errorMasking` decides what they get:

| `errorMasking` | Status | Message | Details |
|---|---|---|---|
| `"status"` (default) | `UNKNOWN` | `Internal error` | – |
| `"message"` | `UNKNOWN` | the thrown message | – |
| `"full"` | `UNKNOWN` | the thrown message | the stack |

```ts
@GrpcConfiguration({
  protoPath: ["proto/*.proto"],
  errorMasking: "full"      // only for a service called exclusively by your own code
})
```

The default exists for the same reason as `maskErrors` in `@typeix/resty-graphql`: a stack trace is
a map of the inside of your service.

## Every outcome

| Situation | Client receives |
|---|---|
| `throw new GrpcError(status.NOT_FOUND, "msg")` | `NOT_FOUND`, message intact |
| `throw new Error("…")`, masking `"status"` | `UNKNOWN`, `Internal error` |
| `throw new Error("…")`, masking `"message"` | `UNKNOWN`, the message |
| throw before the first stream write | that status, no items |
| throw after some items were written | items already sent, then the status |
| client cancels | `CANCELLED`; the handler's signal aborts |
| deadline passes | `DEADLINE_EXCEEDED`; the handler's signal aborts |
| no handler for the rpc, `partialServices: false` | a boot error, not a runtime status |
| payload over `maxReceiveMessageLength` | `RESOURCE_EXHAUSTED` |
| a rule in `guard` denies an anonymous caller | `UNAUTHENTICATED` |
| a rule in `guard` denies an identified caller | `PERMISSION_DENIED` |

## Status codes worth knowing

| Code | Number | Use |
|---|---|---|
| `OK` | 0 | never thrown |
| `CANCELLED` | 1 | the client went away |
| `UNKNOWN` | 2 | a bug, masked |
| `INVALID_ARGUMENT` | 3 | the request is malformed |
| `DEADLINE_EXCEEDED` | 4 | the deadline passed |
| `NOT_FOUND` | 5 | the resource does not exist |
| `PERMISSION_DENIED` | 7 | authenticated, not allowed |
| `RESOURCE_EXHAUSTED` | 8 | quota or size |
| `FAILED_PRECONDITION` | 9 | the system is in the wrong state |
| `ABORTED` | 10 | a stream stopped mid-way |
| `UNIMPLEMENTED` | 12 | no handler |
| `INTERNAL` | 13 | a server defect you chose to surface |
| `UNAVAILABLE` | 14 | a dependency is down |
| `UNAUTHENTICATED` | 16 | no valid credential |

`INVALID_ARGUMENT` versus `FAILED_PRECONDITION` is the split that matters most in practice: the first
means the caller sent something wrong and can fix it, the second means the state made a valid request
impossible and retrying later may work.

## Logging an unexpected throw

Masking is about the client, not the log. A masked error still belongs in the server log with its
stack:

```ts
const failing: GrpcInterceptor = async (context, next) => {
  try {
    return await next();
  } catch (error) {
    logger.error({rpc: context.path, error});
    throw error;               // the masking still applies to the client
  }
};
```

## Next

- [Interceptors](interceptors.md) — where to log, time and refuse a call
- [Security](security.md) — the two statuses a rule produces
- [Operations](operations.md) — deadlines and cancellation, and the signal a handler can observe
