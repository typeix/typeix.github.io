---
template: main.html
title: GraphQL - Directives
description: >-
  GraphQL directives in Typeix: @deprecated, the built-in include and skip directives, and what is not supported.
---
# Directives

## Schema directives

Typeix does not currently generate custom GraphQL directives. The schema is built from decorators, and a
`directive @foo on ...` declaration cannot be attached through the provided API.

Use the built-in GraphQL directives that every schema supports:

```graphql
query Books($withAuthors: Boolean!) {
  books {
    title
    author @include(if: $withAuthors) {
      name
    }
  }
}
```

`@include`, `@skip` and `@deprecated` are handled by the `graphql` executor and the schema builder respectively.
`@deprecated` is produced by `deprecationReason`:

```ts
@Field({deprecationReason: "Use displayName"})
name: string;

@Query(() => [Book], {deprecationReason: "Use searchBooks"})
books(): Book[] {}
```

## Decorator based behavior

For cross-cutting behavior, use method interceptors instead of schema directives. They run on the server, can inject
services, and work on any resolver method:

```ts
@Query(() => [User])
@LogOutput("Logging UserResolver.users")
users(): User[] {}
```

See [Resolvers](resolvers.md#interceptors) for the interceptor pattern.

## Client directives

Client-provided directives that are not part of the GraphQL specification are rejected by validation with a `400`
response. Registering a custom validation rule is not exposed by `pipeGraphQL`.
