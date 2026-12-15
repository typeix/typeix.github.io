---
template: main.html
title: GraphQL usage
description: >-
  Using @typeix/resty-graphql: how the schema is built from the module graph, the request lifecycle,
  resolver scope, the hardening options and what the endpoint answers.
---
# GraphQL usage

A GraphQL endpoint is one route, but the schema behind it is the whole application's module graph.
`@typeix/resty-graphql` generates the schema from decorators, resolves fields through the **live module
injector**, and mounts the result on the resty router after `pipeServer`.

The schema is **code-first**: there is no `.graphql` file to keep in step, because the types are the
decorators and the resolvers are the providers.

## Wiring

```ts
import {createServer} from "http";
import {Inject, Injectable, Module, RootModule, pipeServer} from "@typeix/resty";
import {
  GraphQLConfiguration, ObjectType, Field, Query, pipeGraphQL
} from "@typeix/resty-graphql";

@ObjectType()
class Article {
  @Field()
  title: string;
}

@Injectable()
export class Articles {
  async list(): Promise<Array<Article>> {
    return [{title: "hello"}];
  }
}

@ObjectType()
class QueryType {
  @Inject() private readonly articles: Articles;

  @Query(() => [Article])
  async articles(): Promise<Array<Article>> {
    return this.articles.list();
  }
}

@Module({providers: [Articles], controllers: []})
class ArticlesModule {}

@GraphQLConfiguration({path: "/graphql", maxDepth: 12})
@RootModule({shared_providers: [], controllers: [], imports: [ArticlesModule]})
class Application {}

async function bootstrap() {
  const server = createServer();
  await pipeServer(server, Application);
  await pipeGraphQL(server, Application);
  server.listen(8080);
}

bootstrap();
```

`pipeGraphQL` must run **after** `pipeServer`: it reads the module injector `pipeServer` stored on the
root module class, so the schema matches what dependency injection provides rather than a second list of
providers.

| `pipeGraphQL` does | Why it matters |
|---|---|
| walks the module graph for `@ObjectType` and resolvers | the schema is discovered, not declared twice |
| builds the schema **once**, at boot | a request executes; it does not build types |
| registers `POST`/`GET` on the resty router | the guard chain and the interceptors cover it |
| resolves every resolver from the module injector | `@Inject()`, scopes and `IAfterConstruct` behave as everywhere else; request-scoped resolver injectors also inherit the HTTP request bindings |
| reports schema diagnostics at boot | a resolver that cannot be wired is found before traffic |

A second `pipeGraphQL` on the same class and path is refused rather than mounting twice.

## The request lifecycle

```text
  POST /graphql  {query, variables, operationName}
          │
          ▼
    resty router ──▶ global interceptors ──▶ controller interceptors
          │             (@typeix/resty-security's guard chain runs here)
          ▼
    the GraphQL handler
          │
          ├─ parse ────────────────▶ a syntax error is a 400
          ├─ validate ─────────────▶ an unknown field is a 400
          ├─ depth / field count ──▶ over the limit, refused before execution
          ├─ a mutation over GET ──▶ 405, not executed
          │
          ▼
    execute ──▶ one resolver per field, from the module injector (request-scoped resolvers inherit request bindings)
          │
          ▼
    {data, errors} serialised back
```

Three properties worth internalising:

- **The query shape is measured before execution.** `maxDepth` and `maxFieldCount` bound the most
  expensive operation in a document, which is what stops a client from asking for a recursive tree.
- **The guard chain runs first,** because the endpoint is an ordinary route. A refused query never
  reaches a resolver.
- **Resolvers are per request** by default, so an injected repository is scoped the way the rest of the
  application scopes it.

## What the endpoint answers

| request | answer |
|---|---|
| `POST /graphql` | query and mutation execution |
| `GET /graphql?query=...` | queries only; a mutation over `GET` answers **405** and is not executed |
| `GET /graphql` with `Accept: text/html` | the built-in playground |
| `GET /graphql/schema.graphql` | the SDL, with `sdl: true` |

The 405 is deliberate: a `GET` is cacheable and prefetchable, and a mutation is neither.

## Configuration

