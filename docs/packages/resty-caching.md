---
template: main.html
title: "@typeix/resty-caching"
description: >-
  The @typeix/resty-caching package: declarative caching for typeix as dependency injection method
  interceptors, with @Cached, @CacheWrite and @CacheDrop over a Redis or an in-process store.
---
# @typeix/resty-caching

Declarative caching for the [resty](resty.md) framework, optimised for Redis.

A method is annotated, the framework caches its result, and an update invalidates what the read cached.
There is no proxy and nothing to mount: `@Cached` is a dependency injection **method interceptor**, so it
sees the arguments and the result of a method rather than a request. The same three lines therefore cache
a service, a repository, a controller method, a gRPC handler or a Kafka handler.

The package ships **no Redis client**. `RedisCacheStore` adapts a client you already own, so the library
never decides when your process connects.

!!! info "Release"

    `@typeix/resty-caching` arrived in **Typeix 9.7.0** and is current at **10.0.0**. It was the 20th
    package and remains the only addon that does not depend on `@typeix/resty`.

## Requirements

- Node.js `^26.0.0`
- `@typeix/resty` `^10.0.0`
- a Redis client, only if you use a Redis store

## Install

```bash
npm i @typeix/resty-caching
```

For Redis, add your own client:

```bash
npm i ioredis          # or: npm i redis
```

## Quick start

```ts
import {Injectable} from "@typeix/resty";
import {Cached, CacheDrop, CacheWrite, CachingConfiguration} from "@typeix/resty-caching";

@Injectable()
export class UsersService {
  @Cached("user", {key: ([id]) => id, tags: ([id]) => [`user:${id}`]})
  async find(id: string): Promise<User> {
    return this.repository.find(id);
  }

  @CacheWrite("user", {key: ([user]) => user.id, tags: ([user]) => [`user:${user.id}`]})
  async save(user: User): Promise<User> {
    return this.repository.save(user);
  }

  @CacheDrop("user", {key: ([id]) => id, tags: ([id]) => [`user:${id}`]})
  async remove(id: string): Promise<void> {
    await this.repository.remove(id);
  }
}

@CachingConfiguration({
  stores: {primary: {store: new RedisCacheStore(client)}},
  policies: {user: {ttl: 60, negativeTtl: 10, jitter: 0.2}}
})
@RootModule({shared_providers: [UsersService]})
class Application {}
```

No pipe, no server, no port. The hub is published while the graph is built.

## How it works

`@CachingConfiguration` publishes one `CacheHub` on the shared injector as a **bootstrap contribution**,
built in `before-graph` — early enough that a service in a module created later in the same boot still
resolves it. Each decorator registers a method interceptor that reads the hub from `method.injector`.

Reading that last part carefully matters. resty builds a method interceptor with `getProviders`, so a
**constructor parameter becomes a provider of the request injector** and would be constructed a second
time — silently, and with an empty configuration. Resolving from `method.injector` is what keeps the hub
a singleton.

The same property is why caching works on a controller at all: resty rebuilds a controller's interceptor
on **every request**, so any state held on the interceptor instance would be reset each time. All cache
state lives on the hub.

A **policy** is what an entry costs — TTL, store, jitter. A decorator names **which entry** — its key
and its tags. Keeping the two apart is the design.

## What it decides for you

- **One flight per key.** Two concurrent calls for the same key run the method once; the second waits.
  A caller that passes `lockTimeout` produces the value itself rather than queueing behind a producer
  that may never settle.
- **Generations, not scans.** `@CacheDrop({allEntries: true})` is one `INCR`, not a `KEYS` sweep. Old
  keys stay unreachable and Redis reclaims them by TTL.
- **Cluster-safe keys.** Every key carries a `{policy}` hash tag, and every multi-key command addresses
  keys of one policy, so `CROSSSLOT` cannot happen.
- **Jitter.** Expiries spread instead of a whole batch missing at the same millisecond.
- **Binary safety.** A `Buffer` is stored as base64 with a one-byte header, so a wrong namespace is
  refused by name instead of parsed as garbage.
- **`failOpen`.** A store that is unreachable serves the uncached value by default, because a cache that
  fails a request has become a new single point of failure.

## Guides

- [Quick start](../documentation/caching/quick-start.md)
- [Usage](../documentation/caching/usage.md) — the model, what a hit costs, the transports
- [Keys and tags](../documentation/caching/keys-and-tags.md) — the key format, identity, tags
- [Invalidation](../documentation/caching/invalidation.md) — by key, by tag, by policy
- [Configuration](../documentation/caching/configuration.md) — every option
- [Redis](../documentation/caching/redis.md) — the store, its layout and its wire cost

## API reference

### Decorators

