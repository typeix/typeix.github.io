---
template: main.html
title: AI errors
description: >-
  How @typeix/resty-ai frames a failure: the status before the first chunk, an in-band error part
  after it, message masking with a correlation id, and the 413 a too large payload gets.
---
# AI errors

A failure is framed by one question: **have bytes already been written?** Before the first chunk the
status is still changeable, so the failure travels back as a normal JSON body. After it, the headers
are gone and the failure has to be reported inside the stream.

| state | behaviour |
|---|---|
| before the first chunk | the status is set and a JSON body is returned through the router |
| after the first chunk | an in-band `{"type":"error", …}` part, then the stream ends |

## Before the first chunk

```json
{"message": "The service is unavailable.", "statusCode": 500, "correlationId": "2c1d6081"}
```

```bash
curl -i http://localhost:8080/agent/classify \
  -H 'content-type: application/json' \
  -d '{"prompt":"hello"}'
# HTTP/1.1 500 Internal Server Error
# {"message":"The service is unavailable.","statusCode":500,"correlationId":"2c1d6081"}
```

The status and the body arrive together, because the call failed while it was still being built — no
chunk had been written, so the status was still changeable.

The body travels back through the router like any other result, so it is serialised, logged and
covered by the framework's error pipeline.

| thrown | status | message |
|---|---|---|
| a `RouterError` | its own code | its own message |
| anything carrying `statusCode` in 400…599 | that number | its message |
| anything else | `500` | its message, or the masked one |

A `RouterError` keeps its own status **and** its own message even under masking, because those are
written by the framework for a developer to read and hiding a 400 behind a correlation id would make
it impossible to debug.

## After the first chunk

The status is gone with it, so the failure is reported by the stream itself:

```text
data: {"type":"error","errorText":"The service is unavailable."}
data: [DONE]
```

```bash
curl -i -N http://localhost:8080/agent/support \
  -H 'content-type: application/json' \
  -d '{"messages":[{"role":"user","content":"where is ORD-42"}]}'
# HTTP/1.1 200 OK
# content-type: text/event-stream
# data: {"type":"text-start","id":"0"}
# data: {"type":"error","errorText":"The service is unavailable."}
# data: [DONE]
```

A provider that fails after it has produced its first delta gives exactly this: a **200** that turns
into an error part, because by then the headers are gone.

The response stays a **200** — the headers were already flushed — and the client reads the error from
the stream like any other part. A second body written at that point would corrupt the stream, so
nothing else is returned: every branch of the router's write is guarded by `!writableEnded`.

## Masking

`errorMasking: true` replaces the message of anything that is not a framework error, and the real
error — with the same correlation id — goes to the logger:

```ts
@AIConfiguration({
  providers: [...],
  errorMasking: true,
  maskedMessage: "The service is unavailable."
})
```

| setting | default | meaning |
|---|---|---|
| `errorMasking` | `false` | replace a provider message once it could reach a client |
| `maskedMessage` | see below | the message a masked error carries |

The reason to turn it on is that a provider error is a leak: an SDK message can carry a request id, a
model name, the account a rate limit belongs to, or a fragment of the prompt.

Masking applies to **both** framings, and the two have different defaults and different log lines:

| framing | masked message when `maskedMessage` is unset | log line |
|---|---|---|
| JSON body, before the stream | `The request could not be completed.` | `[resty-ai] chat /agent/chat failed (2c1d6081): <real error>` |
| in-band part, after the stream | `The response was interrupted.` | `[resty-ai] POST /agent/chat failed mid stream: <real error>` |

Only the first carries a correlation id, because only the first can put one in front of the client —
by the time the stream has started there is no body to put it in. Setting `maskedMessage` gives both
the same wording, which is usually what you want.

```ts
@AIConfiguration({providers: [...], errorMasking: true, maskedMessage: "The service is unavailable."})
```

```text
status 200
data: {"type":"error","errorText":"The service is unavailable."}
log  [resty-ai] POST /agent/chat failed mid stream: APICallError: 429 …
```

## A payload that is too large

`limits.maxBodyBytes` is checked against the declared `content-length` **before anything is
buffered**, and a payload over it is refused with 413:

```json
{"message": "@typeix/resty-ai: payload of 48211 bytes exceeds the limit of 32768", "statusCode": 413}
```

```bash
curl -i -H 'content-type: application/json' --data-binary @big.json \
  http://localhost:8080/agent/support
# HTTP/1.1 413 Payload Too Large
# {"message":"@typeix/resty-ai: payload of 40047 bytes exceeds the limit of 32768","statusCode":413}
```

`big.json` is the payload [Parameters](parameters.md) writes. `--data-binary @file` declares a content
length, and that is what this check reads — send the same body chunked instead and no length is
declared, so the request falls through to the per parameter `limit` and is refused there with a 400.

A chunked request declares no length and is left to the per parameter `limit` of `@Messages()`, which
the body decoder applies while reading — so a large payload is refused either way, at a different
layer. See [Parameters](parameters.md) for the 400 and 415 a malformed payload gets.

## Boot failures

`pipeAI` throws rather than serving something that cannot work:

| mistake | when |
|---|---|
| `pipeAI` before `pipeServer` | immediately: `Rest application server must be initialized, please use await pipeServer(server, Application) first` |
| a model no declared provider serves | after the routes are registered, as an `error` diagnostic — and under `strict`, as a throw |
| two toolsets declaring one tool name | `pipeAI`, with both classes named |
| an unknown provider package | `pipeAI`, naming the package and the install command |
| a `@AIConfiguration` value that cannot work | at **class definition time**, before the process boots |

The last one is worth separating out: `@AIConfiguration` validates the shape TypeScript cannot see —
a duplicated namespace, a name containing the separator, a negative limit, a `stream` that is neither
`"ui"` nor `"text"` — and throws next to the declaration that caused it:

```text
@AIConfiguration: limits maxSteps must be a positive integer, received 0
@AIConfiguration: providers name "cloud" is declared twice
@AIConfiguration: stream must be "ui" or "text", received "sse"
```

Because the check runs on the decorator, a mistake is a compile-and-start failure rather than a
runtime one on the first request that touches the route.

## What is not masked

A failure inside a **tool** is not a request failure. The SDK reports it as a tool error part and the
model gets a round trip to react to it, so nothing reaches the client as an HTTP error and masking
does not apply. That is deliberate: a tool that fails on one input should not end the generation, and
hiding the reason from the model would leave it guessing.

## Next

- [Streaming](streaming.md) — the in-band error part in context
- [Parameters](parameters.md) — the 400 and 415 a payload gets
- [Configuration](configuration.md) — `errorMasking`, `maskedMessage`, `limits`