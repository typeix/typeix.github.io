---
template: main.html
title: AI middleware
description: >-
  Wrapping every model of every provider with @typeix/resty-ai: the middleware hooks, the order the
  chain runs in, and the four things worth knowing before you write one.
---
# AI middleware

`@AIConfiguration({middleware})` hands a chain of SDK middlewares to the provider registry, which
wraps **every model of every provider** with it. The package never wraps a model itself, so a chain
declared here runs for a route, for a `@AIModel()` parameter and for the engine alike — they all
resolve their model through the registry, and there is no second place to configure it.

```ts
@AIConfiguration({
  providers: [{name: "cloud", type: "openai"}],
  middleware: [budget, timing]
})
```

## The hooks

A middleware is a `LanguageModelV4Middleware` — the type lives in `@ai-sdk/provider`, which ships
with `ai` — an object carrying `specificationVersion: "v4"` and any of these:

| hook | runs | receives |
|---|---|---|
| `transformParams` | before every call | `{type, params, model}`, where `type` is `"generate"` or `"stream"` |
| `wrapGenerate` | around a buffered call | `{doGenerate, doStream, params, model}` |
| `wrapStream` | around a streamed call | `{doGenerate, doStream, params, model}` |
| `overrideProvider`, `overrideModelId`, `overrideSupportedUrls` | at resolution | `{model}`, to change what the provider reports |

```ts
/** a ceiling no route can ask its way past */
const budget = {
  specificationVersion: "v4",
  transformParams: async ({params}) => ({
    ...params,
    maxOutputTokens: Math.min(params.maxOutputTokens ?? 512, 512)
  })
};

/** what every call cost, by model */
const timing = {
  specificationVersion: "v4",
  wrapGenerate: async ({doGenerate, model}) => {
    const started = Date.now();
    try {
      return await doGenerate();
    } finally {
      logger.info({model: `${model.provider}>${model.modelId}`, ms: Date.now() - started});
    }
  },
  wrapStream: async ({doStream, model}) => {
    const started = Date.now();
    try {
      return await doStream();
    } finally {
      logger.info({model: `${model.provider}>${model.modelId}`, ms: Date.now() - started});
    }
  }
};
```

`doGenerate()` and `doStream()` take no argument: the parameters are already bound. `params` inside a
`wrap` hook is what every `transformParams` before it produced.

## The chain is an order

The first middleware transforms first and the last sits directly around the model, so each
`transformParams` sees the output of the one before it:

```text
outer.transformParams(temperature 0.9)
  outer.wrapGenerate(0.1)
    inner.transformParams(0.1)
      inner.wrapGenerate(0.2)
        doGenerate(0.2)
```

That is why `pipeAI(server, Class, {middleware})` *concatenates* onto the declared chain instead of
replacing it: **declared first means outermost**. A test that needs a different cap adds its own
middleware and keeps the application's.

## Four things worth knowing

**One instance for the whole application.** The objects come from the `@AIConfiguration` object
literal and are built once at boot, and the hooks receive nothing but the call — so a middleware
cannot see the request. A per request concern belongs in a tool, an interceptor or `@AiContext()`.

**A stream is not over when the wrapper returns.** `doStream()` resolves once the provider has set
the call up, before the deltas flow, so a `wrapStream` that times the call measures the time to the
first chunk rather than the whole generation.

**The chain is applied once per model id.** `AiModelRegistry` caches what it resolves, so a route
that runs a thousand times does not wrap a thousand times. The SDK's own registry would hand out a
fresh wrapper per lookup — the cache is what makes one wrapped model per id.

**Nothing declared, nothing wrapped.** Without `middleware` the registry hands out the bare model.
To wrap one call instead of the application, use the SDK's `wrapLanguageModel` on the model you build
yourself.

## What to reach for

| want | use |
|---|---|
| a ceiling on tokens, steps or temperature | `transformParams` |
| latency, cost or a trace id per call | `wrapGenerate` / `wrapStream` |
| a different provider or model name reported | `overrideProvider` / `overrideModelId` |
| something per request | an interceptor or a tool — a middleware cannot see it |
| a refusal before the model | a gating interceptor: [Security](security.md) |

The SDK ships a few of its own — `extractReasoningMiddleware`, `simulateStreamingMiddleware`,
`addToolInputExamplesMiddleware` — and they take the same shape.

!!! warning "A middleware is not a budget"

    `transformParams` can cap a single call, and `AiUsageTracker` can tell you what a call cost, but
    neither remembers what the application has spent across requests. A spend limit needs somewhere
    to keep a counter, which is the application's job — the middleware is where the check goes once
    you have one.

## Next

- [Usage](usage.md) — the lifecycle and the published services
- [Providers](providers.md) — what the chain is wrapped around
- [Testing](testing.md) — asserting that a middleware reached the provider