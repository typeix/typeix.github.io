---
template: main.html
title: Caching usage
description: >-
  How @typeix/resty-caching works: @Cached, @CacheWrite and @CacheDrop as dependency injection method
  interceptors, what a cache hit costs, and the rules every transport shares.
---
# Caching usage

Caching is a method interceptor, not a request interceptor. A decorator sees the **arguments and the
result of a method**, never a request — and that single decision is what lets the same three lines cache
a service, a repository, a controller method, a gRPC handler or a Kafka handler.

It also means a decorator cannot read `Authorization`. Identity has to be an argument; see
[Keys and tags](keys-and-tags.md).

## The three decorators

| Decorator | Does |
|---|---|
| `@Cached(policy, options?)` | Serves the stored value on a hit; on a miss runs the method and stores the result |
| `@CacheWrite(policy, options?)` | Runs the method and stores its result, refreshing what a read cached |
| `@CacheDrop(policy, options)` | Evicts by key, by tag, or the whole policy |

```ts
import {Cached, CacheDrop, CacheWrite} from "@typeix/resty-caching";

@Injectable()
export class UsersService {
  constructor(private readonly repository: UserRepository) {}

  @Cached("user", {key: ([id]) => id})
  async find(id: string): Promise<User> {
    return this.repository.find(id);
  }

  @CacheWrite("user", {key: ([id]) => id, tags: ([id]) => [`user:${id}`]})
  async save(user: User): Promise<User> {
    return this.repository.save(user);
  }

  @CacheDrop("user", {key: ([id]) => id, tags: ([id]) => [`user:${id}`]})
  async remove(id: string): Promise<void> {
    await this.repository.remove(id);
  }
}
```

One caching decorator per method. Two on one method is refused at boot, naming the class and the method.

## Declaring the configuration

`@CachingConfiguration` sits on the root module. It publishes one `CacheHub` as a **bootstrap
contribution** built in `before-graph`, which is early enough that a service in a module created later
in the same boot still resolves it.

```ts
import {CachingConfiguration} from "@typeix/resty-caching";

@CachingConfiguration({
  stores: {
    primary: {type: "memory"}
  },
  policies: {
    user: {ttl: 60, negativeTtl: 10}
  }
})
@RootModule({
  shared_providers: [UsersService],
  controllers: [UserController]
})
class Application {}
```

A policy names what a cache entry costs: how long it lives, which store holds it, how much jitter
spreads the expiry. A decorator names **which entry**: its key and its tags.

Keeping the two apart is the whole design. A policy is shared by every method that reads the same kind
of data; a key is specific to one call.

The decorators reach the hub through `method.injector`, never through a constructor parameter. That
matters: resty builds a method interceptor with `getProviders`, so a constructor parameter becomes a
provider of the *request* injector and would be constructed a **second** time — silently, and with an
empty configuration. Resolving from `method.injector` is what makes the hub a singleton in practice.

## What a hit costs

A hit is one `GET` and a `JSON.parse`. There is no reflection, no key building on the hot path beyond
string concatenation, and no second call to the store.

A miss runs the method once and writes the result. **Two concurrent calls for the same key run the
method once** — the second caller waits for the first flight rather than joining it in the database.
This is the stampede case a cache exists to prevent, and it is why `lockTimeout` exists.

## The rule that applies on every transport

**A method that returns `undefined` is never cached.**

The DI executor treats `undefined` as "not computed yet" and would run the method again, so the hub
declines to store it rather than write an entry that can never be served. The method still returns its
value; nothing is remembered.

This is worth knowing because it fails *silently*: the interceptor runs, counts a miss, writes nothing,
and every later call is a miss again. On a Kafka consumer, where a handler that returns nothing is the
normal shape, it reads exactly like a broken cache.

```ts
// never cached - returns undefined
@Cached("order")
async handle(@KafkaBody() order: Order): Promise<void> { ... }

// cached - returns a value
@Cached("order", {key: ([order]) => order.id})
async handle(@KafkaBody() order: Order): Promise<Order> {
  await this.service.handle(order);
  return order;
}
```

`null` is different, and deliberately so: `null` is a value, and caching it for `negativeTtl` seconds
is what stops a lookup for a missing row from reaching the database on every request.

## Transports

The decorators are transport agnostic because they never touch a request. All three of these are the
same three lines:

```ts
// a resty controller
@Cached("user", {key: ([id]) => id})
@GET("/users/<id>")
async find(@PathParam("id") id: string): Promise<User> { ... }

// a gRPC handler
@Cached("user", {key: ([request]) => request.id})
@Unary()
async find(@GrpcMessage() request: FindUser): Promise<User> { ... }

// a Kafka handler
@Cached("order", {key: ([order]) => order.id})
@Topic("orders.created")
async handle(@KafkaBody() order: Order): Promise<Order> { ... }
```

A controller is worth a note: resty builds a controller's interceptor **again for every request**, so
any state held on the interceptor instance would be reset each time. The package keeps all of its state
on the hub and resolves it through `method.injector`, which is why caching works there at all.

## Boot errors

Every misconfiguration is refused when the class is defined, not at the first request:

| Mistake | Refusal |
|---|---|
| `@Cached` on a synchronous method | Needs a Promise-returning method; a synchronous one would return a Promise where the declaration says otherwise |
| `@Cached` on a getter, a setter or a field | Not a method, so there is no argument list to build a key from |
| Two caching decorators on one method | Names the class and the method |
| `@CacheDrop()` with no `key`, `tags` or `allEntries` | An implicit flush of the whole policy is not offered |
| A policy naming an undeclared store | Names the policy and the store |
| A decorator naming an undeclared policy | Names the decorator and the policy |
| `ttl` that is not positive | Names the policy |
| `jitter` outside `[0, 1)` | Names the policy |
| A Redis store with no `url` | Names the store and offers both ways to supply a client |

The synchronous-method refusal is the one that surprises people, and the reason is in the message: the
interceptor is `async`, so wrapping a synchronous method would hand back a `Promise` where the
signature promises a plain value.

## Next

- [Quick start](quick-start.md) — a working application in four steps
- [Keys and tags](keys-and-tags.md) — how an entry is named, and how a set is invalidated
- [Invalidation](invalidation.md) — the three eviction paths and what each costs
- [Configuration](configuration.md) — every option, and the two configuration styles
- [Redis](redis.md) — the store, its key layout and why it is cluster safe