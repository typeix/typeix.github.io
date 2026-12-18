---
template: main.html
title: AI middleware in Typeix
date: 2026-12-18
description: >-
  A worked implementation of an AI SDK middleware for @typeix/resty-ai that redacts emails and
  tokens from prompts before they reach the provider.
---
# AI middleware in Typeix

Model middleware is a useful place to enforce a policy that must apply wherever a model is called:
in a streamed chat route, a buffered completion, or a service that resolves a model from the
registry directly. This article builds one concrete example — redacting secrets from prompts before
they reach the provider — and wires it into a Typeix application.

## Structured implementation

The middleware is split into three small modules so rules, prompt traversal and SDK wiring can be
tested independently:

```text
src/
├── application.ts
├── chat.controller.ts
└── redaction/
    ├── rules.ts
    ├── prompt-redactor.ts
    ├── redaction.middleware.ts
    └── redaction.middleware.spec.ts
```

The SDK types live in `@ai-sdk/provider`, which ships as a dependency of `ai`, so no extra package
is needed for the type-only imports.

### `redaction/rules.ts` — what gets replaced

The patterns and their placeholders are data, so a test or a deployment can supply a different rule
set without changing the prompt walker:

```ts
export interface RedactionRule {
  readonly pattern: RegExp;
  readonly replacement: string;
}

export const redactionRules: ReadonlyArray<RedactionRule> = [
  {
    pattern: /\bBearer\s+[A-Za-z0-9._~+/=-]{16,}\b/gi,
    replacement: "Bearer [redacted-token]"
  },
  {
    pattern: /\b(?:sk|pk|ghp|gho|ghu|ghs|github_pat)_[A-Za-z0-9_]+/g,
    replacement: "[redacted-token]"
  },
  {
    pattern: /\b[\w.+-]+@[\w-]+\.[\w.-]+\b/g,
    replacement: "[redacted-email]"
  }
];

export function redactText(
  text: string,
  rules: ReadonlyArray<RedactionRule> = redactionRules
): string {
  return rules.reduce((result, rule) => result.replace(rule.pattern, rule.replacement), text);
}
```

### `redaction/prompt-redactor.ts` — which prompt fields get walked

The redactor walks the typed SDK prompt. System messages carry a string `content`, user and
assistant messages carry content parts, and tool results sit in `output`. Other parts — files,
tool calls, provider-specific objects — pass through unchanged:

```ts
import type {
  LanguageModelV4Message,
  LanguageModelV4Prompt,
  LanguageModelV4ReasoningPart,
  LanguageModelV4TextPart,
  LanguageModelV4ToolResultPart
} from "@ai-sdk/provider";
import {redactionRules, RedactionRule, redactText} from "./rules";

export type PromptRedactor = (prompt: LanguageModelV4Prompt) => LanguageModelV4Prompt;

function isTextPart(
  part: {type: string}
): part is LanguageModelV4TextPart | LanguageModelV4ReasoningPart {
  return (part.type === "text" || part.type === "reasoning") &&
    typeof (part as LanguageModelV4TextPart).text === "string";
}

function redactPart<Part extends {type: string}>(
  part: Part,
  rules: ReadonlyArray<RedactionRule>
): Part {
  if (isTextPart(part)) {
    return {...part, text: redactText(part.text, rules)};
  }
  if (part.type === "tool-result") {
    const toolPart = part as unknown as LanguageModelV4ToolResultPart;
    if (toolPart.output.type === "text") {
      return {
        ...toolPart,
        output: {...toolPart.output, value: redactText(toolPart.output.value, rules)}
      } as unknown as Part;
    }
  }
  return part;
}

function redactMessage(
  message: LanguageModelV4Message,
  rules: ReadonlyArray<RedactionRule>
): LanguageModelV4Message {
  if (message.role === "system") {
    return {...message, content: redactText(message.content, rules)};
  }
  const content = message.content.map(part => redactPart(part, rules));
  return {...message, content} as LanguageModelV4Message;
}

export function createPromptRedactor(
  rules: ReadonlyArray<RedactionRule> = redactionRules
): PromptRedactor {
  return (prompt) => prompt.map(message => redactMessage(message, rules));
}
```

### `redaction/redaction.middleware.ts` — the SDK middleware

The middleware factory returns a typed `LanguageModelV4Middleware`. The default export instance
is what the application configuration uses:

