---
template: main.html
title: GraphQL - types and fields
---
# Types and fields

With TypeScript we can map entities to GraphQL schema definitions. The schema is generated from decorator metadata,
not from a hand-written SDL file.

## Object types

Use `@ObjectType()` on a class and `@Field()` on every property that should appear in the schema:

```ts
import {ObjectType, Field} from "@typeix/resty-graphql";

@ObjectType()
export class User {
  @Field()
  id: number;

  @Field()
  firstName: string;

  @Field()
  lastName: string;

  @Field()
  age: number;
}
```

This produces:

```graphql
type User {
  id: Float!
  firstName: String!
  lastName: String!
  age: Float!
}
```

`@ObjectType({name, description})` overrides the type name and adds a description. A string argument is shorthand for
the name: `@ObjectType("User")`.

## Input types

`@InputType()` is the input counterpart. Only input types can be used as an argument or as a field of another input:

```ts
import {InputType, Field} from "@typeix/resty-graphql";

@InputType()
export class CreateUserInput {
  @Field()
  firstName: string;

  @Field()
  lastName: string;

  @Field({nullable: true})
  age?: number;
}
```

`defaultValue` marks a field optional and supplies the default:

```ts
@Field({defaultValue: "user"})
role: string;
```

## Scalars

Typeix maps the declared TypeScript types as follows:

| TypeScript type | GraphQL type |
|---|---|
| `string` | `String` |
| `number` | `Float` |
| `boolean` | `Boolean` |
| `Date` | `DateTime` |
| `Buffer` | `Base64` |
| `BigInt` | `String` |

Use a `string` property when you want an id in the schema, because `number` becomes `Float`. See
[Scalars](scalars.md) for the exported `DateTime`, `Base64` and `JSON` scalars and their behaviour.

## Nullability

Fields are **non-null by default**, which matches GraphQL expectations and catches missing data early:

```ts
@Field()                 // String!
name: string;

@Field({nullable: true}) // String
nickname?: string;
```

A non-null field whose resolver throws propagates the error to the nearest nullable parent. With non-null root fields,
one failing resolver makes the whole `data` null. Mark a field nullable when partial results are preferable.

## Lists

Use an explicit thunk for arrays:

```ts
@Field(() => [Post])
posts: Post[];

@Field(() => [[Number]])
matrix: number[][];
```

`emitDecoratorMetadata` reports `Array` for a list, which is not enough to know the item type.

## Type thunks

Reflected metadata only reports constructors. It reports `Promise` for `async` methods, `Array` for lists, and `Object`
for interfaces, type aliases, unions and `import type`. Those cases need an explicit thunk:

```ts
@Field(() => Author)       // circular reference
author: Author;

@Field(() => String)       // interface or type alias
identifier: string | number;
```

Reflected metadata is used only when it is accurate: `String`, `Number`, `Boolean`, `Date`, `Buffer` and a decorated
class used directly as the declared type.

## Hiding fields

`@HideField()` excludes a property from the schema. It is the usual way to keep a password, a hash or an internal
counter out of a public type:

```ts
@ObjectType()
class UserDto {
  @Field()
  id: string;

  @Field()
  name: string;

  @HideField()
  passwordHash: string;
}
```

## Type names

The class name is the GraphQL type name by default. Two classes with the same name would collide; the schema builder
renames the second one and emits a diagnostic. Give the type an explicit name when the class name is not unique:

```ts
@ObjectType({name: "AdminUser"})
class User {}
```
