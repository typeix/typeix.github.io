---
template: main.html
title: AI testing
description: >-
  Testing an AI endpoint: a provider double so no spec touches a network, an end to end request
  through pipeAI, a tool called without a model, and the one thing a mock model cannot prove.
---
# AI testing

Three levels, and the rule that ties them together: **no spec touches a network.** Every provider is
a `factory`, so a test declares a double and the application under test does not know the difference.

## A provider double

The SDK ships test doubles behind the `ai/test` subpath — `MockLanguageModelV4` and
`MockProviderV4` — and they are enough to drive a whole endpoint.

```ts
import {MockLanguageModelV4, MockProviderV4} from "ai/test";

const USAGE = {
  inputTokens: {total: 11, noCache: 11, cacheRead: 0, cacheWrite: 0},
  outputTokens: {total: 7, text: 7, reasoning: 0}
};

/** a stream of v4 parts carrying `text` in `chunks` deltas */
function textStream(text: string, chunks: number): ReadableStream {
  const parts: Array<any> = [{type: "stream-start", warnings: []}, {type: "text-start", id: "0"}];
  const size = Math.max(1, Math.ceil(text.length / chunks));
  for (let index = 0; index < text.length; index += size) {
    parts.push({type: "text-delta", id: "0", delta: text.slice(index, index + size)});
  }
  parts.push({type: "text-end", id: "0"}, {type: "finish", finishReason: "stop", usage: USAGE});
  return new ReadableStream({
    start(controller): void {
      for (const part of parts) {
        controller.enqueue(part);
      }
      controller.close();
    }
  });
}

function fakeProvider(text = "Hello from the test"): any {
  const model = new MockLanguageModelV4({
    provider: "fake",
    modelId: "m1",
    doStream: async (): Promise<any> => ({stream: textStream(text, 3)}),
    doGenerate: async (): Promise<any> => ({
      content: [{type: "text", text}], finishReason: "stop", usage: USAGE
    })
  });
  return new MockProviderV4({languageModels: {m1: model, mini: model}});
}
```

Two details that cost time the first time:

- **A fresh stream per call.** A `ReadableStream` has a single consumer, so a double that returns the
  same one works for the first request and hangs the second.
- **The usage shape is nested.** `{inputTokens: {total, noCache, cacheRead, cacheWrite}, outputTokens:
  {total, text, reasoning}}` on the provider side, flat on the SDK result.

A descriptor pointing at the double is an ordinary descriptor:

```ts
@AIConfiguration({
  providers: [{name: "fake", type: "factory", factory: () => fakeProvider()}],
  separator: ">",
  default: "fake>m1"
})
```

For a failure path, make the double throw:

```ts
doStream: async (): Promise<any> => {
  throw new Error("provider is down");
}
```

## An end to end request

Boot the application the way production does, on an ephemeral port, and post to it:

```ts
import {createServer, request as httpRequest} from "http";
import {pipeServer} from "@typeix/resty";
import {pipeAI} from "@typeix/resty-ai";

let server: any;
let port: number;

beforeAll(async () => {
  server = createServer();
  await pipeServer(server, TestApp);
  await pipeAI(server, TestApp);
  port = await new Promise(resolve => server.listen(0, () => resolve(server.address().port)));
});

afterAll(() => new Promise(resolve => server.close(() => resolve())));

it("should stream a chat completion", async () => {
  const result = await post(port, "/ai/chat", {messages: [{role: "user", content: "hi"}]});
  expect(result.status).toBe(200);
  expect(result.headers["content-type"]).toContain("text/event-stream");
  expect(deltasOf(result.body)).toBe("Hello from the test");
});
```

`deltasOf` is the small helper that makes a stream assertion readable — reassemble the text from the
UI message stream instead of matching the raw body:

```ts
function deltasOf(body: string): string {
  return body
    .split("\n")
    .filter(line => line.startsWith("data: {"))
    .map(line => JSON.parse(line.slice("data: ".length)))
    .filter(part => part.type === "text-delta")
    .map(part => part.delta)
    .join("");
}
```

Asserting on the reassembled text survives a change in how many deltas the double emits; asserting on
the raw body does not.