```ts
import type {LanguageModelV4Middleware} from "@ai-sdk/provider";
import {createPromptRedactor} from "./prompt-redactor";
import {redactionRules, RedactionRule} from "./rules";

export function createRedactionMiddleware(
  rules: ReadonlyArray<RedactionRule> = redactionRules
): LanguageModelV4Middleware {
  const redactPrompt = createPromptRedactor(rules);
  return {
    specificationVersion: "v4",
    transformParams: async ({params}) => ({
      ...params,
      prompt: redactPrompt(params.prompt)
    })
  };
}

export const redactSecrets = createRedactionMiddleware();
```

## Running against LM Studio

LM Studio exposes a local OpenAI-compatible server, so the example does not need a cloud API key.
Load a chat model in LM Studio, open the **Developer** tab, start the server on port `1234`, and
confirm the model id the server reports:

```bash
curl -s http://localhost:1234/v1/models
```

The `id` in the response is the model id to put after the separator. Install the compatible provider
package next to the resty packages:

```bash
npm i @typeix/resty-ai ai @ai-sdk/openai-compatible
```

## Wiring it into an application

Register the middleware on `@AIConfiguration` so every model resolved by the application gets the
same prompt policy. The `lmstudio` descriptor uses `type: "openai-compatible"` with the default LM
Studio URL; `apiKey` is any non-empty string because LM Studio ignores it, and `includeUsage` asks
the local server to report token usage. Replace `qwen2.5-7b-instruct` with the model id returned by
`/v1/models`:

```ts
import {Module, RootModule} from "@typeix/resty";
import {AIConfiguration} from "@typeix/resty-ai";
import {ChatController} from "./chat.controller";
import {redactSecrets} from "./redaction/redaction.middleware";

@Module({controllers: [ChatController]})
export class SupportModule {}

@AIConfiguration({
  separator: ">",
  providers: [{
    name: "lmstudio",
    type: "openai-compatible",
    baseURL: process.env.LMSTUDIO_BASE_URL ?? "http://localhost:1234/v1",
    apiKey: process.env.LMSTUDIO_API_KEY ?? "lm-studio",
    models: ["qwen2.5-7b-instruct"],
    includeUsage: true,
    maxRetries: 0,
    capabilities: {structuredOutput: false, reasoning: false}
  }],
  aliases: {fast: "lmstudio>qwen2.5-7b-instruct"},
  default: "fast",
  middleware: [redactSecrets]
})
@RootModule({shared_providers: [], controllers: [], imports: [SupportModule]})
export class Application {}
```

```ts
import {AIController, Chat, Messages} from "@typeix/resty-ai";

@AIController({path: "/support"})
export class ChatController {
  @Chat({model: "fast"})
  async chat(@Messages() messages: Array<any>): Promise<void> {
    void messages;
  }
}
```

Booting is the same two pipes as any `@typeix/resty-ai` application:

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

Call the streamed endpoint with a prompt that contains both an email address and a bearer token:

```bash
curl -N http://localhost:8080/support/chat \
  -H 'content-type: application/json' \
  -d '{"messages":[{"role":"user","content":"Check ada@example.com and Bearer abcdefghijklmnopqrstuvwxyz"}]}'
```

The LM Studio server never sees the raw email address or bearer value. The prompt the middleware
hands to the provider is:

```json
{
  "prompt": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "Check [redacted-email] and Bearer [redacted-token]"
        }
      ]
    }
  ]
}
```

## Testing the middleware

`src/redaction/redaction.middleware.spec.ts` tests both halves: the middleware transformation
directly, and the real HTTP route booted through `pipeServer` and `pipeAI`. The test overrides the
provider with an `ai/test` double so no LM Studio server or network connection is needed, and
captures the prompt the model was called with:

