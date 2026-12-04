---
template: main.html
title: GraphQL - Scalars
description: >-
  How Typeix maps TypeScript types to GraphQL scalars, plus the exported DateTime, Base64 and JSON scalars.
---
# Scalars

The schema builder maps a declared TypeScript type to a GraphQL scalar. It uses reflected metadata only when the
type is accurate, so an erased type needs an explicit thunk.

## Automatic mapping

| TypeScript type | GraphQL type |
|---|---|
| `string` | `String` |
| `number` | `Float` |
| `boolean` | `Boolean` |
| `Date` | `DateTime` |
| `Buffer` | `Base64` |
| `BigInt` | `String` |

Use a `string` property for an id when you want it to remain a string, since a `number` becomes `Float`.

## Exported scalars

`@typeix/resty-graphql` exports `DateTime`, `Base64` and `JSONScalar`. They are the scalar instances used by the
automatic mapping:

```ts
import {ObjectType, Field} from "@typeix/resty-graphql";

@ObjectType()
class Document {
  @Field()
  createdAt: Date;      // DateTime

  @Field()
  content: Buffer;      // Base64
}
```

| Scalar | Server value | Wire value |
|---|---|---|
| `DateTime` | `Date` | ISO-8601 string |
| `Base64` | `Buffer` | base64 string |
| `JSON` | any JSON value | the value unchanged |

The mapping is driven by the declared type (`Date` and `Buffer`), not by passing the scalar as a thunk. A scalar
instance passed to `@Field(() => DateTime)` is treated like a custom scalar and rejected; see below.

## Custom scalars

A user-defined `GraphQLScalarType` is **not** accepted as a field type yet. The schema builder rejects any scalar
instance passed as a thunk with an explicit error instead of silently ignoring it.

`JSON` is exported, but a field whose declared type reflects as `Object` (for example `Record<string, unknown>`) is
erased at runtime and cannot be mapped automatically. Store the value as a `String` and parse it in the resolver, or
model the shape as an `@ObjectType`.

## Lists and nullability

`@Field(() => [DateTime])` makes a list of `DateTime`. `@Field(() => DateTime, {nullable: true})` makes the field
nullable. Both options compose:

```ts
@Field(() => [String], {nullable: true})
tags?: string[];
```
