---
template: main.html
title: AI security
description: >-
  Guarding an AI endpoint with @typeix/resty-security: why the routes are covered by the guard chain,
  how to read the identity, and how tool approval puts a human in the loop.
---
# AI security

An AI route is a route. `pipeAI` registers its endpoints with resty's own `createRouteDefinition` and
`createRouteHandler` — the same path an application controller takes — so the global interceptor
chain, and with it the `@typeix/resty-security` guard chain, covers them like any other endpoint.

That is the whole reason the package does not register a plain handler with `router.post`: a plain
handler would bypass the chain, and the AI endpoint would become the one unauthenticated route in the
application — the one that spends money.

```ts
await pipeServer(server, Application);   // publishes the guard chain
await pipeAI(server, Application);       // registers the AI routes through it
```

`pipeAI` reads `SERVER_CONFIG` off the injector and hands it to `createRouteHandler`, which is how the
application-wide interceptors get there.

## Application wide rules

Nothing AI specific is needed: the rules are declared once, on the root module, and they cover the AI
routes because those are routes.

```ts
import {SecurityConfiguration} from "@typeix/resty-security";

@SecurityConfiguration({
  authenticator: (store: UsersStore, authenticator: DefaultAuthenticator) => authenticator
    .add(new LoginChecker(store, new ScryptPasswordHasher())),
  guards: guards => guards
    .match("/health", "allow()")
    .anyRequest("identified()")
})
@RootModule({shared_providers: [UsersStore, DefaultAuthenticator], controllers: []})
class Application {}
```

With that, `POST /agent/support` requires a credential, and a request without one is refused by the
guard chain **before** the payload is buffered and before a model is called. The rule syntax, the
authenticators and the difference between 401 and 403 are in the
[security documentation](../security/quick-start.md).

```bash
# no credential: 401, and no model was called
curl -i -X POST http://localhost:8080/agent/support \
  -H 'content-type: application/json' \
  -d '{"messages":[{"role":"user","content":"hi"}]}'

# the same request with a credential the store accepts
curl -i -N -u ada:secret http://localhost:8080/agent/support \
  -H 'content-type: application/json' \
  -d '{"messages":[{"role":"user","content":"hi"}]}'
```

## Per route rules

`@Guard()` is a resty method decorator, and resty picks method interceptors up from the route
definition by decorator — which is exactly how an AI route is built. So it works on an `@Chat` or
`@Complete` method like anywhere else:

```ts
import {Guard} from "@typeix/resty-security";
import {AIController, Chat, Messages} from "@typeix/resty-ai";

@AIController({path: "/agent"})
export class AgentController {
  @Chat({model: "fast"})
  async support(@Messages() messages: Array<any>): Promise<void> {
  }

  @Chat({path: "/refund", model: "smart", tools: ["order.refund"]})
  @Guard("inGrant('SUPPORT_REFUND')")
  async refund(@Messages() messages: Array<any>): Promise<void> {
  }
}
```

A rule that does not hold ends the request inside the chain, so the handler never runs, no payload is
buffered and no model is called.

```bash
# identified, but without SUPPORT_REFUND
curl -i -u ada:secret -X POST http://localhost:8080/agent/refund \
  -H 'content-type: application/json' \
  -d '{"messages":[{"role":"user","content":"refund ORD-42"}]}'
```

**403**, and nothing downstream ran. An anonymous request does not even reach the rule:
`anyRequest("identified()")` refuses it with **401** first.

## Controller wide interceptors

`@AIController({interceptors})` joins the chain of that controller's routes only — the same option
resty's `@Controller` takes:

```ts
class TokenMeter {
  async invoke(method: any): Promise<any> {
    const context = method.injector.get(AI_CONTEXT) as AiRequestContext;
    method.response.setHeader("x-route", context.url);
    return undefined;
  }
}

@AIController({path: "/agent", interceptors: [TokenMeter]})
export class AgentController {}
```