| Export | Kind | Purpose |
|---|---|---|
| `@Cached(policy, options?)` | decorator | serve the stored value; store the result on a miss |
| `@CacheWrite(policy, options?)` | decorator | run the method and store its result |
| `@CacheDrop(policy, options)` | decorator | evict by key, by tag or by policy |
| `@CachingConfiguration(config)` | decorator | declare stores, policies and the namespace |
| `CACHING_CONFIGURATION` | const | the metadata key of the declaration |
| `cachingConfigurationOf(Class)` | function | read a declaration back, as a copy |
| `mergeCachingConfiguration(declared, explicit)` | function | compose two declarations, one level deep |

### Configuration types

| Export | Purpose |
|---|---|
| `CachingConfig` | `stores`, `policies`, `defaultStore`, `namespace`, `failOpen`, `lockTimeout`, `compressOver`, `maxKeyLength` |
| `CachePolicy` | `store`, `ttl`, `negativeTtl`, `jitter`, `prefix` |
| `CacheStoreDefinition` | `store`, `type`, `url`, `database`, `cluster`, `connectionTimeout` |
| `CacheKeyOptions`, `CacheReadOptions`, `CacheWriteOptions`, `CacheDropOptions` | the per-decorator options |
| `CacheKeyFn`, `CacheTagFn` | `(args) => key` and `(args) => tags` |

### Stores

| Export | Purpose |
|---|---|
| `CacheStore` | the contract: `get`, `set`, `del`, `addTag`, `untag`, `keysOfTag`, `tagsOfKey`, `forgetTag`, `version`, `bumpVersion`, `kind` |
| `MemoryCacheStore` | the in-process store; takes an injectable clock, and `clear()` / `size()` for tests |
| `RedisCacheStore` | adapts a client; needs `get`, `set`, `sadd`, `smembers`, `srem`, `incr` |
| `RedisClientLike` | the client shape `RedisCacheStore` accepts |

### Hub

| Export | Purpose |
|---|---|
| `CacheHub` | `read`, `write`, `remember`, `drop`, `policyOf`, `storeOf`, `stats`, `fromConfig` |
| `CacheReadResult` | `hit`, `value`, `negative` |
| `CacheStats` | `hits`, `misses`, `writes`, `drops`, `errors` |

### Interceptors

| Export | Purpose |
|---|---|
| `CacheReadInterceptor` | the chain step behind `@Cached` |
| `CacheWriteInterceptor`, `CacheDropInterceptor` | the chain steps behind `@CacheWrite` and `@CacheDrop` |
| `CacheOperation` | the operation a decorator recorded: policy, kind, options and a `Class#method` identity |

The three interceptors are exported so a transport can register them itself, but the decorators do this
for you.

## Telemetry

When a telemetry provider is published under the `TELEMETRY` token, each caching interceptor runs inside
a child span of the active request, message, job or RPC span:

| Span | Attributes |
|---|---|
| `cache.read <policy>` | `cache.policy`, `cache.operation: "read"`, `cache.operation.method`, `cache.hit`, and `cache.negative: true` for a remembered `null` |
| `cache.write <policy>` | `cache.policy`, `cache.operation: "write"`, `cache.operation.method`, `cache.written: true` when a value was stored |
| `cache.drop <policy>` | `cache.policy`, `cache.operation: "drop"`, `cache.operation.method`, `cache.before` |

Telemetry is optional: without a provider no span is created, a throwing span setter never changes the
cached value or masks an error, and the span always ends. The parent span comes from
`@typeix/router`'s `runInTelemetrySpan`, so a cached call inside an HTTP route, a gRPC call, a Kafka
record or a BullMQ job nests in that operation's trace. See [Observe](../documentation/observe/usage.md).

## Relation to other packages

| Package | Relation |
|---|---|
| [`@typeix/di`](di.md) | method interception, and the injector the hub is resolved from |
| [`@typeix/metadata`](metadata.md) | the decorator metadata the interceptors read |
| [`@typeix/modules`](modules.md) | bootstrap contributions, which is how the hub is published |
| [`@typeix/resty`](resty.md) | **not** a dependency; a controller method is cached because the interceptor is a method interceptor |
| [`@typeix/resty-security`](resty-security.md) | the two compose: a guard runs before the handler, so a cached value is always an authorised one |
| [`@typeix/resty-observe`](resty-observe.md) | turns on the `cache.read` / `cache.write` / `cache.drop` spans through the `TELEMETRY` provider |
| [`@typeix/router`](router.md) | the `TELEMETRY` contract and `runInTelemetrySpan` the cache spans use |

## Not in v1

| Not supported | Why |
|---|---|
| an in-process L1 layer | a second level needs pub/sub invalidation to stay coherent, and that is a different package |
| `@CacheGroup` | grouping two methods under one tag is what `tags` already does |
| a second caching decorator on one method | refused at boot, naming the class and the method |
| request scoped cache state | a method interceptor never sees a request, by design |
| a bundled Redis client | the client's lifecycle belongs to the application |