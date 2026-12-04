---
template: main.html
title: GraphQL - Mutations
description: >-
  GraphQL mutations in Typeix: input types, named arguments and the HTTP rules for executing a mutation.
---
# Mutations

Mutations are write operations. They use the same resolver class as queries and the same dependency injection and
scope rules.

## Declaring a mutation

```ts
import {Injectable, Inject} from "@typeix/resty";
import {Resolver, Mutation, Args, InputType, Field} from "@typeix/resty-graphql";
import {Book} from "~/data/book.entity";
import {BookService} from "~/services/book.service";

@InputType()
export class AddBookInput {
  @Field()
  title: string;

  @Field({nullable: true})
  authorId?: string;
}

@Injectable()
@Resolver(() => Book)
export class BooksResolver {
  @Inject() private service: BookService;

  @Mutation(() => Book)
  addBook(@Args() input: AddBookInput): Book {
    return this.service.add(input);
  }
}
```

`@Mutation(() => Book, {name, description, deprecationReason, nullable, isArray})` accepts the same options as
`@Query`.

## Input types

Only an `@InputType` can be used as an argument. Object types are output only; using one as an input is a schema
error. A field with `defaultValue` is optional in the input:

```ts
@InputType()
export class UpdateBookInput {
  @Field()
  id: string;

  @Field({nullable: true})
  title?: string;

  @Field({defaultValue: "draft"})
  status: string;
}
```

## Multiple arguments

Use named `@Args()` when the mutation takes separate arguments rather than one input object:

```ts
@Mutation(() => Book)
rename(
  @Args("id") id: string,
  @Args("title") title: string
): Book {
  return this.service.rename(id, title);
}
```

TypeScript parameter names are erased, so the name is always explicit. Use an explicit type thunk when the parameter
type is an interface or a union.

## HTTP behaviour

Mutations are executed only over `POST`. A mutation sent over `GET` answers `405` and is not executed.

| Situation | Status |
|---|---|
| Execution with errors, `data` present or null | `200` |
| Syntax or validation error, no execution | `400` |
| Malformed JSON body or missing query | `400` |
| Mutation sent over `GET` | `405` |

## Validation and errors

Validation errors (unknown field, wrong argument type, missing required input) answer `400` before execution. Errors
thrown inside a resolver are execution errors: they answer `200` with an `errors` entry and a `path`. Use
`maskErrors` in `pipeGraphQL` when resolver messages should not reach the client.
