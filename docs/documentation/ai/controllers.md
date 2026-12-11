---
template: main.html
title: AI controllers and routes
description: >-
  @AIController, @Chat and @Complete in @typeix/resty-ai: how a route is mounted, the two method
  shapes, every generation option, and what the wrapper does with the return value.
---
# AI controllers and routes

`@AIController` is a resty `@Controller` with AI routes. The class still belongs in a feature
module's `controllers` or in `@RootModule({controllers})`, and `pipeAI` discovers it from the live
module injector — the same walk `pipeServer` does for ordinary routes.

```ts
import {Inject} from "@typeix/resty";
import {AIController, AiEngine, Chat, Complete, Messages, Prompt} from "@typeix/resty-ai";

@AIController({path: "/agent", providers: [OrderTools]})
export class AgentController {
  @Inject() private readonly ai: AiEngine;

  @Chat({model: "smart", system: "You are a support agent.", tools: ["order.find"]})
  async support(@Messages() messages: Array<any>): Promise<void> {
  }

  @Complete({model: "fast"})
  async classify(@Prompt() prompt: string): Promise<object> {
    const {text} = await this.ai.generate({model: "fast", prompt});
    return {text};
  }
}
```

Both are `POST`, and both answer from a shell — `-N` keeps curl from buffering the stream:

```bash
curl -N http://localhost:8080/agent/support \
  -H 'content-type: application/json' \
  -d '{"messages":[{"role":"user","content":"where is ORD-42"}]}'

curl http://localhost:8080/agent/classify \
  -H 'content-type: application/json' \
  -d '{"prompt":"hello"}'
```

| option | meaning |
|---|---|
| `path` | mount path of the controller, appended to the module path |
| `providers` | built for every request that reaches one of its routes |
| `interceptors` | join the chain of this controller's routes only |

`providers` and `interceptors` mean exactly what they mean on a resty `@Controller`.

!!! note "Why the decorator applies resty's `@Controller` too"

    Not duplication. resty builds a route from the `Controller` metadata of a class —
    `createRouteDefinition` reads it and `createRouteHandler` takes the providers from it — so a
    class carrying only an AI record would be invisible to the router. `pipeServer` ignores the class
    either way, because it only registers methods decorated with an HTTP verb.

## Where a route lands

The path is composed the way resty composes an ordinary one: **module path, controller path, method
path**, with the method path defaulting to the method name.

```ts
@RootModule({path: "/v1", controllers: []})          // /v1
@AIController({path: "/agent"})                      // /v1/agent
class AgentController {
  @Chat() async support(...) {}                      // /v1/agent/support
  @Chat({path: "/triage"}) async triage(...) {}      // /v1/agent/triage
}
```

A trailing slash is dropped and a missing leading one is added, so `/agent/`, `agent` and `/agent`
are the same mount.

```bash
curl -N http://localhost:8080/v1/agent/support \
  -H 'content-type: application/json' \
  -d '{"messages":[{"role":"user","content":"hi"}]}'

curl -N http://localhost:8080/v1/agent/triage \
  -H 'content-type: application/json' \
  -d '{"messages":[{"role":"user","content":"hi"}]}'
```

## The two methods

| decorator | transport | who writes the response | use it for |
|---|---|---|---|
| `@Chat(options?)` | `POST`, streamed | the wrapper, through `pipeStream` | a conversation, a tool loop, anything long |
| `@Complete(options?)` | `POST`, buffered | the router, like any other result | a classification, an extraction, a summary |

Both are `POST`. There is no `GET` on purpose: a generation is a side effecting call with a body,
and a cacheable `GET` that costs money is a bug waiting for a prefetcher.

## The two shapes of a `@Chat` method

**Return nothing**, and the wrapper builds the call from the decorator options, the `@Messages()` /
`@Prompt()` parameters and the published registry:

```ts
@Chat({model: "fast"})
async support(@Messages() messages: Array<any>): Promise<void> {
}
```

This is the shape almost every route wants, and the one that keeps a controller free of SDK types.

**Return a call you built yourself**, and the wrapper pipes it instead. This is the way out for
`prepareStep`, a custom `stopWhen`, or a model chosen at runtime:

```ts
@Chat({model: "fast"})
async support(@Messages() messages: Array<any>, @AiContext() ctx: AiRequestContext) {
  return this.ai.stream({
    model: ctx.identity()?.grants.includes("ROLE_PREMIUM") ? "smart" : "fast",
    messages,
    prepareStep: async ({steps}) => ({
      toolChoice: steps.length > 2 ? "none" : "auto"
    }),
    abortSignal: ctx.abortSignal
  });
}
```

