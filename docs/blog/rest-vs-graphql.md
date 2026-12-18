---
template: main.html
title: REST vs GraphQL
date: 2026-12-17
description: >-
  How REST and GraphQL differ in practice, and how to build the same library domain twice in
  Typeix with a REST controller and a code-first GraphQL resolver sharing one service and one
  module graph.
---
# REST vs GraphQL

REST and GraphQL both expose server data over HTTP, but they put the API contract in different
places. REST defines a set of resources — a URL and an HTTP method for each one — and the server
decides what each response contains. GraphQL defines a typed schema and serves it through a single
endpoint; the client chooses which fields and nested objects it wants in each request.

Neither style is universally better. The useful question is which one fits the client, the data
shape and the operational constraints of the API. This article compares the two on the parts that
actually differ, then implements the same small library domain twice in Typeix: a REST controller
and a code-first GraphQL resolver, both served from one module graph and one shared service.

## What each style optimises

### REST: resources, HTTP semantics and caching

REST maps operations to resources. `GET /library/books` returns the book collection,
`GET /library/authors/a-1` returns one author, `POST /library/books` creates a book. The method
carries the intent and the response status carries the outcome: `200` for a successful read, `404`
for a missing resource, `400` for a malformed payload.

That shape lines up with the rest of HTTP. `GET` responses can be cached by browsers, proxies and
CDNs using `Cache-Control`, `ETag` and `Last-Modified`; a `404` is understood by every client and
load balancer without reading a payload. The trade-off is that the representation is fixed by the
endpoint. If a screen needs an author and their books, the server either embeds the books in the
author response — sending them even to clients that only want the name — or the client makes a
second request. The usual symptoms are over-fetching and extra round trips for composite screens.

In Typeix the contract of a REST API is documented from the routes themselves.
[`@typeix/resty-swagger`](../packages/resty-swagger.md) generates an OpenAPI 3.1 document from the
rules the router registered, so the document and the live routes cannot drift apart.

### GraphQL: one endpoint, typed selection sets

GraphQL exposes one endpoint and one schema. A request contains a document that selects fields —
including fields on nested objects — and the server validates that document against the schema
before executing it. One query can read an author and only the book titles the screen needs, and
another query can ask for the same author without the books at all.

The response shape is part of the request, so a single endpoint serves many clients with different
data needs. The costs move to the server side: an untrusted client can ask for an expensive query,
and a field resolver that runs once per parent object turns a nested selection into an N+1 query
problem. HTTP caching also becomes less automatic, because most GraphQL traffic is `POST` and the
cache key is the query document rather than a URL.

In Typeix the schema is code-first. Types and resolvers are decorated classes, the schema is built
once at boot, and every field executes through the module injector. The endpoint itself is an
ordinary route on the resty router, so the same guard chain and interceptors that protect REST
routes run before a GraphQL operation executes.

## Side-by-side comparison

| Concern | REST | GraphQL |
|---|---|---|
| Endpoint shape | One URL per resource; method selects the operation | One endpoint (`POST /graphql`, `GET` for queries only) |
| Response shape | Fixed by the server for each route | Chosen by the client through the selection set |
| Contract | OpenAPI generated from the registered routes | Executable SDL schema generated from decorators |
| Fetching related data | Embedded in the response or fetched in another request | Nested selection in one request |
| HTTP caching | Native: `GET`, `Cache-Control`, `ETag`, proxies and CDNs | Mostly `POST`; caching needs application support or persisted queries |
| Outcomes | HTTP status codes per route | Transport and validation errors use status codes; resolver errors appear in `{data, errors}` with HTTP `200` |
| Versioning | New path, media type or header; old and new versions coexist | Additive schema evolution and deprecation metadata; breaking changes still need a migration plan |
| Main performance risk | Over-fetching and request waterfalls | Expensive or recursive queries and N+1 field resolvers |
| Protection | Per-route guards, interceptors and body validation | Guard chain on the single endpoint plus query depth, field count and batch limits |
| Tooling | OpenAPI UI, HTTP clients, curl | Introspection, SDL, the built-in playground and typed clients |

The two styles are not mutually exclusive. In Typeix both read the same module injector, share the
same providers and run on the same HTTP server. A service can expose REST for resource CRUD and
cacheable reads, and GraphQL for screens that need client-shaped data, without duplicating the
business logic.

## The same domain in Typeix