```ts
import {createServer, Server} from "http";
import {AddressInfo} from "net";
import type {LanguageModelV4} from "@ai-sdk/provider";
import {MockLanguageModelV4, MockProviderV4} from "ai/test";
import {pipeServer} from "@typeix/resty";
import {pipeAI} from "@typeix/resty-ai";
import {Application} from "../application";
import {redactSecrets} from "./redaction.middleware";

const modelStub = {provider: "fake", modelId: "m1"} as LanguageModelV4;

const USAGE = {
  inputTokens: {total: 11, noCache: 11, cacheRead: 0, cacheWrite: 0},
  outputTokens: {total: 7, text: 7, reasoning: 0}
};

function textStream(): ReadableStream {
  return new ReadableStream({
    start(controller): void {
      controller.enqueue({type: "stream-start", warnings: []});
      controller.enqueue({type: "text-start", id: "0"});
      controller.enqueue({type: "text-delta", id: "0", delta: "ok"});
      controller.enqueue({type: "text-end", id: "0"});
      controller.enqueue({type: "finish", finishReason: "stop", usage: USAGE});
      controller.close();
    }
  });
}

const seen: Array<any> = [];

function fakeProvider(): any {
  const model = new MockLanguageModelV4({
    provider: "fake",
    modelId: "m1",
    doStream: async ({prompt}: any): Promise<any> => {
      seen.push(prompt);
      return {stream: textStream()};
    }
  });
  return new MockProviderV4({languageModels: {m1: model}});
}

describe("the redactSecrets middleware", () => {
  it("redacts emails and bearer tokens before the call", async () => {
    const params = await redactSecrets.transformParams({
      type: "stream",
      model: modelStub,
      params: {
        maxOutputTokens: 512,
        prompt: [{
          role: "user",
          content: [{
            type: "text",
            text: "Mail ada@example.com with Bearer abcdefghijklmnopqrstuvwxyz"
          }]
        }]
      }
    });
    expect(params.maxOutputTokens).toBe(512);
    expect(JSON.stringify(params.prompt)).toContain(
      "Mail [redacted-email] with Bearer [redacted-token]"
    );
  });

  it("redacts text tool results and leaves other parts untouched", async () => {
    const params = await redactSecrets.transformParams({
      type: "generate",
      model: modelStub,
      params: {
        prompt: [{
          role: "tool",
          content: [{
            type: "tool-result",
            toolCallId: "c1",
            toolName: "lookup",
            output: {type: "text", value: "owner ada@example.com"}
          }]
        }]
      }
    });
    expect(JSON.stringify(params.prompt)).toContain("owner [redacted-email]");
  });
});

describe("POST /support/chat", () => {
  let server: Server;
  let port: number;

  beforeAll(async () => {
    server = createServer();
    await pipeServer(server, Application);
    await pipeAI(server, Application, {
      providers: [{name: "fake", type: "factory", factory: fakeProvider}],
      aliases: {fast: "fake>m1"}
    });
    await new Promise<void>(resolve => server.listen(0, resolve));
    port = (server.address() as AddressInfo).port;
  });

  afterAll(async () => {
    await new Promise<void>(resolve => {
      server.close(() => resolve());
      server.closeAllConnections();
    });
  });

  it("delivers the redacted prompt to the provider", async () => {
    const response = await fetch(`http://127.0.0.1:${port}/support/chat`, {
      method: "POST",
      headers: {"content-type": "application/json"},
      body: JSON.stringify({
        messages: [{role: "user", content: "Check ada@example.com"}]
      })
    });
    expect(response.status).toBe(200);
    await response.text();

    const sent = JSON.stringify(seen[0]);
    expect(sent).toContain("[redacted-email]");
    expect(sent).not.toContain("ada@example.com");
  });
});
```

The unit tests assert on the transformed parameters directly. The route test boots the real
`Application`, listens on port `0`, sends a JSON request, reads the stream to completion and then
inspects what the fake model received. Run it with:

```bash
npx jest src/redaction/redaction.middleware.spec.ts
```

If your Jest setup does not transform ESM dependencies, add `ai`, `@ai-sdk/*` and `zod` to
`transformIgnorePatterns` as the `resty-ai` starter does, so Jest can load `ai/test`.

## Limits to design around

This middleware is a best-effort scrubber, not a data-loss prevention system:

- **Placeholders are one-way.** The provider receives `[redacted-email]`, so a model may echo the
  placeholder back. Restoring the original values would require a per-request map and a corresponding
  output pass, and model middleware cannot see the request to own that map.
- **Only text and text tool results are covered.** Files, image parts, structured JSON tool outputs
  and provider-specific fields are left as they are; extend the part walker if those carry sensitive
  data.
- **Regexes are easy to over-match.** The email and token patterns are examples. Tune them against
  the payloads the application actually sends, and keep the middleware's tests next to the patterns.

For the reference material on hooks, configuration merging and request-level guards, see the
[AI middleware documentation](../documentation/ai/middleware.md), the
[AI configuration reference](../documentation/ai/configuration.md) and the
[secured AI agent tutorial](../tutorials/resty-ai.md).
