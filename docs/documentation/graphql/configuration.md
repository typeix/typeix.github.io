---
template: main.html
title: GraphQL configuration
description: >-
  Every @typeix/resty-graphql option: what @GraphQLConfiguration declares on the root module, what
  pipeGraphQL overrides, the merge rules, the query limits and the error masking group.
---
# GraphQL configuration

`@GraphQLConfiguration` declares the endpoint on the root module. `pipeGraphQL(server, Class, config)`
may override it with an explicit object, merged **per key**.

```ts
@GraphQLConfiguration({
  path: "/graphql",
  sdl: true,
  strict: true,
  introspection: false,
  maxDepth: 12,
  maxFieldCount: 200,
  maxBatchSize: 0,
  maskErrors: true,
  title: "Acme API"
})
@RootModule({shared_providers: [], controllers: [], imports: [ArticlesModule]})
class Application {}
```

The decorator belongs on the class passed to **both** `pipeServer` and `pipeGraphQL`. Applying it to a
feature module has no effect, because `pipeGraphQL` only reads the root module.

## Every option

| option | default | meaning |
|---|---|---|
| `path` | `/graphql` | mount path, normalised to a leading slash and no trailing one |
| `sdl` | `false` | serve the SDL on `{path}/schema.graphql` |
| `strict` | `true` | throw on schema diagnostics instead of degrading a field |
| `introspection` | `true` | `false` refuses `__schema` and `__type` queries |
| `maxBatchSize` | `0` | `0` disables batching |
| `maxDepth` | — | largest selection set nesting depth, unset disables the check |
| `maxFieldCount` | — | largest number of field selections in one operation |
| `maskErrors` | `false` | replace a resolver error message with `maskedMessage` |
| `maskedMessage` | `Internal server error` | the message used when masking |
| `includeExtensions` | `false` | keep `extensions` on a masked error |
| `onError` | — | called for every formatted error, before masking |
| `contextFactory` | — | build the per request context |
| `ui` | `true` | serve the built in playground on an html request |
| `title` | `GraphQL` | playground title |

!!! warning "`instanceFor` is accepted and ignored"

    `GraphQLServerConfig` extends the schema builder's `SchemaOptions`, so TypeScript accepts an
    `instanceFor`. `pipeGraphQL` always supplies its own resolver-instance function — the one that
    honours `@Resolver({scope})` — so a value you set here is **overwritten and never read**. It is
    listed here because the type allows it, not because it does anything.

### The two limits, and which one bites first

They bound different things, and a load test usually hits the smaller:

| limit | bounds | when it fires |
|---|---|---|
| `maxDepth` | how deeply a selection set nests | a query that reaches further than allowed |
| `maxFieldCount` | how many fields one operation selects | a wide query, however shallow |

Neither has a default, so both are off until you set them. They are refused as a GraphQL error, not a
transport error:

```text
Query depth 14 exceeds the maximum of 12
Query selects 214 fields, the maximum is 200
```

A `maxDepth` is the cheap defence against the classic nesting attack — `{ a { b { c … } } }` written a
hundred levels deep — while `maxFieldCount` bounds the work one operation can cause.

### The masking group

`maskErrors`, `maskedMessage`, `includeExtensions` and `onError` belong together, and three of them
matter only when another is set:

```ts
@GraphQLConfiguration({
  maskErrors: true,
  maskedMessage: "Something went wrong",
  onError: (error, info) => logger.error({masked: info.masked, cause: error.originalError ?? error})
})
```

| rule | consequence |
|---|---|
| masking needs `maskErrors: true` | `maskedMessage` alone changes nothing |
| only resolver errors are masked | an error carrying a `path` reached a resolver; parse and validation errors keep their message either way |
| `extensions` are dropped unless `includeExtensions: true` | they regularly carry database or upstream payloads |
| `onError` runs before masking | masking without logging loses the cause entirely |

`onError` receives `(error, {masked})`, so a log line can record whether the client saw the truth.

## Overriding at boot

```ts
await pipeGraphQL(server, Application, {path: "/api/graphql"});
```

The explicit object wins on every key it sets. There is no nested option merged per key:

| option | how an explicit object combines with the declared one |
|---|---|
| scalars and booleans | replaced |
| `contextFactory`, `onError` | **replaced whole** |

A factory from one configuration paired with an `onError` from the other would be a stranger than
either alone, so nothing merges deeper. Everything the decorator declared that the argument does not
mention survives — that is what makes a second mount, or a test with different limits, possible
without touching the class.

## What is refused, and when

`@GraphQLConfiguration` validates the shape TypeScript cannot see and throws **at class definition
time**:

| mistake | error |
|---|---|
| not an object | `@GraphQLConfiguration: configuration must be an object` |
| a limit that is not a positive integer | `… maxDepth must be a positive integer, received 0` |
| a path that is empty or not a string | `… path must be a non empty string, received 42` |
| a switch that is not a boolean | `… introspection must be a boolean, received "yes"` |

The four booleans checked are `introspection`, `sdl`, `maskErrors` and `includeExtensions`. The three
limits are `maxDepth`, `maxFieldCount` and `maxBatchSize`, and all three must be integers greater than
zero — a `maxBatchSize` of `0` means *disabled*, which is the default, not a refusal.

Because the check runs on the decorator, a mistake is a start-up failure rather than a runtime one on
the first request.

!!! note "The configuration is copied"

    The decorator stores a copy of the object it was given, so mutating the literal afterwards cannot
    change what `pipeGraphQL` reads at boot.

## Reading it back

```ts
import {graphqlConfigurationOf, mergeGraphQLConfiguration} from "@typeix/resty-graphql";

const declared = graphqlConfigurationOf(Application);       // undefined when no decorator
const effective = mergeGraphQLConfiguration(declared, {path: "/api/graphql"});
```

`mergeGraphQLConfiguration` is the same function `pipeGraphQL` calls, so a spec can compute the
effective configuration without booting.

## Next

- [Usage](usage.md) — the lifecycle, the pipeline and the three endpoints
- [Quick start](quick-start.md) — the first endpoint, step by step
- [Resolvers](resolvers.md) — `@Query`, `@ResolveField`, arguments, context, scope
- [`@typeix/resty-graphql`](../../packages/resty-graphql.md) — the API reference