The example is a small library catalogue: authors and books. One model, one service and one module
serve both APIs.

```text
src
├─ library
│  ├─ models.ts
│  ├─ library.service.ts
│  ├─ books.controller.ts
│  ├─ library.resolver.ts
│  └─ library.module.ts
└─ bootstrap.ts
```

Install the packages this example uses:

```shell
npm i @typeix/resty @typeix/resty-graphql @typeix/resty-swagger graphql
```

`graphql` is a peer dependency of `@typeix/resty-graphql`. It has to appear once in the dependency
tree, because two copies break `instanceof` checks inside the GraphQL executor.

### One model, two decorator sets

The model carries GraphQL decorators for the schema and OpenAPI decorators for the REST document.
Both are metadata only, so one class serves both protocols without a mapping layer.

```ts
import {Field, ObjectType} from "@typeix/resty-graphql";
import {ApiProperty, ApiSchema} from "@typeix/resty-swagger";

@ObjectType()
@ApiSchema({name: "Book"})
export class Book {
  @Field()
  @ApiProperty({example: "b-1"})
  id: string;

  @Field()
  @ApiProperty({example: "Dune"})
  title: string;

  @Field()
  @ApiProperty({example: "a-1"})
  authorId: string;

  @Field()
  @ApiProperty({example: 1965})
  year: number;
}

@ObjectType()
@ApiSchema({name: "Author"})
export class Author {
  @Field()
  @ApiProperty({example: "a-1"})
  id: string;

  @Field()
  @ApiProperty({example: "Frank Herbert"})
  name: string;

  @Field(() => [Book])
  @ApiProperty({type: () => [Book]})
  books: Array<Book> = [];
}
```