`@GraphQLConfiguration` declares the endpoint on the root module; `pipeGraphQL(server, Class, config)`
merges an explicit object over it, per key. The full reference — every option, the two query limits and
which one bites first, the masking group, and what the decorator refuses at class definition — is in
[Configuration](configuration.md).

```ts
@GraphQLConfiguration({
  path: "/graphql",
  sdl: true,
  maxDepth: 12,
  maxFieldCount: 200,
  maskErrors: true
})
@RootModule({shared_providers: [], controllers: [], imports: [ArticlesModule]})
class Application {}

await pipeServer(server, Application);
await pipeGraphQL(server, Application);
```

The decorator goes on the class passed to **both** `pipeServer` and `pipeGraphQL`. On a feature module it does
nothing, because `pipeGraphQL` only reads the root module. Values are checked when the class is
**defined**, so a bad option fails at boot next to the declaration that caused it.

| option | default | meaning |
|---|---|---|
| `path` | `/graphql` | mount path |
| `sdl` | `false` | serve the SDL on `{path}/schema.graphql` |
| `strict` | `true` | throw on schema diagnostics instead of degrading a field |
| `introspection` | `true` | `false` refuses `__schema` and `__type` queries |
| `maxBatchSize` | `0` | `0` disables batching |
| `maxDepth` | — | largest selection set nesting depth |
| `maxFieldCount` | — | largest number of field selections in one operation |
| `maskErrors` | `false` | replace a resolver error message |
| `maskedMessage` | `Internal server error` | the message used when masking |
| `includeExtensions` | `false` | keep `extensions` on a masked error |
| `onError` | — | called for every formatted error, before masking |
| `contextFactory` | — | build the per request context |
| `ui` | `true` | serve the built in playground on an html request |
| `title` | `GraphQL` | playground title |

## Hardening

A GraphQL endpoint is a single route that can ask for anything, so the limits are the security surface:

| option | default | what it stops |
|---|---|---|
| `maxDepth` | off | a recursive selection set |
| `maxFieldCount` | off | one operation selecting thousands of fields |
| `maxBatchSize` | `0` (off) | a batched document with hundreds of operations |
| `maskErrors` | `false` | a resolver error leaking a stack trace or a database message |
| `maskedMessage` | `Internal server error` | the message a masked error carries |
| `sdl` | `false` | publishing the schema at `/schema.graphql` |

`maskErrors` is the one that matters in production: an unmasked GraphQL error carries the resolver's
exception message, which for a database failure is a schema fragment. It applies to **resolver** errors
only — a parse or validation error is client input and keeps its message either way, because hiding
"unknown field `titel`" would make the API impossible to use.

## Resolver scope

A resolver is a provider, and where it is declared decides what it can reach. The portable way to reach
the request is always `@Context()`:

```ts
@ObjectType()
class MutationType {
  @Inject() private readonly articles: Articles;

  @Mutation(() => Article)
  async publish(@Args("id") id: string): Promise<Article> {
    return this.articles.publish(id);
  }
}
```

!!! warning "Three scope traps"

    A resolver declared in `providers` is constructed **once at boot** even when its scope is
    `"request"`, so its constructor must not depend on request state. Injecting `IncomingMessage` or
    `ServerResponse` into one fails during `pipeServer` with `No provider IncomingMessage`. And a
    `"singleton"` resolver declared in `controllers` is not in the module injector at all, so it is
    rejected. [Resolvers](resolvers.md) has the whole table.

## Guides

- [Quick start](quick-start.md) — the first endpoint, step by step
- [Types and Fields](types-and-fields.md) — `@ObjectType`, `@InputType`, `@Field`, nullability
- [Resolvers](resolvers.md) — `@Query`, `@ResolveField`, arguments, context, scope
- [Mutations](mutations.md) — writes and input types
- [Scalars](scalars.md) — the supported scalar types
- [Unions and Enums](unions-and-enums.md) — `EnumType`, unions
- [Directives](directives.md) and [Subscriptions](subscriptions.md) — current support status
- [Configuration](configuration.md) — every option, the merge rules and what is refused
- [`@typeix/resty-graphql`](../../packages/resty-graphql.md) — the API reference