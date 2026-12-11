---
template: main.html
title: AI parameters
description: >-
  @Messages, @Prompt, @AIModel and @AiContext in @typeix/resty-ai: the accepted payload envelopes,
  the options each takes, and why the payload is read after every interceptor.
---
# AI parameters

| decorator | delivers |
|---|---|
| `@Messages(options?)` | the conversation, as UI or model messages |
| `@Prompt(options?)` | one prompt string |
| `@AIModel(id?)` | a `LanguageModel` instance from the registry |
| `@AiContext()` | the request context — abort signal, injector, route, identity |

```ts
@AIController({path: "/agent"})
export class AgentController {
  @Chat({model: "smart"})
  async support(
    @Messages() messages: Array<any>,
    @AiContext() ctx: AiRequestContext
  ): Promise<void> {
  }

  @Complete({model: "fast"})
  async classify(@Prompt() prompt: string): Promise<object> {
    return {length: prompt.length};
  }

  @Chat({path: "/any"})
  async withModel(@AIModel("fast") model: any, @Messages() messages: Array<any>): Promise<any> {
    return this.ai.stream({model, messages});
  }
}
```

Each route is a `POST`, and the payload is the only thing a caller has to get right:

```bash
curl -N http://localhost:8080/agent/support \
  -H 'content-type: application/json' \
  -d '{"messages":[{"role":"user","content":"hi"}]}'

curl http://localhost:8080/agent/classify \
  -H 'content-type: application/json' \
  -d '{"prompt":"hello"}'

curl -N http://localhost:8080/agent/any \
  -H 'content-type: application/json' \
  -d '[{"role":"user","content":"hi"}]'
```

The last one sends the list itself rather than an object carrying it — both envelopes reach
`@Messages()`, as below.

## Why they are built on `@Body()`

`@Messages()` and `@Prompt()` are resty's `@Body()` with a `transform`. That is not an implementation
detail — it is what makes the ordering right:

- the payload is read **after** every global, controller and method interceptor has run, so a request
  an authenticator refuses is never buffered;
- a malformed payload comes back as a **400 from the framework**, not as an exception inside the
  handler, so `@OnError()` and the error route keep working;
- a declared `type` on the parameter would be reflected and validated by resty, which is why the
  package does not invent its own body reader.

The refusal is written as `{message, statusCode}` and the response status is set — no correlation id,
because nothing failed inside the AI wrapper.

## `@Messages()`

The accepted envelopes, in the order they are tried:

```jsonc
{"messages": [{"role": "user", "content": "hi"}]}   // an object carrying a list
[{"role": "user", "content": "hi"}]                 // the list itself
```

Every element must be an object carrying a `role`. UI messages — the `useChat` shape, with `parts`
instead of `content` — are accepted as they are and converted to model messages when the call is
built, so a client does not have to know which format the SDK wants on the wire.

| option | default | meaning |
|---|---|---|
| `required` | `true` | refuse an empty body with 400 |
| `limit` | — | refuse a payload larger than this many bytes with 400 |
| `contentType` | — | accepted content types; anything else is a **415** |

```ts
@Messages({required: true, limit: 32 * 1024, contentType: ["application/json"]})
```

`required` defaults to **on**, which is the one default worth knowing about: a chat endpoint with no
payload has nothing to answer, and saying so as a 400 beats sending an empty prompt to the model and
paying for it.

The refusals, all of them 400 unless stated:

| payload | message |
|---|---|
| nothing sent | `@Body: a body is required and none was sent` |
| wrong content type | `@Body: unsupported content type "text/plain"` — **415** |
| over `limit` | `@Body: payload of 40000 bytes exceeds the limit of 32768` |
| not JSON | `@Body: transform failed: payload is not valid JSON: …` |
| no list | `@Body: transform failed: the payload must be an array of messages or an object with a "messages" array` |
| a member without a role | `@Body: transform failed: every message must be an object carrying a role` |

