---
template: main.html
title: AI streaming
description: >-
  How @typeix/resty-ai writes a model call to the response: the ui and text wire formats, the chunk
  types, a client that reads the stream, and what a disconnect does.
---
# AI streaming

The response is written by the package, **never by the router**: resty serialises a returned value,
and a stream is not a value. Once `pipeStream` has run the response is ended, and every branch of the
router's write is guarded by `!response.writableEnded`, so nothing is written twice.

That is also why an error that arrives mid stream cannot become a status code any more — the headers
are gone — and is reported in band instead. [Errors](errors.md) covers the other half.

## The two wire formats

| `stream` | content type | body |
|---|---|---|
| `"ui"` *(default)* | `text/event-stream` | server sent events, one `UIMessageChunk` per `data:` line |
| `"text"` | `text/plain` | the raw deltas, nothing else |

```ts
@Chat({model: "smart", stream: "text"})
async support(@Messages() messages: Array<any>): Promise<void> {
}
```

```bash
curl -N http://localhost:8080/agent/support \
  -H 'content-type: application/json' \
  -d '{"messages":[{"role":"user","content":"where is ORD-42"}]}'
```

```text
Order ORD-42 has shipped.
```

No `data:` prefix and no chunk types — `text/plain`, so a pipe, a proxy that only forwards bytes or a
server rendered page sees the answer as it is generated.

Set it per route, or application wide with `@AIConfiguration({stream: "text"})`. A route wins.

`"ui"` is what the SDK's client helpers read. `"text"` is for a client that does not speak the UI
protocol — a server rendered page, a script, a proxy that only forwards bytes.

## What the UI stream carries

Every line is one chunk. The types the SDK defines:

| group | chunks |
|---|---|
| lifecycle | `start`, `start-step`, `finish-step`, `finish`, `abort`, `error` |
| text | `text-start`, `text-delta`, `text-end` |
| reasoning | `reasoning-start`, `reasoning-delta`, `reasoning-end`, `reasoning-file` |
| tools | `tool-input-start`, `tool-input-delta`, `tool-input-available`, `tool-input-error`, `tool-output-available`, `tool-output-error`, `tool-output-denied` |
| approval | `tool-approval-request`, `tool-approval-response` |
| other | `file`, `source-url`, `source-document`, `custom`, `message-metadata`, `steering-message`, `reset-step` |

A generation with one tool call and one answer:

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

The stream ends with `data: [DONE]`, which is the SDK's terminator and not something this package
adds. A text delta carries `delta` and the `id` of the text block it belongs to, so a client can
interleave several.

`tool-input-available` is the part that says *the model called this tool with this input*;
`tool-output-available` is the result. `tool-input-error` is what an unresolvable call looks like,
and its `errorText` names the tools that **were** available:

```text
data: {"type":"tool-input-error","toolCallId":"call_2","toolName":"boom","errorText":"Model tried to call unavailable tool 'boom'. Available tools: list."}
```

The part carries `toolCallId`, `toolName`, `input` and `errorText`. That message is the cheapest way
to debug an allowlist: it tells you what the route actually sent.

## Reading it

With `fetch`, since every line is one chunk:

```ts
const response = await fetch("/agent/support", {
  method: "POST",
  headers: {"content-type": "application/json"},
  body: JSON.stringify({messages: [{role: "user", content: "where is ORD-42"}]})
});

if (!response.ok) {
  throw new Error(`failed with ${response.status}`);
}

const reader = response.body.getReader();
const decoder = new TextDecoder();
let buffer = "";

for (;;) {
  const {value, done} = await reader.read();
  if (done) {
    break;
  }
  buffer += decoder.decode(value, {stream: true});
  const lines = buffer.split("\n");
  buffer = lines.pop() ?? "";
  for (const line of lines) {
    if (!line.startsWith("data: ") || line === "data: [DONE]") {
      continue;
    }
    const chunk = JSON.parse(line.slice(6));
    if (chunk.type === "text-delta") {
      process.stdout.write(chunk.delta);
    }
  }
}
```

