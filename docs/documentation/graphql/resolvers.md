---
template: main.html
title: GraphQL - Resolvers
description: >-
  GraphQL resolvers in Typeix: @Query, @ResolveField, @Args, @Context, dependency injection and resolver scope.
---
# Resolvers

Resolvers map GraphQL operations to application data. In REST you often call several resources to read, create,
update and delete; a GraphQL request can execute several of those operations against one endpoint.

## Queries

`@Resolver()` marks a resolver class. `@Query()` marks a read operation. The type thunk is required whenever the
return type is a list, a promise or an erased type:

```ts
import {Injectable} from "@typeix/resty";
import {Resolver, Query} from "@typeix/resty-graphql";
import {User} from "~/data/user.entity";
import {UserService} from "~/services/user.service";

@Injectable()
@Resolver(() => User)
export class UserResolver {
  @Inject() private userService: UserService;

  @Query(() => [User])
  users(): Array<User> {
    return this.userService.find();
  }
}
```

The resolver must be registered in a module `providers` (or `controllers`, see below) so it is part of the module
graph that `pipeGraphQL` scans.

## Field resolvers

`@ResolveField()` extends an object type field. It is the natural place for a relation or a computed value:

```ts
@Resolver(() => User)
export class UserResolver {
  @Inject() private permissionService: PermissionService;

  @ResolveField(() => [Permission])
  permissions(@Parent() user: User): Array<Permission> {
    return this.permissionService.find(user);
  }
}
```

The `@Resolver(() => User)` thunk tells the schema builder which object type the field belongs to. Without it,
`@ResolveField` has no target type.

## Arguments

There are three forms of `@Args()`:

```ts
// one named argument
@Query(() => User)
user(@Args("id") id: string) {}

// one named argument with options
@Query(() => [User])
users(@Args({name: "firstName", nullable: true}) firstName?: string) {}

// flatten an @InputType into arguments
@Mutation(() => User)
create(@Args() input: CreateUserInput) {}
```

Use an explicit type when the parameter type is erased:

```ts
@Query(() => User)
find(@Args("id", () => String) id: string) {}
```

## Execution values

| Decorator | Value |
|---|---|
| `@Parent()` | the object returned by the parent resolver |
| `@Context()` | the per request context, including `injector`, `request` and `response` |
| `@Info()` | the GraphQL resolve info |

```ts
@Query(() => [Book])
books(@Context() context: any) {
  return context.loaders.books.load();
}
```

## Dependency injection

- Resolvers are resolved per resolver from the module that declares them, so a resolver declared in an imported
  module is created from that module's injector.
- Constructor and property injection work as usual.
- A handler parameter without a GraphQL decorator is injected, not bound to an argument:

```ts
@Query(() => Book)
book(@Args("id") id: string, service: BookService) {   // service is injected
  return service.find(id);
}
```

### `providers` versus `controllers`

resty instantiates every module `providers` entry **at boot**, before any request exists. That has two effects:

- A resolver declared in `providers` is constructed once at boot even when its scope is `"request"`, so its
  constructor must not depend on request state.
- Injecting `IncomingMessage`/`ServerResponse` into a resolver declared in `providers` fails during `pipeServer`
  with `No provider IncomingMessage`.

Declare the resolver in `controllers` instead when it has to inject the request. Controllers are created lazily, so the
request is available, and resty's router ignores them because they have no `@Controller` decorator.

```ts
@Module({providers: [], controllers: [RequestAwareResolver]})
```

Request injection only works for request scope; a `"singleton"` resolver declared in `controllers` is not in the
module injector and is rejected. The portable way to reach the request is always `@Context()`.

## Resolver scope

Resolvers default to **request scope**, which matches resty controllers: a fresh instance per HTTP request, created
from a child injector that is destroyed on `response.finish`. That child injector also inherits the HTTP request
injector's local bindings (identity, identity context, request, response and the resolved route), so a request-scoped
resolver can inject the request and the caller's identity exactly like a controller can.

```ts
@Resolver()                                    // request scope, the default
class BooksResolver {}

@Resolver(undefined, {scope: "singleton"})     // one instance per process
class TaxonomyResolver {}
```

| | `"request"` (default) | `"singleton"` |
|---|---|---|
| Instance | new per HTTP request | once, from the module injector |
| Injected services | module scoped, shared, plus the request bindings | module scoped, shared |
| Cost | one child injector per module per request | none after boot |
| Per request state | safe | must never be stored |

Only the resolver is per request, not the graph. A resolver that fans out over many items is still one instance for
that operation, so a `@ResolveField` called per list item does not allocate per item.

Because the request bindings are visible, the security package's method decorators work on resolver methods too:

```ts
@Resolver()
class ArticlesResolver {
  @Query(() => [Article])
  @Guard("inGrant('EDITOR')")
  adminArticles(@CurrentIdentity() who: Identity): Article[] {
    return this.articles.forEditor(who.name);
  }
}
```

## Context

The context is created per request:

```ts
@GraphQLConfiguration({
  contextFactory: injector => ({loaders: createLoaders(), user: undefined, injector})
})
@RootModule({shared_providers: [], controllers: [], imports: [LibraryModule]})
class Application {}
```

`injector`, `request` and `response` are added when the returned object does not define them. Use `@Context()` to read
it, which is the natural place for per-request dataloaders.

## Interceptors

Method interceptors from `@typeix/di` work on resolver methods exactly as they do on any other provider method. This is
useful for logging, authorization or result shaping:

```ts
import {createMethodInterceptor, Inject, Injectable, Interceptor, Method} from "@typeix/resty";

@Injectable()
class LoggerInterceptor implements Interceptor {
  @Inject() private logger: Logger;

  async invoke(method: Method): Promise<any> {
    const result = await method.invoke();
    this.logger.debug({args: method.methodArgs, result});
    return result;
  }
}

export function LogOutput(message: string) {
  return createMethodInterceptor(LogOutput, LoggerInterceptor, {message});
}
```

```ts
@Query(() => [User])
@LogOutput("Logging UserResolver.users")
users(): Array<User> {
  return this.userService.find();
}
```
