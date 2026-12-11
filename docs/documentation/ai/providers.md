---
template: main.html
title: AI providers
description: >-
  The @typeix/resty-ai provider layer: the six families and the factory escape hatch, presets, API
  keys, aliases, the model id, and the capabilities a boot diagnostic checks a route against.
---
# AI providers

`@AIConfiguration({providers})` declares the provider families. Each descriptor is built **once, at
boot** — a provider is stateless and cheap, and building it per request would put a `require` and a
factory call on the hot path.

```ts
@AIConfiguration({
  separator: ">",
  default: "cloud>gpt-5-mini",
  providers: [
    {name: "cloud", type: "openai", apiKey: process.env.OPENAI_API_KEY},
    {name: "claude", type: "anthropic"},
    {name: "gemini", type: "google"},
    {name: "router", type: "openai-compatible", baseURL: "https://openrouter.ai/api/v1",
     apiKey: process.env.ROUTER_KEY, includeUsage: true},
    {name: "ollama", type: "ollama"},
    {name: "gpu", type: "vllm", baseURL: "http://gpu-node:8000/v1", models: ["Qwen/Qwen3-32B"]},
    {name: "bedrock", type: "factory", factory: () => createAmazonBedrock({region: "eu-central-1"})}
  ],
  aliases: {
    fast: "ollama>llama3.2:3b",
    smart: "claude>claude-sonnet-4-5"
  }
})
```

## The families

| `type` | package | factory | API key from |
|---|---|---|---|
| `openai` | `@ai-sdk/openai` | `createOpenAI` | `OPENAI_API_KEY` |
| `anthropic` | `@ai-sdk/anthropic` | `createAnthropic` | `ANTHROPIC_API_KEY` |
| `google` | `@ai-sdk/google` | `createGoogleGenerativeAI` | `GOOGLE_API_KEY` |
| `openai-compatible` | `@ai-sdk/openai-compatible` | `createOpenAICompatible` | — |
| `ollama` | `@ai-sdk/openai-compatible` | `createOpenAICompatible` | — |
| `vllm` | `@ai-sdk/openai-compatible` | `createOpenAICompatible` | — |
| `factory` | yours | yours | yours |

The package is required at the moment a descriptor asks for it and nowhere else, so an application
that only declares an `ollama` descriptor never loads `@ai-sdk/anthropic`. A missing package is
reported as a name and an install command at boot:

```text
@typeix/resty-ai requires the package "@ai-sdk/anthropic", install it with: npm install @ai-sdk/anthropic
```

!!! note "There is no `@ai-sdk/vllm`"

    vLLM and Ollama are reached through `@ai-sdk/openai-compatible`, because both servers speak the
    OpenAI wire format. The community `ollama-ai-provider@1` is on the **v1** provider spec and
    `ai@7` refuses it with `AI_UnsupportedModelVersionError: Unsupported model version v1`; the
    providers that work are `ollama-ai-provider-v2` and `ai-sdk-ollama`, or the compatible shim this
    package uses.

## Presets

`ollama` and `vllm` are presets of `openai-compatible`. What a preset changes is the defaults:

| type | `baseURL` | `maxRetries` |
|---|---|---|
| `ollama` | `http://127.0.0.1:11434/v1` | `0` |
| `vllm` | `http://localhost:8000/v1` | `0` |

A local server is a different failure mode from a cloud one: a 429 deserves a retry, an unloaded
model behind a GPU node deserves one clear error. Hence `maxRetries: 0`, which is also what makes
`{name: "ollama", type: "ollama"}` work with no configuration at all.

The descriptor wins over the preset, so `baseURL` overrides the local address and `maxRetries` the
zero:

```ts
{name: "gpu", type: "vllm", baseURL: "http://gpu-node:8000/v1", maxRetries: 2}
```

## Descriptor fields

| field | meaning |
|---|---|
| `name` | the namespace, the part before the separator. **Required.** |
| `type` | the family. A descriptor needs either a `type` or a `factory`; there is no default |
| `apiKey` | falls back to the conventional environment variable of the family |
| `baseURL` | the endpoint; filled in by the presets for `ollama` and `vllm` |
| `headers` | extra request headers |
| `includeUsage` | ask an OpenAI compatible server for usage figures |
| `models` | the models this descriptor serves — informational, used by the boot diagnostics |
| `capabilities` | overrides of what the family can do, see below |
| `maxRetries` | retries for a failed call |
| `timeoutMs` | whole call timeout, applied to every route of the descriptor |
| `options` | forwarded to the SDK factory of the family, unchanged |
| `factory` | build the provider yourself; **wins over `type`** |

A name has to survive being a prefix of a model id, so it must start with a letter and contain only
letters, digits, `_` and `-` — and must not contain the separator. Both are refused at declaration
time, next to the declaration that caused them:

```text
@AIConfiguration: providers name "cloud>backup" must not contain the separator ">"
@AIConfiguration: providers name "cloud" is declared twice
```

`factory` is the only way to reach a provider this package has never heard of — a Bedrock or Vertex
model, a gateway, a hand written `LanguageModel`. It may return a promise, which is what lets a
provider be built from asynchronous configuration.

## The model id

A route names a model as `namespace>model`, using the configured `separator` (`":"` by default, like
the SDK). The registry expands it, so three spellings reach the same provider:

| spelling | resolves to |
|---|---|
| `"cloud>gpt-5"` | the `cloud` descriptor, model `gpt-5` |
| `"smart"` | the alias `smart`, then whatever it maps to |
| *omitted* | `default`, when the application declared one |

Aliases are expanded **here**, not published as an SDK provider namespace, so `@Chat({model: "fast"})`
reads as a name and not as `aliases>fast`. An alias may point at another alias; a cycle is refused
with `the alias "a" points at itself`.

An id that resolves to nothing is refused with both the SDK's reason and the list of what this
application declared:

```text
@typeix/resty-ai: cannot resolve the model "nowhere>m1" - No such provider: nowhere
                   (available providers: cloud). Declared providers: cloud, claude, ollama
```

The two lists answer different questions: the SDK's names the providers **it** was given, this
package's names the descriptors **you** declared — which is the one you forgot.

## Capabilities

A provider behind an OpenAI compatible shim is **not** the same model as the first party one. Tool
calling depends on how the server was started — vLLM needs a tool choice flag and a tool call parser,
and Ollama's `/v1` surface is a subset of its native API — and structured output is not guaranteed at
all. So each family carries what it can do, and a route is checked against it at boot:

| `type` | `tools` | `structuredOutput` | `reasoning` | `streaming` |
|---|---|---|---|---|
| `openai`, `anthropic`, `google`, `factory` | ✓ | ✓ | ✓ | ✓ |
| `openai-compatible`, `ollama`, `vllm` | ✓ | ✗ | ✗ | ✓ |

`capabilities` on a descriptor overrides the family default, field by field:

```ts
{name: "gpu", type: "vllm", capabilities: {structuredOutput: false, tools: false}}
```

The check runs over every declared route once `pipeAI` has registered them:

```text
[resty-ai] POST /agent/summarize targets "gpu>Qwen3-32B" which declares no structured output support,
           the output specification will not be enforced
[resty-ai] POST /agent/support targets "gpu>Qwen3-32B" which declares no tool support,
           the tools [order.find] will not be reachable by the model
```

Three findings are possible: a tool list the model cannot reach, a structured output specification
that will not be enforced, and a `@Chat` route on a model that does not stream. A model no declared
provider serves is always an **error**; the three above are warnings.

`strict: true` promotes every diagnostic to an error and fails the boot:

```text
@typeix/resty-ai: 2 boot diagnostic(s) - POST /agent/support targets "gpu>Qwen3-32B" which …; …
```

That is the point of the whole mechanism: an application that ships to production would rather not
boot than discover in traffic that a tool never reached the model.

!!! warning "Capabilities are a declaration, not a probe"

    The package never asks a server what it supports. A descriptor that claims `tools: true` against
    a server started without a tool call parser will still silently ignore the tool list — the
    diagnostic only catches the gap someone remembered to declare.

## Reading the registry

`AiModelRegistry` is published on every module injector, so a controller or a service can ask it
directly:

```ts
import {Inject} from "@typeix/resty";
import {AiModelRegistry} from "@typeix/resty-ai";

@Injectable()
export class Directory {
  @Inject() private readonly registry: AiModelRegistry;

  list(): object {
    return {
      providers: this.registry.providerNames(),
      models: this.registry.list(),
      capabilities: this.registry.capabilitiesOf("smart"),
      descriptor: this.registry.descriptorOf("smart")
    };
  }
}
```

| member | returns |
|---|---|
| `languageModel(id?)` | the model, wrapped with the configured middleware; the `default` when `id` is omitted |
| `embeddingModel(id)` | the embedding model of a provider |
| `has(id)` | whether an id resolves — the question a boot diagnostic asks |
| `list()` | every model id the registry can serve, aliases included |
| `providerNames()` | the declared provider namespaces |
| `descriptorOf(id?)` | the descriptor behind an id |
| `capabilitiesOf(id?)` | what that descriptor's model can do |

`list()` reports `namespace>*` for a descriptor that declared no `models`, because the registry does
not invent a model list — it resolves ids, it does not enumerate them.

Models are cached per id, so the middleware chain is applied once per id rather than on every lookup;
the SDK's own registry would hand out a fresh wrapper each time.

## Next

- [Usage](usage.md) — the lifecycle and the published services
- [Controllers and routes](controllers.md) — naming a model on a route
- [Middleware](middleware.md) — wrapping every model of every provider
- [Configuration](configuration.md) — every option