---
template: main.html
title: Blog
date: 2026-12-17
description: >-
  Articles on building APIs with Typeix: practical comparisons and implementation walkthroughs
  drawn from the framework and its starters.
---
# Blog

Long-form notes about building services with Typeix. Each theme starts with a practical question
and answers it with code that runs on the current release: module graphs, dependency injection,
REST controllers, GraphQL resolvers and the other transports that hang off one `pipeServer` call.

## REST vs GraphQL

REST puts the response shape in the URL, the method and the server's code; GraphQL puts it in a
typed schema and lets the client select the fields it needs. The article compares the two styles on
caching, contracts, errors, versioning and query cost, then builds the same small library domain
twice in Typeix — a REST controller documented by OpenAPI and a code-first GraphQL resolver —
sharing one service and one module graph.

[Read the article](rest-vs-graphql.md)

## AI middleware

The reference pages explain the middleware hooks and how to configure them; this article builds a
concrete one: a prompt-redaction middleware that removes email addresses and bearer/token values
before a prompt reaches a local LM Studio model. It splits the implementation into typed modules for
replacement rules, prompt walking and the SDK middleware factory, wires it into a Typeix application
using the `openai-compatible` provider, checks the redacted prompt at the provider boundary with an
`ai/test` double, and covers the one-way placeholder and matching limits to design around.

[Read the article](ai-middleware.md)