```bash
# nothing sent
curl -i -X POST http://localhost:8080/agent/support -H 'content-type: application/json'

# a content type the parameter does not accept
curl -i -X POST http://localhost:8080/agent/support -H 'content-type: text/plain' -d 'hi'

# a payload over the 32 KiB limit — written once, and reused for the 413 below
python3 -c 'import json; print(json.dumps({"messages": [{"role": "user", "content": "a" * 40000}]}))' > big.json
curl -i -H 'content-type: application/json' --data-binary @big.json http://localhost:8080/agent/support
```

When the application also declares `limits.maxBodyBytes`, that last payload is refused earlier still —
with **413**, read off the content length before anything is buffered. See [Errors](errors.md).

## `@Prompt()`

One string, resolved in this order:

1. `payload.prompt` when it is a string
2. the payload itself, when the body is a bare JSON string
3. the text of the **last user message**, reading `content` or the `parts` of a UI message

```bash
curl -d '{"prompt":"hello"}'          # 1
curl -d '"hello"'                     # 2
curl -d '{"messages":[{"role":"user","content":"hello"}]}'   # 3
```

All three reach the model as `hello`. The third is what makes a `useChat` transcript work on a route
that only wants one prompt, and the `parts` fallback is what makes a UI message with several text
parts read as one string.

It takes the same three options as `@Messages()`, and refuses with
`the payload must carry a "prompt" string or a user message with text` when none of the three is
there.

## `@AIModel()`

A model instance, resolved from the registry at boot and published on the request injector under a
per parameter token — the mechanism `@PathParam()` and `@Body()` already rely on, so the model
arrives without the handler knowing anything about providers.

```ts
@Chat({path: "/premium"})
async premium(@AIModel("smart") model: any, @Messages() messages: Array<any>): Promise<any> {
  return this.ai.stream({model, messages});
}
```

The id is optional and falls back to the `@Chat` option. Because the instance is handed to the
engine, the middleware chain and the provider defaults still apply — it is the same object
`registry.languageModel(id)` returns.

## `@AiContext()`

```ts
interface AiRequestContext {
  request: any;              // the incoming request, http1 or http2
  response: any;             // the outgoing response
  injector: any;             // the injector of the request
  route: any;                // the resolved route
  abortSignal: AbortSignal;  // aborted when the client disconnects
  readonly method: string;   // "POST"
  readonly url: string;      // "/agent/support"
  identity(): any;           // what @typeix/resty-security resolved, lazily
}
```

The abort signal is the one that matters. It is wired into the model call, so a client that
disconnects stops the generation **and** the tool loop instead of leaving a provider connection
running to completion.

`identity()` is a function rather than a property on purpose: the guard chain of
`@typeix/resty-security` runs inside resty's interceptor chain, so the identity is not on the
injector yet when the wrapper builds this context. Reading it lazily is what makes
[Security](security.md) work; an application without the security package simply answers `undefined`.

```ts
@Chat({model: "fast"})
async support(@Messages() messages: Array<any>, @AiContext() ctx: AiRequestContext): Promise<any> {
  const user = ctx.identity();
  if (user === undefined) {
    ctx.response.statusCode = 401;
    return {message: "unauthenticated", statusCode: 401};
  }
  return this.ai.stream({messages, system: `Answer as a support agent for ${user.tenant}.`});
}
```

```bash
curl -i -X POST http://localhost:8080/agent/support \
  -H 'content-type: application/json' \
  -d '{"messages":[{"role":"user","content":"hi"}]}'
# {"message":"unauthenticated","statusCode":401}
```

That 401 is the handler's own, and it is a different incident from the guard chain's: the chain
refuses before the handler runs, this one decides inside it.

!!! warning "Returning nothing from a `@Chat` method is not a refusal"

    `undefined` is the signal that says *build the call for me*. A method that wants to stop has to
    return something — a status and a body, as above, which the router then serialises — or, better,
    let a gating interceptor refuse the request before the handler is reached. See
    [Security](security.md).

`ctx.abortSignal` only stops a generation when the signal reaches the call, so a handler that pipes a
stream it built itself should pass `abortSignal: ctx.abortSignal` through, as the example does.

## Next

- [Controllers and routes](controllers.md) — the options a route takes
- [Tools](tools.md) — what a tool receives as its arguments
- [Security](security.md) — the identity, and guarding a route
- [Streaming](streaming.md) — the abort signal on the wire