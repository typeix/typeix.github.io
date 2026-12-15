---
template: main.html
title: AI quick start
description: >-
  A streaming AI endpoint with @typeix/resty-ai, step by step: install, a controller, the root
  module, the call, and a client that reads the stream.
---
# AI quick start

Seven steps from an empty project to a streamed endpoint that a `useChat` client can read. Every
snippet below is the shape the package's own end to end spec boots.

## Requirements

- Node.js `^26.0.0`
- `@typeix/resty` `^10.0.0`
- an API key, or a local server to talk to

## 1. Install

```bash
npm i @typeix/resty-ai ai @ai-sdk/openai
```

`ai` is a required peer. Every provider package is **optional** and loaded only when a descriptor
asks for it, so an application that talks to Ollama never installs `@ai-sdk/anthropic`:

```bash
npm i @ai-sdk/openai            # type: "openai"
npm i @ai-sdk/anthropic         # type: "anthropic"
npm i @ai-sdk/google            # type: "google"
npm i @ai-sdk/openai-compatible # type: "openai-compatible", "ollama", "vllm"
```

## 2. A tool, if the model should do something

A tool is a method of a provider. It is discovered from the module metadata, and one instance is
built **per request** from a child injector — exactly like a request scoped GraphQL resolver — so
`@Inject()` dependencies work inside it.

```ts
import {Inject, Injectable} from "@typeix/resty";
import {z} from "zod";
import {AiTool, AiToolset} from "@typeix/resty-ai";

@Injectable()
export class Orders {
  async find(id: string): Promise<object> {
    return {id, total: 42, state: "shipped"};
  }
}

@AiToolset({prefix: "order."})
export class OrderTools {
  @Inject() private readonly orders: Orders;

  @AiTool({
    description: "Look up an order by its id",
    inputSchema: z.object({id: z.string().describe("the order id, e.g. ORD-42")})
  })
  async find(input: {id: string}): Promise<object> {
    return this.orders.find(input.id);
  }
}
```

The method receives the **validated input object** as its single argument and whatever it returns
becomes the tool result. `zod` is optional — a JSON schema works the same way.

## 3. The controller

```ts
import {Inject} from "@typeix/resty";
import {AIController, AiEngine, Chat, Complete, Messages, Prompt} from "@typeix/resty-ai";

@AIController({path: "/agent", providers: [OrderTools]})
export class AgentController {
  @Inject() private readonly ai: AiEngine;

  /** streams: the wrapper builds the call and writes the response */
  @Chat({model: "cloud>gpt-5", tools: ["order.find"]})
  async support(@Messages() messages: Array<any>): Promise<void> {
  }

  /** buffered: the return value travels back through the router */
  @Complete({model: "cloud>gpt-5-mini"})
  async classify(@Prompt() prompt: string): Promise<object> {
    const {text} = await this.ai.generate({model: "cloud>gpt-5-mini", prompt});
    return {text};
  }
}
```

`@Chat` streams and `@Complete` buffers. Both take the same options and every one of them is
optional — a route only declares what it changes.

A `@Chat` method that returns nothing gets its call built from the decorator and the parameters. One
that returns a call you built yourself hands the wrapper something to pipe instead, which is the way
out for a model chosen at runtime:

```ts
@Chat({model: "fast"})
async support(@Messages() messages: Array<any>, @AiContext() ctx: AiRequestContext) {
  return this.ai.stream({
    model: ctx.identity()?.grants.includes("ROLE_PREMIUM") ? "smart" : "fast",
    messages,
    abortSignal: ctx.abortSignal
  });
}
```

## 4. The module

```ts
import {Module} from "@typeix/resty";

@Module({providers: [Orders, OrderTools], controllers: [AgentController]})
export class AgentModule {}
```

The controller still has to be listed somewhere: a feature module's `controllers`, or the root
module's. `pipeAI` walks the live module graph, so either works — and the route hangs off the
injector of the module that declares it, which is what lets the controller inject that module's
providers.

## 5. The root module

```ts
import {RootModule} from "@typeix/resty";
import {AIConfiguration} from "@typeix/resty-ai";

@AIConfiguration({
  separator: ">",
  providers: [
    {name: "cloud", type: "openai", apiKey: process.env.OPENAI_API_KEY},
    {name: "ollama", type: "ollama"}
  ],
  aliases: {
    fast: "ollama>llama3.2:3b",
    smart: "cloud>gpt-5"
  },
  default: "cloud>gpt-5-mini",
  limits: {maxSteps: 6, maxOutputTokens: 2048}
})
@RootModule({shared_providers: [], controllers: [], imports: [AgentModule]})
export class Application {}
```