`@Field(() => [Book])` needs the explicit thunk: `emitDecoratorMetadata` reports `Array` for a
list, and the element type is erased. The `@ApiProperty({type: () => [Book]})` thunk does the same
job for the OpenAPI document. The `books` field is initialised to an empty array so the REST
response always has a stable shape; the GraphQL field resolver in
[Selection sets and field resolvers](#selection-sets-and-field-resolvers) fills it per author.

Ids are declared as `string` on purpose. A `number` maps to GraphQL `Float`, while a string keeps
an id as `String!` in the schema. See [Scalars](../documentation/graphql/scalars.md) for the full
type mapping.

### Shared service

Both APIs call the same injectable service, so the demo data and write logic are defined once.

```ts
import {Injectable} from "@typeix/resty";
import {Author, Book} from "./models";

@Injectable()
export class LibraryService {
  private readonly authors: Array<Author> = [
    {id: "a-1", name: "Frank Herbert", books: []},
    {id: "a-2", name: "William Gibson", books: []}
  ];

  private readonly books: Array<Book> = [
    {id: "b-1", title: "Dune", authorId: "a-1", year: 1965},
    {id: "b-2", title: "Neuromancer", authorId: "a-2", year: 1984}
  ];

  listAuthors(): Array<Author> {
    return this.authors;
  }

  findAuthor(id: string): Author | undefined {
    return this.authors.find(author => author.id === id);
  }

  listBooks(authorId?: string): Array<Book> {
    return authorId ?
      this.books.filter(book => book.authorId === authorId) :
      this.books;
  }

  findBook(id: string): Book | undefined {
    return this.books.find(book => book.id === id);
  }

  addBook(input: {title: string; authorId: string; year: number}): Book {
    const book: Book = {
      id: `b-${this.books.length + 1}`,
      title: input.title,
      authorId: input.authorId,
      year: input.year
    };
    this.books.push(book);
    return book;
  }
}
```

### REST: fixed representations and status codes

The controller maps resources to routes. Every list response has the server-chosen shape: an author
always arrives with their books embedded, and a book always carries all four fields.

```ts
import {Body, Controller, GET, Inject, PathParam, POST, RouterError} from "@typeix/resty";
import {LibraryService} from "./library.service";

class CreateBookDto {
  title: string;
  authorId: string;
  year: number;
}

@Controller({path: "/library"})
export class LibraryController {
  @Inject() private readonly library: LibraryService;

  @GET("/authors")
  authors() {
    return this.library.listAuthors().map(author => ({
      ...author,
      books: this.library.listBooks(author.id)
    }));
  }

  @GET("/authors/<id>")
  author(@PathParam("id") id: string) {
    const author = this.library.findAuthor(id);
    if (!author) {
      throw new RouterError(`Author ${id} not found`, 404);
    }
    return {...author, books: this.library.listBooks(author.id)};
  }

  @GET("/books")
  books() {
    return this.library.listBooks();
  }

  @POST("/books")
  addBook(@Body() input: CreateBookDto) {
    return this.library.addBook(input);
  }
}
```

The router serialises the returned value, so the handler never touches the response object.
`@Body()` decodes the JSON payload into a `CreateBookDto` instance before the handler runs, and a
missing author becomes a `RouterError` with status `404`.

Query the REST endpoints:

```shell
curl -s http://localhost:3000/library/books
```

```json
[
  {"id": "b-1", "title": "Dune", "authorId": "a-1", "year": 1965},
  {"id": "b-2", "title": "Neuromancer", "authorId": "a-2", "year": 1984}
]
```

A client that only wants book titles still receives the full objects. That is the fixed
representation: convenient for documentation and caching, wasteful when the screen needs less.

To add a book:

```shell
curl -s -X POST http://localhost:3000/library/books \
  -H 'content-type: application/json' \
  -d '{"title":"Count Zero","authorId":"a-2","year":1986}'
```

```json
{"id":"b-3","title":"Count Zero","authorId":"a-2","year":1986}
```

### GraphQL: selection sets and field resolvers

The GraphQL side exposes the same service through decorated resolvers. `@Args()` on an
`@InputType` flattens the input fields into individual GraphQL arguments, so the generated schema
looks like `addBook(title: String!, authorId: String!, year: Float!): Book!`.

```ts
import {Inject, Injectable} from "@typeix/resty";
import {
  Args, Field, InputType, Mutation, Parent, Query, ResolveField, Resolver
} from "@typeix/resty-graphql";
import {LibraryService} from "./library.service";
import {Author, Book} from "./models";

@InputType()
export class CreateBookInput {
  @Field()
  title: string;

  @Field()
  authorId: string;

  @Field()
  year: number;
}

@Injectable()
@Resolver(() => Author)
export class LibraryResolver {
  @Inject() private readonly library: LibraryService;

  @Query(() => [Author])
  authors(): Array<Author> {
    return this.library.listAuthors();
  }

  @Query(() => Author, {nullable: true})
  author(@Args("id") id: string): Author | undefined {
    return this.library.findAuthor(id);
  }

  @Query(() => [Book])
  books(
    @Args({name: "authorId", type: String, nullable: true}) authorId?: string
  ): Array<Book> {
    return this.library.listBooks(authorId);
  }

  @ResolveField(() => [Book], {name: "books"})
  authorBooks(@Parent() author: Author): Array<Book> {
    return this.library.listBooks(author.id);
  }

  @Mutation(() => Book)
  addBook(@Args() input: CreateBookInput): Book {
    return this.library.addBook(input);
  }
}
```

Three details are doing the work:

* **The `authorBooks` method uses `{name: "books"}`** because `@ResolveField` defaults to the method
  name. This attaches the resolver to `Author.books` without colliding with the root `books` query.
* **`@Parent()` receives the author produced by the parent query.** The field resolver runs only
  when the selection set asks for `books`, so a client that requests only author names never pays
  for the lookup.
* **`nullable: true`** marks the optional `authorId` argument and the nullable `author` result.
  Fields and arguments are non-null by default.

A query that selects only titles:

```shell
curl -s http://localhost:3000/graphql \
  -H 'content-type: application/json' \
  -d '{"query":"{ books { title } }"}'
```

```json
{"data":{"books":[{"title":"Dune"},{"title":"Neuromancer"}]}}
```

The same endpoint answers a nested selection in one round trip:

```shell
curl -s http://localhost:3000/graphql \
  -H 'content-type: application/json' \
  -d '{"query":"query { authors { name books { title } } }"}'
```

```json
{"data":{"authors":[{"name":"Frank Herbert","books":[{"title":"Dune"}]},{"name":"William Gibson","books":[{"title":"Neuromancer"}]}]}}
```

A mutation uses the flattened input fields as arguments:

```shell
curl -s http://localhost:3000/graphql \
  -H 'content-type: application/json' \
  -d '{"query":"mutation { addBook(title: \"Count Zero\", authorId: \"a-2\", year: 1986) { id title } }"}'
```

```json
{"data":{"addBook":{"id":"b-3","title":"Count Zero"}}}
```

!!! warning "Field resolvers are the N+1 trap"

    `authorBooks(@Parent() author)` runs **once per author**. With the in-memory service that is
    free; with a database it becomes one query per row. Batch the lookup per request — collect the
    parents, run one query, map the results back — or attach a request-scoped loader through
    `contextFactory` and read it with `@Context()`. The
    [Resolvers guide](../documentation/graphql/resolvers.md#context) shows the context wiring.

### Module and boot

Both the controller and the resolver are registered in one module. `pipeGraphQL` runs after
`pipeServer` because it reads the module injector that `pipeServer` stored on the root module.

```ts
import {Module} from "@typeix/resty";
import {LibraryController} from "./books.controller";
import {LibraryResolver} from "./library.resolver";
import {LibraryService} from "./library.service";

@Module({
  controllers: [LibraryController],
  providers: [LibraryService, LibraryResolver]
})
export class LibraryModule {}
```

```ts
import {createServer} from "http";
import {pipeServer, RootModule} from "@typeix/resty";
import {pipeGraphQL} from "@typeix/resty-graphql";
import {pipeSwagger} from "@typeix/resty-swagger";
import {LibraryModule} from "./library/library.module";

@RootModule({shared_providers: [], controllers: [], imports: [LibraryModule]})
class Application {}

async function bootstrap() {
  const server = createServer();
  await pipeServer(server, Application);
  await pipeGraphQL(server, Application, {
    path: "/graphql",
    sdl: true,
    maxDepth: 10,
    maxFieldCount: 200
  });
  await pipeSwagger(server, Application, {path: "/docs"});
  server.listen(3000);
}

bootstrap();
```

| URL | What it serves |
|---|---|
| `GET /library/authors`, `GET /library/books` | REST resources, documented in OpenAPI |
| `POST /library/books` | REST write with `@Body()` |
| `POST /graphql` | GraphQL queries and mutations; `GET` is queries only |
| `GET /graphql/schema.graphql` | SDL, because `sdl: true` |
| `GET /graphql` with `Accept: text/html` | the built-in playground |
| `GET /docs` | OpenAPI 3.1 document for the REST routes only |

Swagger documents the controllers, not the GraphQL operations: the GraphQL handler is piped onto
the server rather than registered as a controller, so it has no route definition to document. The
GraphQL endpoint publishes its own SDL and playground instead.

## Hardening the graph

A GraphQL endpoint is one route that can ask for anything, so its limits are part of the API
design. The example sets `maxDepth` and `maxFieldCount`, which refuse an operation before execution
when its selection set is too deep or selects too many fields. The
[GraphQL configuration reference](../documentation/graphql/configuration.md) lists the remaining
options: `maxBatchSize`, `introspection: false` and `maskErrors`, which is the one that matters in
production because an unmasked resolver error can leak a database message to the client.

On the REST side the per-route pipeline does the equivalent work: `@Body()` validation rejects bad
payloads with `400` or `415`, and route guards decide access before the handler runs. In Typeix's
[`@typeix/resty-security`](../packages/resty-security.md) guard chain, the GraphQL endpoint is
protected by the same rules because it is an ordinary route — a refused query never reaches a
resolver.

## Which one to choose

REST is usually the better default when the API is resource-oriented, when HTTP caching and status
codes are part of the contract, when responses are streamed or uploaded, or when many independent
clients consume stable URLs. GraphQL is usually the better fit when clients need different slices
of a nested domain, when one screen would otherwise make several round trips, or when a typed
schema and client-selected fields are worth the query-cost controls and the N+1 discipline.

You do not have to decide for the whole application. Because Typeix attaches both protocols to one
module graph, a service can expose REST for cacheable resources and GraphQL for client-shaped
reads, and both go through the same providers, scopes, interceptors and security chain.

## Next steps

* [REST controllers](../documentation/rest/controllers.md) — routing, path params, `RouterError`
  and response handling
* [GraphQL quick start](../documentation/graphql/quick-start.md) — schema, resolvers and
  `pipeGraphQL`
* [GraphQL resolvers](../documentation/graphql/resolvers.md) — arguments, context, field
  resolvers and scopes
* [Code-first GraphQL tutorial](../tutorials/ts-graphql.md) — a complete starter with REST and
  GraphQL side by side
* [`@typeix/resty-graphql` reference](../packages/resty-graphql.md) — every option and limit
