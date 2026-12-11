---
template: main.html
title: AI tools
description: >-
  @typeix/resty-ai tools: @AiToolset and @AiTool, one instance per request from a child injector,
  input schemas, execution options, tool approval, per-route allowlists and raw SDK tools.
---
# AI tools

A tool is a **method of a provider**. It is discovered from the module metadata, and one instance is
built **per request** from a child injector — exactly like a request scoped GraphQL resolver — so
`@Inject()` dependencies, the request and the response all work inside it.

```ts
import {Inject, Injectable} from "@typeix/resty";
import {z} from "zod";
import {AiTool, AiToolset} from "@typeix/resty-ai";

@Injectable()
export class Orders {
  async refund(id: string, reason: string): Promise<object> {
    return {id, reason, refunded: true};
  }
}

@AiToolset({prefix: "order."})
export class OrderTools {
  @Inject() private readonly orders: Orders;

  @AiTool({description: "Look up an order", inputSchema: z.object({id: z.string()})})
  async find(input: {id: string}): Promise<object> {
    return this.orders.find(input.id);
  }

  @AiTool({description: "Refund an order", inputSchema: RefundSchema, needsApproval: true})
  async refund(input: {id: string, reason: string}): Promise<object> {
    return this.orders.refund(input.id, input.reason);
  }
}
```

The toolset goes into the module's `providers`, or into `@AIController({providers})` when only the
routes of one controller should reach it.

A request never calls a tool — the model does, by name — so the way to test one is to ask a route that
enabled it:

```bash
curl -N http://localhost:8080/agent/support \
  -H 'content-type: application/json' \
  -d '{"messages":[{"role":"user","content":"where is ORD-42"}]}'
```

```text
data: {"type":"tool-input-available","toolCallId":"call_1","toolName":"order.find","input":{"id":"ORD-42"}}
```

That line is the proof: the tool the model picked and the input it chose, before the tool runs.

| option | meaning |
|---|---|
| `@AiToolset({prefix})` | prefix every tool name of the class with it — `"."` by convention |
| `@AiTool({name})` | the name the model calls it by; defaults to the prefixed method name |
| `@AiTool({description})` | what the tool does, in the words the model should read |
| `@AiTool({inputSchema})` | a zod schema or a JSON schema of the input |
| `@AiTool({needsApproval})` | ask for an operator to approve the call |

A class carrying `@AiTool` methods is discovered **with or without** `@AiToolset`; the marker is what
makes the intent readable and carries the prefix.

## What the method receives

The **validated input object** as its single argument, and the SDK execution options as its second:

```ts
@AiTool({description: "Double a value", inputSchema: z.object({value: z.number()})})
async run(input: {value: number}, execution: any): Promise<object> {
  /** execution carries toolCallId, abortSignal and messages */
  return {doubled: input.value * 2};
}
```

Whatever it returns becomes the tool result. The input is validated against `inputSchema` before the
method is called, so a model that invents a shape gets an error part rather than a `undefined` field
three layers down.

**A throw is not fatal.** The SDK reports the failure as an error part on the stream and the model
gets a round trip to react to it — which is usually the right answer, because a tool that fails on one
input should not end the generation.

## One instance per request

`AiToolScope` builds one child injector **per module per request**, and the toolset instance is
resolved from it:

```ts
import {Inject} from "@typeix/resty";
import {AiContext, AiTool, AiToolset} from "@typeix/resty-ai";

@AiToolset()
export class AuditTools {
  @Inject() private readonly audit: Audit;

  @AiTool({description: "Record what the user asked"})
  async record(@AiContext() ctx: AiRequestContext): Promise<object> {
    this.audit.write(ctx.request.headers["x-request-id"]);
    return {ok: true};
  }
}
```

The request and the response are also published on the child injector under their own constructors,
the way `Router#pipe` does it — so a toolset can inject them like a controller does. `@AiContext()`
is the portable spelling, because an http2 server publishes `Http2ServerRequest` and a mock server
publishes a fake; the context reads whichever is there.

Module providers stay shared — a child injector delegates unresolved tokens to its parent — so only
the toolsets, and anything they create, are per request.

The scope is destroyed on `response.finish` **and** on `response.close`, so a client that disconnects
mid generation does not leave a toolset holding a request alive. Using one after that throws, which
is the honest answer to a fire-and-forget call inside a tool:

```text
@typeix/resty-ai: the request scope was already destroyed, the tool refund of OrderTools cannot be used
```

## Which tools a route may call

`tools` on a route is an **allowlist of names**, and it narrows both the discovered tools and the raw
ones:

```ts
@Chat({model: "smart", tools: ["order.find"]})
async support(@Messages() messages: Array<any>): Promise<void> {
}
```

Unset means every tool in the application. A name that matches nothing leaves the route with no tools
at all, which is not an error — a route that declares a tool it cannot reach is caught at boot by the
capability check instead.

```bash
# this route allows order.find only, so ask it for the refund
curl -N http://localhost:8080/agent/support \
  -H 'content-type: application/json' \
  -d '{"messages":[{"role":"user","content":"refund ORD-42"}]}'
```

```text
data: {"type":"tool-input-error","toolCallId":"call_2","toolName":"order.refund","errorText":"Model tried to call unavailable tool 'order.refund'. Available tools: order.find."}
```

The `errorText` names the tools the route actually sent, which is the cheapest way to debug an
allowlist.

Tool names must be **unique across the application**, because the model calls them by name. Two
toolsets declaring `order.find` fail the boot rather than silently shadowing each other:

```text
@typeix/resty-ai: the tool name "order.find" is declared by OrderTools and again elsewhere,
                  tool names must be unique because the model calls them by name
```

The prefix is what makes collisions unlikely: `@AiToolset({prefix: "order."})` plus `@AiTool` on
`find` is `order.find`, and `@AiTool({name: "secret"})` overrides even that.

## Approval

`needsApproval: true` maps onto the SDK tool approval setting. It is a real round trip, not a
convention: the stream carries a `tool-approval-request` part, the client answers with a
`tool-approval-response` message, and only then does the tool run.

```ts
@AiTool({description: "Refund an order", inputSchema: RefundSchema, needsApproval: true})
async refund(input: Refund): Promise<object> {
  return this.orders.refund(input.id, input.reason);
}
```

```bash
curl -N http://localhost:8080/agent/refund \
  -H 'content-type: application/json' \
  -d '{"messages":[{"role":"user","content":"refund ORD-42, the cover is torn"}]}'
```

The stream carries a `tool-approval-request` part and waits. The client answers with a
`tool-approval-response` message carrying the approval — that is what `useChat` does — and only then
does the tool run. A denial surfaces as `tool-output-denied`, and the model gets a round trip to
react to it.

The approval map is built from the tools **this route** enabled, so a tool another route left out
never asks for approval here. See [Security](security.md) for the operator side.

## Raw SDK tools

`@AIConfiguration({tools})` carries tool objects handed to the SDK as they are, keyed by the name the
model calls them by:

```ts
import {dynamicTool, tool} from "ai";
import {z} from "zod";

@AIConfiguration({
  providers: [...],
  tools: {
    "order.find": tool({
      description: "Look up an order",
      inputSchema: z.object({id: z.string()}),
      execute: async (input) => orders.find(input.id)
    }),
    "dynamic.lookup": dynamicTool({
      description: "A schema only known at runtime",
      inputSchema: z.object({q: z.string()}),
      execute: async (input) => search(input.q)
    })
  }
})
```

That is the shape a `ToolSet` already has, so a discovered `@AiTool` and a hand written `tool({...})`
end up in the same object — and a route that narrows with `tools: [...]` narrows both. It is also
how `dynamicTool()` works for a schema unknown at boot.

!!! warning "Raw tools are not dependency injected"

    A `tool({...})` in the configuration closes over whatever was in scope when the class was
    declared. It cannot `@Inject()` a service, because nothing built it from an injector. Use it for
    a closure over a value you already have, and `@AiTool` for everything else.

## What the model sees

Every tool of the application is described to the model by its `description` and its `inputSchema`,
and the route allowlist decides which of those descriptions are sent. A tool without a description is
still sent — the SDK accepts it — but the model has nothing to reason about, which is the expensive
version of a missing comment.

`AiUsageTracker` does not record tool calls; the tokens a tool loop costs land in the usage of the
call that made them.

## Next

- [Controllers and routes](controllers.md) — the `tools` allowlist
- [Streaming](streaming.md) — how a tool round trip appears on the wire
- [Security](security.md) — approval, and guarding the route that exposes a tool
- [Testing](testing.md) — calling a tool without a model