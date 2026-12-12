---
template: main.html
title: Caching configuration
description: >-
  Every option of @typeix/resty-caching: stores, policies, defaultStore, namespace, failOpen,
  lockTimeout, compressOver and maxKeyLength, plus how to merge a declaration in a test.
---
# Caching configuration

One decorator on the root module carries the whole declaration.

```ts
import {CachingConfiguration} from "@typeix/resty-caching";

@CachingConfiguration({
  namespace: "app",
  stores: {
    primary: {store: new RedisCacheStore(client)},
    local: {type: "memory"}
  },
  defaultStore: "local",
  failOpen: true,
  lockTimeout: 5000,
  compressOver: 4096,
  maxKeyLength: 512,
  policies: {
    user: {store: "primary", ttl: 60, negativeTtl: 10, jitter: 0.2, prefix: "find"}
  }
})
@RootModule({shared_providers: [], controllers: []})
class Application {}
```

Every field is optional. `@CachingConfiguration()` with nothing declared boots a hub holding one
in-process store and no policies — which means every decorator fails loudly on its undeclared policy
rather than caching into nowhere.

## `stores`

A map of name to store. A policy names one by name; a decorator never does.

| Form | Use |
|---|---|
| `{store: myStore}` | any `CacheStore` you built. **Always** takes precedence |
| `{type: "memory"}` | the in-process store; needs nothing else |
| `{type: "redis", url}` | accepted by the validator but **throws at boot** — see below |

```ts
stores: {
  primary: {store: new RedisCacheStore(new Redis(url))},
  local: {type: "memory"}
}
```

With no `stores` at all, the hub opens one in-process store named `memory`. That is enough for a single
process worker, a test, or a cache that is purely a latency optimisation.

`MemoryCacheStore` and `RedisCacheStore` are held to identical semantics by a shared contract suite, so
switching a store changes the lifetime of your entries and nothing else.

### Writing your own store

`CacheStore` is the whole contract: `get`, `set`, `del`, `addTag`, `untag`, `keysOfTag`, `tagsOfKey`,
`forgetTag`, `version`, `bumpVersion` and `kind`. Implement it and pass it through `store`.

That is the escape hatch for a client the package has never heard of — a managed cache, a test double,
a store with its own batching. The decorators and the hub do not care.

!!! warning "`type: \"redis\"` is not usable"

    `CacheStoreDefinition` also declares `database`, `cluster` and `connectionTimeout`. None of the five
    fields is read when the hub is built: `createStore` returns the `store` you passed, or an in-process
    store, and **throws** for `{type: "redis"}` because the package never opens a connection.

    Use `{store: new RedisCacheStore(client)}`.

## `policies`

A named set of costs. A policy is shared by every method that reads the same kind of data.

| Option | Default | Meaning |
|---|---|---|
| `store` | `defaultStore` | which store holds the entries |
| `ttl` | `60` | seconds an entry lives |
| `negativeTtl` | `0` | seconds a `null` result is remembered; `0` disables it |
| `jitter` | `0` | fraction of the `ttl` used as random spread, `0.2` = ±20% |
| `prefix` | — | extra segment between the policy and the generation |

A decorator may override `ttl`, `negativeTtl` and `jitter` per method. `prefix` is policy only.

### `jitter`

Without jitter, a batch of entries written together expires together, and the next request after that
misses all of them at once — a self-inflicted stampede on a schedule.

```ts
user: {ttl: 60, jitter: 0.2}
```

Each entry's TTL becomes `60s ± 20%`, so the expiries spread over twelve seconds. `jitter` must be in
`[0, 1)`; `0` means no spread.

### `prefix`

An extra key segment, for a policy shared by several methods that must not collide:

```ts
policies: {
  user: {ttl: 60, prefix: "find"}
}
```

Keys become `app:cache:{user}:user:find:v0:42`. Use it when one policy serves two methods whose `key`
functions would otherwise produce the same suffix.

## `defaultStore`

The store a policy uses when it names none.

```ts
stores: {primary: {...}, backup: {...}},
defaultStore: "primary",
policies: {
  user: {ttl: 60}          // uses primary
}
```

With no `defaultStore` and no `store` on the policy, the **first declared store** is used. That is
ordered by declaration, so do not rely on it — name the store or set the default.

## `namespace`

A prefix on every key, and the cheapest way to invalidate a whole cache.

```ts
namespace: "app"                              // a string
namespace: () => process.env.APP_VERSION      // a function
```

A function is read **once per boot**, so `() => process.env.APP_VERSION` moves every key on a deploy
without deleting anything: the old entries become unreachable and Redis collects them by TTL. An old
version and a new version cannot read each other's entries during a rolling deploy.

`:` and `{` are refused, because either would open a segment or a hash tag of its own. The default is
`app`.

## `failOpen`

Default `true`. Decides what happens when the store is unreachable:

- **`true`** — serve the uncached value and count the error. A cache that fails a request has become a
  new single point of failure.
- **`false`** — the call fails. For a cache that is load bearing, where serving an untrustworthy value
  is worse than serving nothing.

It is decided per operation, not per process, so one flaky store call does not take the application
down while `failOpen` is on.

## `lockTimeout`

Default `5000` milliseconds. How long a caller may wait for a single flight it does not control.

Two concurrent calls for one key run the method once and the second waits. Without a bound, one stalled
store call would hold every later caller for that key for as long as the stall lasts — which turns a
slow dependency into a queue, and then into an outage.

A caller that passes its budget produces the value itself and counts an error, rather than queueing
behind a producer that may never settle. A flight that has already settled still wins, so a warm flight
costs nothing.

## `compressOver`

Default `4096` bytes; `0` disables.

A value whose serialised form exceeds the threshold is compressed before it is stored, with one byte of
header recording whether it was. The threshold is exclusive, so a value of exactly that size is not
compressed.

This is for large, repetitive payloads — a rendered list, a computed report. Below the threshold
compression costs more than it saves, and the default is set so a normal object never pays for it.

## `maxKeyLength`

Default `512` characters. A key longer than this is **rejected**, not truncated.

Truncating would collapse two different entries onto one key, which is the failure mode a cache cannot
recover from: the second write would silently overwrite the first. Rejecting surfaces the bug at the
call that caused it.

The default is generous — a key is a namespace, a policy, a generation and a suffix — so hitting it
means a `key` function is building something unintended, usually a serialised object.

## Merging a declaration

`mergeCachingConfiguration` composes two declarations, one level deep:

```ts
import {mergeCachingConfiguration} from "@typeix/resty-caching";

const merged = mergeCachingConfiguration(
  {stores: {primary: {store: redis}}, policies: {user: {ttl: 60}}},
  {policies: {user: {ttl: 1}}}
);
// primary survives, user.ttl is 1
```

`stores` and `policies` merge by name, so overriding one store keeps the others; every other field is a
scalar and the explicit value wins.

This is a plain function — **`@CachingConfiguration` does not call it for you**. Put one declaration on
one module and merge before passing it:

```ts
@CachingConfiguration(mergeCachingConfiguration(base, overrides))
@RootModule({})
class TestApplication {}
```

That is how a test points one policy at an in-process store without redeclaring the application.

## Reading a declaration back

```ts
import {cachingConfigurationOf} from "@typeix/resty-caching";

cachingConfigurationOf(Application);   // the declared config, or undefined
```

Returns a **copy**, so a caller cannot write the declaration the hub was built from.

## Next

- [Usage](usage.md) — the model and the transports
- [Keys and tags](keys-and-tags.md) — how a key is built
- [Invalidation](invalidation.md) — the three eviction paths
- [Redis](redis.md) — the store and its key layout