---
template: main.html
title: AI configuration
description: >-
  Every @typeix/resty-ai option: what @AIConfiguration declares, what pipeAI overrides, the merge
  rules per key, and the values refused at declaration time.
---
# AI configuration

`@AIConfiguration` declares the application's settings on the root module. `pipeAI(server, Class,
config)` may override them with an explicit object, merged **per key**.

```ts
@AIConfiguration({
  separator: ">",
  providers: [{name: "cloud", type: "openai"}],
  default: "cloud>gpt-5-mini",
  limits: {maxSteps: 6, maxOutputTokens: 2048}
})
@RootModule({shared_providers: [], controllers: [AgentController]})
class Application {}
```

The decorator belongs on the class passed to **both** `pipeServer` and `pipeAI`. Applying it to a
feature module has no effect, because `pipeAI` only reads the root module.

## Every option

| option | default | meaning |
|---|---|---|
| `providers` | — | the provider descriptors, **required** |
| `separator` | `":"` | between the provider namespace and the model id |
| `default` | — | model used when a route names none |
| `aliases` | — | alias to model id, expanded before resolution |
| `middleware` | — | SDK middlewares wrapped around every model |
| `limits` | — | application wide defaults every route inherits |
| `tools` | — | raw SDK tool objects, next to the discovered ones |
| `stream` | `"ui"` | wire format of a streamed response |
| `errorMasking` | `false` | replace a provider message once it could reach a client |
| `maskedMessage` | — | the message a masked error carries; each framing has its own fallback, see [Errors](errors.md) |
| `strict` | `false` | turn boot diagnostics into a failure |

### `limits`

| option | meaning |
|---|---|
| `maxSteps` | the number of model steps, mapped onto the SDK's `stopWhen`; the SDK default is one |
| `maxOutputTokens` | generated tokens per step |
| `timeoutMs` | whole call timeout |
| `maxBodyBytes` | refuse a larger payload with 413 before anything is buffered |

A route that sets the same setting wins; `limits` is the fallback, not a ceiling. The per family
`maxRetries` and `timeoutMs` on a provider descriptor apply to every route of that descriptor and are
only used when neither the route nor `limits` set one.

### `tools`

Keyed by the name the model calls them by, which is the shape a `ToolSet` already has:

```ts
@AIConfiguration({
  tools: {
    "order.find": tool({description: "…", inputSchema: …, execute: async input => …})
  }
})
```

A discovered `@AiTool` and a hand written `tool({...})` end up in the same object, and a route that
narrows with `tools: [...]` narrows both. See [Tools](tools.md).

## Overriding at boot

```ts
await pipeAI(server, Application, {
  limits: {maxSteps: 2},
  providers: [{name: "fake", type: "factory", factory: () => fakeProvider()}]
});
```

The explicit object wins on every key it sets — but "wins" is per key, and the three collection
options behave differently from the scalars:

| option | how an explicit object combines with the declared one |
|---|---|
| scalars (`separator`, `default`, `stream`, `errorMasking`, …) | replaced |
| `limits` | merged **per key**, so changing `maxSteps` keeps the declared `maxBodyBytes` |
| `aliases` | merged by alias, so one alias can be changed without repeating the map |
| `providers` | merged **by name**: an existing namespace is overwritten field by field, a new one is appended |
| `middleware` | **concatenated**, declared first — a chain is an order, not a set |

That is what makes a test possible without touching the class: the application keeps its real
providers for production and a spec passes a double.

```ts
/** the declared maxBodyBytes survives */
await pipeAI(server, Application, {limits: {maxSteps: 2}});
```

## What is refused, and when

`@AIConfiguration` validates the shape TypeScript cannot see, and throws **at class definition
time** — before the process boots, next to the declaration that caused it:

| mistake | error |
|---|---|
| no `providers` | `@AIConfiguration: providers must be an array` |
| a name that is not an identifier | `… name must start with a letter and contain only letters, digits, "_" and "-"` |
| a name containing the separator | `… name "cloud>backup" must not contain the separator ">"` |
| the same namespace twice | `… name "cloud" is declared twice` |
| an unknown `type` | `… type of "gpu" must be one of openai, anthropic, …` |
| neither a `type` nor a `factory` | `… "cloud" needs either a type or a factory` |
| a `factory` that is not a function | `… factory of "bedrock" must be a function` |
| an alias that is not a string | `… aliases "fast" must map to a model id string` |
| `middleware` that is not an array | `@AIConfiguration: middleware must be an array` |
| `tools` that is not an object | `@AIConfiguration: tools must be an object of tool name to tool` |
| `stream` that is neither value | `@AIConfiguration: stream must be "ui" or "text", received "sse"` |
| a limit that is not a positive integer | `@AIConfiguration: limits maxSteps must be a positive integer, received 0` |

Two things are **not** checked here, because they need the whole application:

- a model no declared provider serves — reported by `pipeAI` after the routes are registered, and a
  failure under `strict`;
- a capability a route asks for that its model does not have — a warning, an error under `strict`.

See [Providers](providers.md) for both.

!!! note "The configuration is copied"

    The decorator stores a copy of the object it was given, so mutating the literal afterwards cannot
    change what `pipeAI` reads at boot.

## Reading it back

Two helpers expose the declared configuration, which is what an extension or a test needs:

```ts
import {aiConfigurationOf, mergeAIConfiguration} from "@typeix/resty-ai";

const declared = aiConfigurationOf(Application);          // undefined when no decorator
const effective = mergeAIConfiguration(declared, {limits: {maxSteps: 2}});
```

`mergeAIConfiguration` is the same function `pipeAI` calls, so a spec can compute the effective
configuration without booting.

## Next

- [Providers](providers.md) — the descriptors
- [Controllers and routes](controllers.md) — the per route options
- [Errors](errors.md) — `errorMasking`, `maskedMessage`, `limits.maxBodyBytes`