The chain runs **before** the wrapper builds the model call, and the wrapper publishes `AI_CONTEXT`,
`AI_SCOPE` and `AI_OPTIONS` before it hands the request to resty — so an interceptor can read all
three. Returning `undefined` continues the chain; returning a value ends it, which is how a gating
interceptor refuses.

```bash
curl -i -N http://localhost:8080/agent/support \
  -H 'content-type: application/json' \
  -d '{"messages":[{"role":"user","content":"hi"}]}'
# < x-route: /agent/support
```

The header the interceptor set is on the response, which is the quickest way to see that the chain ran
for this route at all.

## Reading the identity

`@AiContext()` carries a lazy read of what the guard chain resolved:

```ts
@Chat({model: "smart"})
async support(@Messages() messages: Array<any>, @AiContext() ctx: AiRequestContext): Promise<any> {
  const user = ctx.identity();
  return this.ai.stream({
    messages,
    system: `You are answering ${user?.name}. Never reveal another tenant's data.`
  });
}
```

It is a **function** rather than a property because of ordering: the guard chain runs inside
resty's interceptor chain, so the identity is not on the injector yet when the wrapper builds the
context. Calling `identity()` inside the handler reads it after the chain has run. An application
without `@typeix/resty-security` simply answers `undefined`.

The token behind it is `SECURITY_IDENTITY`, which `@typeix/resty-ai` declares itself rather than
importing, so the package has no dependency on the security one:

```ts
import {SECURITY_IDENTITY} from "@typeix/resty-ai";

const identity = injector.has(SECURITY_IDENTITY) ? injector.get(SECURITY_IDENTITY) : undefined;
```

!!! warning "An identity is not available to a service"

    The identity lives on the **request** injector, so a singleton service injected into a controller
    cannot see it. Read it in the handler, or take `@AiContext()` as a parameter and pass what you
    need into the service as an argument.

## Tool approval: the human in the loop

A guard decides whether a request may run. Tool approval decides whether **one tool call** may run,
and it is a round trip rather than a convention:

```ts
@AiTool({description: "Refund an order", inputSchema: RefundSchema, needsApproval: true})
async refund(input: Refund): Promise<object> {
  return this.orders.refund(input.id, input.reason);
}
```

The stream carries a `tool-approval-request` part; the client answers with a
`tool-approval-response` message carrying the approval; only then does the tool run. A denial surfaces
as `tool-output-denied` and the model gets a round trip to react to it.

The two mechanisms answer different questions and neither replaces the other:

| | guard | tool approval |
|---|---|---|
| decides | may this **request** proceed | may this **tool call** proceed |
| decided by | the rule list, at the edge | an operator, mid conversation |
| when | before the payload is read | after the model asked |
| scope | one rule per route | one flag per tool |

!!! warning "Approval is a client contract, not a server gate"

    `needsApproval` asks the SDK to hold the call; whether an operator is actually asked is the
    client's business. A client that answers every approval with "yes" has no gate at all. For a tool
    that must never run without a human, put the check in the tool itself — it has the request, the
    identity and the injector.

## What the guard chain does not cover

- **The engine outside a route.** `AiEngine` called from a scheduled job or a service has no request,
  so no identity and no guard. Whatever authorization that path needs is the caller's.
- **A tool running later in the loop.** The guard ran once, at the edge. A tool that spends money on
  every invocation should check the identity itself, which `@AiContext()` gives it.
- **The cost of a refusal.** A refused request never reaches a model, which is the point — but a
  *successful* request that the model then routes into a five step tool loop costs five calls. The
  guard cannot see that; `limits.maxSteps` and `limits.maxOutputTokens` can, and
  [Middleware](middleware.md) can enforce a budget.

## Next

- [Parameters](parameters.md) — `@AiContext()` and `identity()`
- [Tools](tools.md) — `needsApproval` and the allowlist
- [Usage](usage.md) — the lifecycle, and where the chain runs
- [Security documentation](../security/quick-start.md) — rules, authenticators, 401 versus 403