`@AIConfiguration` belongs on the class passed to **both** `pipeServer` and `pipeAI`. A provider
namespace and the separator together form the model id: `"cloud>gpt-5"` is the `cloud` descriptor
asking for `gpt-5`.

## 6. Boot it

```ts
import {createServer} from "http";
import {pipeServer} from "@typeix/resty";
import {pipeAI} from "@typeix/resty-ai";
import {Application} from "./application";

async function bootstrap() {
  const server = createServer();
  await pipeServer(server, Application);
  await pipeAI(server, Application);
  server.listen(8080);
}

bootstrap();
```

`pipeAI` must run **after** `pipeServer`: it reads the module injector `pipeServer` left on the root
module class, and throws a clear error when it is not there yet.

At boot it logs what it found, and complains about what will not work:

```text
[resty-ai] 2 route(s), 1 tool(s), 2 provider(s)
[resty-ai] POST /agent/support targets "gpu>Qwen3-32B" which declares no tool support, …
```

## 7. Call it

```bash
curl -N http://localhost:8080/agent/support \
  -H 'content-type: application/json' \
  -d '{"messages":[{"role":"user","content":"where is ORD-42"}]}'
```

`-N` keeps curl from buffering, which is the whole point of the endpoint. Every line is one chunk of
the UI message stream:

```text
data: {"type":"start"}
data: {"type":"start-step"}
data: {"type":"text-start","id":"0"}
data: {"type":"tool-input-available","toolCallId":"call_1","toolName":"order.find","input":{"id":"ORD-42"}}
data: {"type":"text-delta","id":"0","delta":"Order ORD-42 has "}
data: {"type":"text-delta","id":"0","delta":"shipped."}
data: {"type":"text-end","id":"0"}
data: {"type":"finish-step"}
data: {"type":"finish"}
data: [DONE]
```

The `tool-input-available` line is what a tool call looks like on the wire;
[Streaming](streaming.md) lists the chunk types and what a tool round trip adds.

The buffered route answers like any other endpoint:

```bash
curl http://localhost:8080/agent/classify \
  -H 'content-type: application/json' \
  -d '{"prompt":"hello"}'
```

## A client

`stream: "ui"` is the default and sends the SDK UI message stream, which is the format the SDK's own
client helpers read — point `useChat` from `@ai-sdk/react` at `/agent/support` and the transcript,
the tool calls and the finish reason arrive as they are generated.

Reading the stream yourself needs nothing but `fetch`, since every line is one chunk:

```ts
const response = await fetch("/agent/support", {
  method: "POST",
  headers: {"content-type": "application/json"},
  body: JSON.stringify({messages: [{role: "user", content: "where is ORD-42"}]})
});

const reader = response.body.getReader();
const decoder = new TextDecoder();
let buffer = "";

for (;;) {
  const {value, done} = await reader.read();
  if (done) {
    break;
  }
  /** a chunk boundary does not have to fall on a line boundary */
  const lines = (buffer + decoder.decode(value, {stream: true})).split("\n");
  buffer = lines.pop() ?? "";
  for (const line of lines) {
    if (line.startsWith("data: ") && line !== "data: [DONE]") {
      const chunk = JSON.parse(line.slice(6));
      if (chunk.type === "text-delta") {
        process.stdout.write(chunk.delta);
      }
    }
  }
}
```

[Streaming](streaming.md) covers the chunk types and what a disconnect does.

For a client that does not speak the UI protocol at all, `@Chat({stream: "text"})` sends the raw
deltas as `text/plain`.

## A note on cost

Every call the package builds is recorded — model, route, tokens, duration. `AiUsageTracker` keeps
the last 1000 and `limits.maxOutputTokens` caps a step, but neither is a budget: a per user quota or
a hard spend limit is a middleware, and [Middleware](middleware.md) shows the shape.

## Next

- [Usage](usage.md) — the lifecycle, the published services, the engine
- [Providers](providers.md) — the families, presets, aliases and capabilities
- [Tools](tools.md) — dependency injection, approval, allowlists
- [Testing](testing.md) — a provider double, so no spec touches a network