---
template: main.html
title: AI usage
description: >-
  Using @typeix/resty-ai: models as dependency injected providers, AI controllers, the lifecycle of a
  streamed endpoint, the services pipeAI publishes, and the engine outside a route.
---
# AI usage

An AI endpoint is a controller method. The unit of work is a **model call**, the unit of isolation is
the **request**, and the SDK owns the protocol — streaming, tool loops, the differences between
providers — while this package owns the integration: routes discovered from the module graph, one
injector per request, tools that are dependency injected services, and a response written as a stream
instead of serialised.

Nothing here replaces the [Vercel AI SDK](https://ai-sdk.dev). `streamText`, `generateText`, `tool()`
and the provider packages are used exactly as they are documented; what is added is the part an
application would otherwise write for every endpoint.

## Wiring

```ts
import {createServer} from "http";
import {RootModule, pipeServer} from "@typeix/resty";
import {AIConfiguration, pipeAI} from "@typeix/resty-ai";

@AIConfiguration({
  providers: [{name: "cloud", type: "openai", apiKey: process.env.OPENAI_API_KEY}],
  default: "cloud>gpt-5-mini"
})
@RootModule({shared_providers: [], controllers: [AgentController]})
class Application {}

async function bootstrap() {
  const server = createServer();
  await pipeServer(server, Application);
  await pipeAI(server, Application);
  server.listen(8080);
}

bootstrap();
```

`pipeAI` needs a server that `pipeServer` already initialised — it reads the live module injector, so
what it serves matches what dependency injection provides. It returns that injector.

| `pipeAI` does | Why it matters |
|---|---|
| builds every provider once | a provider is stateless; rebuilding it per request would put a `require` on the hot path |
| scans `@AIController` methods | the routes come from the module graph, not from a hand kept list |
| registers them with `createRouteDefinition` | the same path an application controller takes, so the interceptor chain covers them |
| scans `@AiToolset` providers | tools are discovered, never registered by hand |
| publishes four services | on **every** module injector, so a feature module can inject them |
| checks the routes at boot | an unknown model is an error, a capability mismatch a warning |

The third row is the one worth stopping on. Routes go through `createRouteHandler`, **not** through
`router.post` with a plain function: a plain handler would bypass the global interceptor chain and
with it the security guard chain, so an AI endpoint would become the one unauthenticated route in the
application. See [Security](security.md).

A second `pipeAI` on the same class is refused with a warning rather than registering the routes
twice — the router would answer the first match and the duplicate would be invisible.

## The request lifecycle

```text
  POST /agent/support
          │
          ▼
    resty router
          │  global interceptors → controller interceptors → method interceptors
          │  (@typeix/resty-security's guard chain runs in there)
          ▼
    @Body() prepare — the payload is decoded here, after every interceptor
          │
          ▼
    route wrapper
          │  AiToolScope · AbortController wired to response "close" · AiRequestContext on the injector
          ▼
    controller instance, built per request
          │
          ├── @Chat that returned nothing ──▶ AiEngine.stream()
          │                                      │  registry.languageModel(id) → middleware → provider
          ▼                                      ▼
    pipeStream("ui" | "text")              the model call, with the tools of this request
          │
          ▼
    response ends → scope destroyed
```

Three properties follow from that shape:

- **The payload is read last.** `@Messages()` and `@Prompt()` are built on resty's `@Body()` through
  its `transform`, so a request an authenticator refuses is never buffered.
- **One abort signal per request.** It is handed to the model call, so a client that disconnects
  stops the generation *and* the tool loop instead of leaving a provider connection running.
- **The response is written by the wrapper, never by the router.** resty serialises a returned value
  and a stream is not a value; every branch of the router's write is guarded by `!writableEnded`, so
  nothing is written twice.

## The two route shapes

| decorator | transport | who writes the response |
|---|---|---|
| `@Chat(options?)` | `POST`, streamed | the wrapper — `pipeStream` |
| `@Complete(options?)` | `POST`, buffered | the router, like any other result |

Both take the same options and both are optional in every field. A `@Chat` method has two shapes:
return nothing and the wrapper builds the call from the decorator and the parameters, or return a
call you built yourself. The details, and every option, are in
[Controllers and routes](controllers.md).

## What the boot publishes

Four services, published on **every** module injector under both a string token and the class:

| token | class | what it is |
|---|---|---|
| `AI_MODEL_REGISTRY` | `AiModelRegistry` | `languageModel(id)`, `embeddingModel(id)`, `has`, `list`, `providerNames`, `descriptorOf`, `capabilitiesOf` |
| `AI_ENGINE` | `AiEngine` | `stream(input)`, `generate(input)`, `toolSet(scope, only?)` |
| `AI_USAGE` | `AiUsageTracker` | `record`, `snapshot`, `where`, `totals`, `reset` |
| `AI_TOOLS` | — | the scanned tool definitions, as a value |

Every module injector is published to because the module injectors are **siblings**: `ModuleInjector`
parents each of them to the shared injector, so a controller declared in a feature module cannot see
a value published on the root alone.

Three more keys are per request, set by the wrapper before the interceptors run:

| key | what it holds |
|---|---|
| `AI_CONTEXT` | the `AiRequestContext` — request, response, injector, route, `abortSignal`, `identity()` |
| `AI_SCOPE` | the `AiToolScope` of this request |
| `AI_OPTIONS` | the merged `@Chat` / `@Complete` options of the route |

An interceptor can therefore read them without a controller in sight:

```ts
import {AI_CONTEXT, AiRequestContext} from "@typeix/resty-ai";

class TokenMeter {
  async invoke(method: any): Promise<any> {
    const context: AiRequestContext = method.injector.get(AI_CONTEXT);
    context.response.setHeader("x-request-id", context.request.headers["x-request-id"] ?? "");
    return undefined;
  }
}
```

Returning `undefined` continues the chain; returning a value ends it. That is resty's rule and it
applies here unchanged.

```bash
curl -i -N -H 'x-request-id: trace-1' http://localhost:8080/agent/support \
  -H 'content-type: application/json' \
  -d '{"messages":[{"role":"user","content":"hi"}]}'
# < x-request-id: trace-1
```

The interceptor copied the header it was handed onto the response, which is how a caller can see that
it ran at all.

## Calling a model outside a route

The engine holds no request state — everything per call arrives in its input — so one instance serves
every concurrent caller. It is the entry point for a scheduled job, a service that classifies a row,
or a controller that picks the model at runtime:

```ts
import {Injectable} from "@typeix/resty";
import {AiEngine} from "@typeix/resty-ai";

@Injectable()
export class Summarizer {
  constructor(private readonly ai: AiEngine) {}

  async summarize(transcript: string): Promise<string> {
    const {text} = await this.ai.generate({
      model: "fast",
      prompt: transcript,
      system: "Summarise in one sentence."
    });
    return text;
  }
}
```

`model` is a model id, an alias, or a `LanguageModel` instance you resolved yourself. Everything the
SDK accepts is passed through — the input type has an index signature on purpose, because a wrapper
that has to be updated every time the SDK adds a setting is a wrapper that gets left behind. The keys
the package fills in itself are `model`, `messages`, `prompt`, `system` (mapped onto the SDK's
`instructions`), `scope`, `only` and `route`.

A call the engine builds is recorded in the usage tracker. A call you build and pipe yourself is
recorded when you pass the engine's `onEnd` through — the engine chains its own reporter behind yours.

## What every call cost

`AiUsageTracker` is a bounded ring of the last 1000 calls: an observability aid, not a billing
ledger.

```ts
const totals = usage.totals();
// {calls: 42, inputTokens: 1830, outputTokens: 640, totalTokens: 2470}

const slow = usage.where(record => (record.durationMs ?? 0) > 5_000);
const byRoute = usage.snapshot().filter(record => record.route === "POST /agent/support");
```

| member | returns |
|---|---|
| `record(record)` | one finished call; the buffer drops the oldest past 1000 |
| `snapshot()` | every record, oldest first, as a copy |
| `where(filter)` | the records a predicate picks |
| `totals()` | `{calls, inputTokens, outputTokens, totalTokens}` |
| `reset()` | forget everything |

A record carries the model, the route it came from, the three token counts, the duration in ms and
the timestamp. It is what a budget guard, a dashboard or a log shipper reads.

## Configuration

`@AIConfiguration` declares the application's settings on the root module; `pipeAI(server, Class,
config)` merges an explicit object over it, per key. The full reference, including the merge rules
that make `limits` per key and `middleware` an order, is in [Configuration](configuration.md).

| option | default | meaning |
|---|---|---|
| `providers` | — | the provider descriptors, **required** |
| `separator` | `":"` | between the namespace and the model id |
| `default` | — | model used when a route names none |
| `aliases` | — | alias to model id, expanded before resolution |
| `middleware` | — | SDK middlewares wrapped around every model |
| `limits` | — | `maxSteps`, `maxOutputTokens`, `timeoutMs`, `maxBodyBytes` |
| `tools` | — | raw SDK tool objects, next to the discovered ones |
| `stream` | `"ui"` | wire format of a streamed response |
| `errorMasking` | `false` | replace a provider message once the stream started |
| `strict` | `false` | turn boot diagnostics into a failure |

## Next

- [Quick start](quick-start.md) — the first endpoint, end to end
- [Providers](providers.md) — the six families, presets, aliases, capabilities
- [Controllers and routes](controllers.md) — `@AIController`, `@Chat`, `@Complete`, every option
- [Parameters](parameters.md) — `@Messages`, `@Prompt`, `@AIModel`, `@AiContext`
- [Tools](tools.md) — toolsets, dependency injection, approval, allowlists
- [Streaming](streaming.md) — the two wire formats, clients, disconnects
- [Middleware](middleware.md) — wrapping every model of every provider
- [Errors](errors.md) — framing, masking, correlation ids, 413
- [Security](security.md) — identity, guards and tool approval on an AI route
- [Testing](testing.md) — a provider double, integration and unit
- [Configuration](configuration.md) — every option and the merge rules
- [Package reference](../../packages/resty-ai.md) — every export