What counts as "a call you built" is decided by duck typing, not by `instanceof`: a value with a
`toUIMessageStream` method is an SDK stream result, and anything else with a `Symbol.asyncIterator`
is an async iterable of UI message chunks. An ordinary object — the `@Complete` case — is never
mistaken for one, and checking `instanceof` against the SDK would tie the package to a single loaded
copy of `ai`.

A `@Complete` method always returns its own value; the wrapper never builds a call for it.

!!! warning "`undefined` means *build the call*"

    On a `@Chat` method, returning nothing is not a way to end the request early — it is the signal
    that the wrapper should build and stream a call. A method that has decided not to generate has to
    return something, a status and a body, which the router then serialises. To stop a request before
    the handler runs at all, use a gating interceptor: [Security](security.md).

## Options

Every option is optional and falls back to `@AIConfiguration`, so a route only declares what it
changes:

```ts
@Chat({
  model: "smart",                 // an alias, or "namespace>model"
  path: "/support",               // appended to the controller path
  system: "You are a support agent.",
  tools: ["order.find"],          // the tools this route may call, all of them when unset
  stream: "text",                 // "ui" (default) or "text"
  temperature: 0.2,
  topP: 0.9,
  maxOutputTokens: 1024,
  maxSteps: 4,
  toolChoice: "auto",
  stopSequences: ["\n\n"],
  providerOptions: {openai: {reasoning: {effort: "low"}}}
})
```

| option | meaning |
|---|---|
| `model` | a model id, an alias, or `"namespace>model"` |
| `path` | the route path, defaults to the method name |
| `system` | system instructions, mapped onto the SDK's `instructions` |
| `tools` | the **names** of the discovered tools this route may call; all of them when unset |
| `stream` | the wire format of this route, overriding the application default |
| `temperature`, `topP`, `maxOutputTokens`, `toolChoice`, `stopSequences`, `providerOptions` | forwarded to the SDK unchanged |
| `maxSteps` | the number of model steps, mapped onto the SDK's `stopWhen` |
| `output` | a structured output specification, `@Complete` only |

Two of those are not SDK settings and are worth spelling out:

- **`system` becomes `instructions`.** The SDK renamed it in v7; both names are still read, one is
  the future.
- **`maxSteps` becomes `stopWhen`.** There is no `maxSteps` in v7 — the number of model steps is a
  stop condition, so the package turns it into `isStepCount(n)`. The SDK default is one step.

`limits.maxSteps` and `limits.maxOutputTokens` on `@AIConfiguration` are the application wide
version of the same two, applied to every route that does not set them.

The sampling settings are passed through untouched, which means a typo in one is a provider error
rather than a framework one. That is deliberate: a wrapper that has to be updated every time the SDK
adds a setting is a wrapper that gets left behind.

## What the wrapper does before your method runs

For one request, in this order:

1. an `AbortController` is created and wired to the response's `close` event
2. an `AiToolScope` is created — one child injector per module, for the tool instances
3. an `AiRequestContext` is built and published under `AI_CONTEXT`, with the scope under `AI_SCOPE`
   and the merged route options under `AI_OPTIONS`
4. every `@AIModel()` parameter of **this method** is resolved from the registry and published under
   its own token
5. `limits.maxBodyBytes` is checked against the declared `content-length`, and a payload over it is
   refused with 413 before anything is buffered
6. resty's `createRouteHandler` runs: the interceptor chain, then `@Body()` decoding, then the
   controller method

Step 4 is filtered by method. A resty route definition carries **every** parameter record of the
class, including the ones of the other methods, so an unfiltered lookup would resolve a `@Messages()`
token that belongs to a different route — one the body decoder never publishes for this request.

## Errors

A failure is framed by whether bytes have already been written: before the first chunk the status is
set and a JSON body travels back through the router; after it, the failure is reported **in band** by
the stream, because the headers are gone. [Errors](errors.md) covers both, and what `errorMasking`
does to a provider message.

## Next

- [Parameters](parameters.md) — `@Messages`, `@Prompt`, `@AIModel`, `@AiContext`
- [Tools](tools.md) — the `tools` allowlist and what a toolset is
- [Streaming](streaming.md) — the wire formats and the disconnect
- [Errors](errors.md) — framing, masking, correlation ids