The `buffer`/`lines.pop()` dance is the part people get wrong: a chunk boundary does not have to
fall on a line boundary, so the last partial line has to be carried to the next read.

The SDK's own client helpers do this for you — `useChat` from `@ai-sdk/react` reads the UI stream
directly, including the tool parts and the approval round trip.

## A handler that returns its own stream

A `@Chat` method may return an SDK stream result, or any async iterable of UI message chunks:

```ts
@Chat({model: "smart"})
async support(@Messages() messages: Array<any>): Promise<any> {
  return this.ai.stream({messages, prepareStep: myPrepareStep});
}
```

The wrapper recognises it by duck typing — a `toUIMessageStream` method, or a `Symbol.asyncIterator`
— and pipes it. A hand written generator works too:

```ts
@Chat({path: "/notes"})
async notes(): Promise<AsyncIterable<any>> {
  return (async function* () {
    yield {type: "text-start", id: "0"};
    yield {type: "text-delta", id: "0", delta: "first"};
    yield {type: "text-end", id: "0"};
  })();
}
```

```bash
curl -N -X POST http://localhost:8080/agent/notes
```

```text
data: {"type":"text-start","id":"0"}
data: {"type":"text-delta","id":"0","delta":"first"}
data: {"type":"text-end","id":"0"}
```

The route declares no parameter, so there is no body to send — but `-X POST` is still needed, because
curl defaults to `GET` and both decorators are `POST` only.

!!! warning "UI chunks cannot be sent as a text stream"

    A handler that returns UI message chunks on a `stream: "text"` route fails with
    `a handler returned UI message chunks, which cannot be sent as a text stream` — the raw format
    has no way to carry a chunk that is not a delta. Return an SDK stream result instead, or set the
    route to `"ui"`.

## Disconnects

An `AbortController` is created per request and wired to the response:

```ts
response.once("close", () => {
  if (!response.writableEnded) {
    controller.abort();
  }
});
```

`close` fires both when the response finished and when the client went away, and `writableEnded` is
what tells them apart. When it is a real disconnect the signal is aborted, and because the signal is
handed to the model call:

- the provider stops generating, instead of running to completion for a client that is gone;
- the **tool loop stops with it**, so a tool that was mid flight is not left running;
- the request scope is destroyed on `finish` and on `close`, so a toolset never outlives its request.

The first two depend on the provider honouring the signal, which is the SDK's job and not this
package's — a provider that ignores `abortSignal` will keep generating.

```ts
@Chat({model: "smart"})
async support(@Messages() messages: Array<any>, @AiContext() ctx: AiRequestContext): Promise<any> {
  return this.ai.stream({messages, abortSignal: ctx.abortSignal});
}
```

Passing `abortSignal` through is only needed when the handler builds the call itself; the wrapper
does it for the call it builds.

```bash
# hang up after two seconds
curl -N --max-time 2 http://localhost:8080/agent/support \
  -H 'content-type: application/json' \
  -d '{"messages":[{"role":"user","content":"count to a thousand, one number per line"}]}'
```

`--max-time` makes curl give up and close the connection, which is the `close` without
`writableEnded` the wrapper watches for. A provider that honours the signal stops generating and
takes the tool loop with it; one that ignores `abortSignal` keeps going.

## What bounds a response

The stream is piped, not collected: the package never accumulates a whole generation in memory.
`limits.maxBodyBytes` guards the **request**; a response is bounded by `limits.maxOutputTokens` per
step and `limits.timeoutMs` for the whole call, which is what a client that stops reading eventually
hits.

## Next

- [Errors](errors.md) — what happens when a generation fails, before and after the first chunk
- [Controllers and routes](controllers.md) — the `stream` option
- [Usage](usage.md) — the lifecycle and the published services