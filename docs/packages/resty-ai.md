---
template: main.html
title: "@typeix/resty-ai"
description: >-
  The @typeix/resty-ai package: AI endpoints for resty on top of the Vercel AI SDK, with models as
  dependency injected providers, tools as request scoped services and streamed routes.
---
# @typeix/resty-ai

AI endpoints for the [resty](resty.md) framework, on top of the [Vercel AI SDK](https://ai-sdk.dev).

Models are dependency injected providers, tools are dependency injected services, and a route is a
controller method. The package adds nothing to the SDK's model of a generation — it wires the SDK into
the framework that is already there: decorators discovered from module metadata, one child injector
per request, and routes registered through resty's own pipeline so the security and logging
interceptors cover them like any other endpoint.

!!! info "Release"

    `@typeix/resty-ai` arrived in **Typeix 9.6.0** and is current at **10.0.0**. Since **9.6.1** it
    publishes its services on the shared injector during boot, so a controller in any module can inject
    them.

## Requirements

- Node.js `^26.0.0`
- `@typeix/resty` `^10.0.0`
- `ai` `^7.0.0`

## Install

```bash
npm i @typeix/resty-ai ai
```

Every provider package is optional and loaded only when a descriptor asks for it:

```bash
npm i @ai-sdk/openai            # type: "openai"
npm i @ai-sdk/anthropic         # type: "anthropic"
npm i @ai-sdk/google            # type: "google"
npm i @ai-sdk/openai-compatible # type: "openai-compatible", "ollama", "vllm"
npm i zod                       # tool input schemas
```

## Quick start

```ts
import {createServer} from "http";
import {Inject, Module, RootModule, pipeServer} from "@typeix/resty";
import {AIConfiguration, AIController, Chat, Messages, pipeAI} from "@typeix/resty-ai";

@AIController({path: "/agent"})
class AgentController {
  @Chat({model: "cloud>gpt-5", tools: ["order.find"]})
  async support(@Messages() messages: Array<any>): Promise<void> {
  }
}

@Module({providers: [OrderTools], controllers: [AgentController]})
class AgentModule {
}

@AIConfiguration({
  providers: [{name: "cloud", type: "openai", apiKey: process.env.OPENAI_API_KEY}],
  default: "cloud>gpt-5-mini"
})
@RootModule({shared_providers: [], controllers: [], imports: [AgentModule]})
class Application {
}

async function bootstrap() {
  const server = createServer();
  await pipeServer(server, Application);
  await pipeAI(server, Application);
  server.listen(8080);
}

bootstrap();
```

`POST /agent/support` with `{"messages": [{"role": "user", "content": "hi"}]}` streams a UI message
stream that `useChat` reads.

## How it works

```text
  POST /agent/support
          │
          ▼
    resty router ──▶ interceptors ──▶ @Body() prepare ──▶ controller
          │                                                   │
          │                                        @Chat returned nothing
          ▼                                                   ▼
    pipeStream("ui" | "text")  ◀──  AiEngine.stream()  ◀──  AiModelRegistry
                                                              │
                                              middleware chain ──▶ provider
```

Four properties follow from that shape:

- **The routes go through resty's pipeline.** Registered with `createRouteDefinition` and
  `createRouteHandler`, not with `router.post`, so the global interceptor chain and the security guard
  chain cover them.
- **The payload is read last.** `@Messages()` and `@Prompt()` are resty's `@Body()` with a transform,
  so a request an authenticator refuses is never buffered.
- **One abort signal per request,** wired to the response's `close`, so a disconnect stops the
  generation and the tool loop with it.
- **The response is written by the wrapper,** never by the router, because a stream is not a value.

## What it decides for you

| decision | default | change it with |
|---|---|---|
| wire format of a stream | `ui` | `stream: "text"`, per route or per application |
| model steps | the SDK's one | `limits.maxSteps` or `maxSteps` on a route |
| tools a route may call | every tool | `tools: [...]` on the route |
| tool instance lifetime | per request, per module | not configurable — it is a request scope |
| provider message reaching a client | as the SDK produced it | `errorMasking: true`, `maskedMessage` |
| boot diagnostics | warnings | `strict: true` |
| middleware | none | `middleware: [...]` |

## Guides

- [Usage](../documentation/ai/usage.md) — the lifecycle, the published services, the engine
- [Quick start](../documentation/ai/quick-start.md) — the first endpoint, step by step
- [Providers](../documentation/ai/providers.md) — the families, presets, aliases, capabilities
- [Controllers and routes](../documentation/ai/controllers.md) — `@AIController`, `@Chat`, `@Complete`
- [Parameters](../documentation/ai/parameters.md) — `@Messages`, `@Prompt`, `@AIModel`, `@AiContext`
- [Tools](../documentation/ai/tools.md) — toolsets, DI, approval, allowlists
- [Streaming](../documentation/ai/streaming.md) — the two wire formats, clients, disconnects
- [Middleware](../documentation/ai/middleware.md) — wrapping every model
- [Errors](../documentation/ai/errors.md) — framing, masking, correlation ids, 413
- [Security](../documentation/ai/security.md) — identity, guards, tool approval
- [Testing](../documentation/ai/testing.md) — a provider double, and what it cannot prove
- [Configuration](../documentation/ai/configuration.md) — every option and the merge rules

## API reference

### Entry points

| export | kind | purpose |
|---|---|---|
| `pipeAI(server, Class, config?)` | function | register the AI routes; returns the module injector |
| `buildModelRegistry(config)` | function | the `AiModelRegistry` of a configuration |
| `createAIRouteHandler(input, services)` | function | the handler of one route, for an extension |
| `AIRouteInput`, `AIRouteServices` | type | what that handler needs |

### Decorators

| export | kind | purpose |
|---|---|---|
| `@AIConfiguration(config)` | class | the provider and route configuration, on the root module |
| `@AIController(options?)` | class | a controller whose routes are AI endpoints |
| `@Chat(options?)` | method | a streamed endpoint |
| `@Complete(options?)` | method | a buffered endpoint |
| `@Messages(options?)` | parameter | the conversation |
| `@Prompt(options?)` | parameter | one prompt string |
| `@AIModel(id?)` | parameter | a `LanguageModel` from the registry |
| `@AiContext()` | parameter | the request context |
| `@AiToolset(options?)` | class | mark a provider as a source of tools |
| `@AiTool(options?)` | method | expose one method as a tool |

### Types

| export | purpose |
|---|---|
| `AIServerConfig` | what `@AIConfiguration` declares and `pipeAI` overrides |
| `AiProviderDescriptor`, `AiProviderType` | one provider family |
| `AiCapabilities` | what a family can do, checked at boot |
| `AiLimits` | `maxSteps`, `maxOutputTokens`, `timeoutMs`, `maxBodyBytes` |
| `AiChatOptions` | the `@Chat` / `@Complete` options |
| `AiParamOptions` | `required`, `limit`, `contentType` of a payload parameter |
| `AiToolOptions`, `AiToolsetOptions` | the tool decorators' options |
| `AIControllerOptions`, `AIModuleRecord` | the controller's options and the module record scanners read |
| `AiRequestContext` | request, response, injector, route, `abortSignal`, `identity()` |
| `AiToolDefinition`, `AiToolInstance`, `AiToolSetOptions` | a scanned tool and what building a set needs |
| `AiUsageRecord`, `AiDiagnostic`, `AiRouteCheck`, `AiErrorReport`, `AiPipeOptions`, `AiStreamInput` | usage, diagnostics, errors, streaming, engine input |

### Tokens

| export | what it is |
|---|---|
| `AI_CONFIGURATION` | the metadata key `@AIConfiguration` publishes |
| `AI_MODEL_REGISTRY`, `AI_ENGINE`, `AI_USAGE`, `AI_TOOLS` | the published services, as string tokens. Since **9.6.1** `@AIConfiguration` publishes them on the **shared** injector while the graph is built, so a controller in *any* module can inject them — not only the root one |
| `AI_CONTEXT`, `AI_SCOPE`, `AI_OPTIONS` | the per request keys the wrapper sets |
| `AI_CONTEXT_PARAM`, `AI_MODEL_PARAM`, `AI_MESSAGES_PARAM`, `AI_PROMPT_PARAM` | the parameter token prefixes |
| `SECURITY_IDENTITY` | the token resty-security publishes the identity under |
| `MASKED_MESSAGE` | the default masked message |
| `AI_METHOD_DECORATORS` | the method decorators `pipeAI` registers a route for |

### Classes

| export | purpose |
|---|---|
| `AiEngine` | `stream(input)`, `generate(input)`, `toolSet(scope, only?)` |
| `AiModelRegistry` | `languageModel(id?)`, `embeddingModel(id)`, `has`, `list`, `providerNames`, `descriptorOf`, `capabilitiesOf` |
| `AiToolScope` | one child injector per module per request; `instanceOf`, `has`, `destroy` |
| `AiUsageTracker` | `record`, `snapshot`, `where`, `totals`, `reset` |

### Helpers

| export | purpose |
|---|---|
| `aiConfigurationOf`, `mergeAIConfiguration` | read and merge the declared configuration |
| `scanAIControllers`, `scanToolsets`, `scanTools` | what discovery produces |
| `buildToolSet`, `filterTools`, `toolApprovalOf` | build the SDK tool set, narrow it, map approval |
| `withDefaults`, `buildProvider`, `PROVIDER_PACKAGES`, `PROVIDER_PRESETS` | the provider layer |
| `capabilitiesOf`, `DEFAULT_CAPABILITIES`, `verifyRouteCapabilities` | the capability check |
| `reportError`, `statusOf` | the error framing |
| `isStreamResult`, `pipeStream`, `chunkStream` | the streaming layer |
| `normalizePath`, `getAIRoutePath` | path composition |
| `loadPackage`, `aiSdk` | loading the SDK and an optional provider package |
| `findDecorator`, `getTargetMetadata` | metadata helpers |

## Relation to other packages

| package | relation |
|---|---|
| [`@typeix/resty`](resty.md) | `pipeAI` reuses the module injector `pipeServer` built, and registers routes through its pipeline |
| [`@typeix/resty-security`](resty-security.md) | the guard chain covers the AI routes; `AiRequestContext.identity()` reads what it resolved |
| [`@typeix/resty-swagger`](resty-swagger.md) | the AI routes share the application's router, but they are **not documented** — `pipeAI` registers a raw rule with no controller metadata, and the document is built from that metadata. Both `scanRoutes` and `getRouteDefinitions` miss them |
| [`@typeix/di`](di.md) | the request injector and the per request tool scope |
| [`ai`](https://ai-sdk.dev) | the SDK: `streamText`, `generateText`, `tool()`, the provider registry and the UI message stream |

## Not in this release

| not supported | why |
|---|---|
| a budget guard | the check belongs in a middleware; the counter is the application's |
| MCP servers and tools | a provider of tools, not a different mechanism |
| embeddings endpoints | `AiModelRegistry.embeddingModel` resolves one; no route shape is declared for it |
| a GET on an AI route | a generation is a side effecting call with a body |