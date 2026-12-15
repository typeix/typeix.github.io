---
template: main.html
title: GraphQL - Quick Start
description: >-
  Serve a code-first GraphQL endpoint from resty with @typeix/resty-graphql: object types, resolvers and pipeGraphQL.
---
# GraphQL

GraphQL is a query language and runtime for APIs. It provides a more flexible and efficient way to interact with web
services than a fixed set of REST endpoints, because clients select exactly the fields they need.

Typeix ships a code-first GraphQL adapter: [`@typeix/resty-graphql`](../../packages/resty-graphql.md). The schema is
generated from decorators, resolvers are resolved through the module injector, and the endpoint is mounted on the resty
router after `pipeServer`.

!!! note
    This page documents the built-in adapter. Older Typeix documentation described a manual
    [Type-GraphQL](https://typegraphql.com/) controller; that setup is no longer needed for a resty application.

## Requirements

- Node.js `^26.0.0`
- `@typeix/resty` `^10.2.0`
- `graphql` `^16.0.0` as a peer dependency

`graphql` is a peer on purpose: two copies of the package in one tree break `instanceof` checks inside the graphql
executor.

## Installation

```bash
npm i @typeix/resty-graphql graphql
```

## Quick start

```ts
import {createServer} from "http";
import {pipeServer, Injectable, Inject, Module, RootModule} from "@typeix/resty";
import {
  GraphQLConfiguration, pipeGraphQL, Resolver, Query, Mutation, ObjectType, InputType, Field, Args
} from "@typeix/resty-graphql";

@ObjectType()
class Book {
  @Field()
  id: string;

  @Field()
  title: string;
}

@InputType()
class AddBookInput {
  @Field()
  title: string;
}

@Injectable()
class BookService {
  private readonly books = [{id: "1", title: "Dune"}];

  list() {
    return this.books;
  }

  add(title: string) {
    return {id: String(this.books.length + 1), title};
  }
}

@Resolver()
class BooksResolver {
  @Inject() private service: BookService;

  @Query(() => [Book])
  books(): Book[] {
    return this.service.list();
  }

  @Mutation(() => Book)
  addBook(@Args() input: AddBookInput): Book {
    return this.service.add(input.title);
  }
}

@Module({providers: [BookService, BooksResolver], controllers: []})
class LibraryModule {
}

@GraphQLConfiguration({path: "/graphql"})
@RootModule({shared_providers: [], controllers: [], imports: [LibraryModule]})
class Application {
}

async function bootstrap() {
  const server = createServer();
  await pipeServer(server, Application);
  await pipeGraphQL(server, Application);
  server.listen(8080);
}
```

## Routes

| Route | Content |
|---|---|
| `POST /graphql` | query and mutation execution |
| `GET /graphql?query=...` | queries only, a mutation over GET answers `405` and is not executed |
| `GET /graphql` with `Accept: text/html` | built in playground |
| `GET /graphql/schema.graphql` | SDL, with `sdl: true` |

## Next steps

- [Types and fields](types-and-fields.md) — `@ObjectType`, `@InputType`, `@Field`, nullability and type thunks
- [Resolvers](resolvers.md) — `@Query`, `@ResolveField`, arguments, context and resolver scope
- [Mutations](mutations.md) — writes and input types
- [Scalars](scalars.md) — supported scalar types
- [Enums](unions-and-enums.md) — `EnumType`
- [Directives](directives.md) and [Subscriptions](subscriptions.md) — current support status
- [Package reference](../../packages/resty-graphql.md) — options, query limits, error masking, diagnostics