!!! warning "A stream spec must end its response"

    A response left open hangs the test runner instead of failing it. Always read the body to the end
    — `collect()` on the response, as above — even when the assertion is only about the status.

## What the boot publishes

`pipeAI` returns the module injector, which is how a spec reaches the services without a request:

```ts
const injector = (await pipeAI(server, TestApp)).getInjector(TestApp);
const usage: AiUsageTracker = injector.get(AiUsageTracker);

expect(usage.snapshot()[0].model).toBe("fake>m1");
expect(usage.snapshot()[0].route).toContain("/ai/chat");
```

The same injector answers `AiModelRegistry` and `AiEngine`, so a spec can assert what a controller
would inject.

## A tool, without a model

A tool is a method of a provider, so it can be called directly — build the tool set from a scope and
execute it:

```ts
import {AiToolScope} from "@typeix/resty-ai";
import {aiSdk} from "@typeix/resty-ai";

const scope = new AiToolScope(moduleInjector, new FakeRequest(), new FakeResponse());
const tools = buildToolSet(aiSdk(), {definitions: scanTools(moduleInjector), scope});

expect(await tools["order.find"].execute({id: "ORD-42"}, {toolCallId: "call-1"}))
  .toEqual({id: "ORD-42", total: 42});

scope.destroy();
```

That covers the chain a mock model cannot: the scanned definition, the schema the SDK accepts, the
child injector, and the injected instance behind it.

## The one thing a mock model cannot prove

**`MockLanguageModelV4` does not execute tools.** A model that emits a `tool-call` part produces no
`tool-result` part and never calls the tool's `execute`, however the tool is registered. Eight probe
variations — text versus a full stream, an announced versus a bare tool call, one step versus three,
a stream closed immediately versus held open between parts — all behave the same way.

So "the tool ran" is **not** provable through a mock model, and a spec that asserts it is asserting
something false. What is provable, and what the package's own end to end spec asserts, is the
discriminator on the other side:

| the model calls | the stream carries |
|---|---|
| a tool the route **did** allow | nothing — no error part |
| a tool the route did **not** allow | `tool-input-error`, whose `errorText` names what *was* available |

```ts
/** the tool set this route built reached streamText: scanning, building and the allowlist in one assertion */
expect(result.body).not.toMatch(/tool-(input|output)-error/);

/** and the negative case names the tools that were actually sent */
expect(result.body).toContain("Available tools: boom");
```

Prove the execution itself against the real `tool()` in a unit test, where the only unknown is your
own code.

## Testing middleware

A middleware is an object, so a spec can record what it saw:

```ts
const seen: Array<any> = [];
const recorder = {
  specificationVersion: "v4",
  transformParams: async ({type, params}: any): Promise<any> => {
    seen.push({type, temperature: params.temperature});
    return {...params, temperature: 0.5};
  }
};

@AIConfiguration({providers: [...], middleware: [recorder]})
```

Then assert both ends: that the hook fired with the `type` you expected, and that the value it
rewrote is what the provider was finally called with. The second half is the one that matters — a
middleware that runs but whose return value is dropped is a middleware that does nothing.

## Under jest

`ai` is ESM only, and jest cannot `require` an ES module on this Node without
`--experimental-vm-modules`. A package that loads the SDK under jest has to transform it:

```json
"transform": {
  "^(.+)\\.tsx?$": "ts-jest",
  "^.+\\.[cm]?js$": ["babel-jest", {"configFile": false, "babelrc": false,
    "presets": [["@babel/preset-env", {"targets": {"node": "current"}}]]}]
},
"transformIgnorePatterns": ["/node_modules/(?!(ai|@ai-sdk|@workflow|zod)/)"]
```

The four names are the whole ESM closure of `ai` — `@workflow/serde` is the easy one to miss, because
it only surfaces after the first two are fixed, and `zod` needs it too. Node itself needs none of
this: it loads the ESM package through `require` natively, which is what lets a CommonJS application
use the SDK at all.

## Next

- [Usage](usage.md) — the lifecycle a spec is driving
- [Tools](tools.md) — the tool set and the scope
- [Middleware](middleware.md) — what a recording middleware proves
- [Errors](errors.md) — the failure paths a double can produce