---
template: main.html
title: Caching invalidation
description: >-
  The three eviction paths of @typeix/resty-caching — by key, by tag and by policy — what each costs on
  Redis, when to use before, and how a failing store is handled.
---
# Caching invalidation

A cache is only as good as its invalidation. This package offers three paths, and the difference between
them is **what it costs the store**, not how it is written.

## By key

The precise path. Evicts one entry:

```ts
@CacheDrop("user", {key: ([id]) => id})
async remove(id: string): Promise<void> {
  await this.repository.remove(id);
}
```

One `UNLINK` and one `SREM` against the reverse index. That is the cheapest thing a cache can do, and
it is the right default.

`key` may return an array, and every entry it names is evicted:

```ts
@CacheDrop("user", {key: ([ids]) => ids})
async removeMany(ids: string[]): Promise<void> { ... }
```

## By tag

Evicts a set the arguments cannot enumerate:

```ts
@CacheDrop("user", {tags: () => ["users"]})
async create(user: CreateUser): Promise<User> { ... }
```

The cost is one `SMEMBERS` to find the members, then one `UNLINK` per member, plus the bookkeeping that
removes each from its other sets. So a tag eviction is proportional to **the size of the set**, not to
the number of callers.

That is the trade to be deliberate about. A tag named `users` on a table with a million rows evicts a
million keys; the same decorator on `user:<tenant>` evicts one tenant's page.

### Key and tag together

The common shape, and the reason both options exist on one decorator:

```ts
@CacheWrite("user", {key: ([user]) => user.id, tags: ([user]) => [`user:${user.id}`, "users"]})
async save(user: User): Promise<User> { ... }
```

The key evicts the entry precisely; the tag evicts everything that depends on it. On a `@CacheDrop` the
key is evicted first and then the tags, so an entry named by both is not touched twice.

## By policy

Evicts everything the policy holds:

```ts
@CacheDrop("user", {allEntries: true})
async reindex(): Promise<void> { ... }
```

This is **one `INCR`**. Nothing is deleted and nothing is scanned — the generation is bumped, so every
existing key becomes unreachable at once, and Redis collects them by TTL.

That is why `allEntries` must be explicit. The alternative — treating "no key and no tags" as a flush —
turns a forgotten option into a cache wipe, and the decorator refuses to offer it:

```ts
@CacheDrop("user")   // refused at boot
```

`allEntries` is exclusive: it returns before the key and tag paths run, so combining it with either is
not an error but the other two are simply ignored. If you mean all three, mean the flush.

### A flush is not a delete

Two consequences worth knowing:

- Entries stay in memory (or in Redis) until their TTL expires, so a long lived process that flushes
  often holds more entries than `store.size()` on live data suggests.
- A flush is **safe across a rolling deploy**. An old version and a new version cannot read each other's
  entries, because they compute different generations.

## When the eviction must happen first

`@CacheDrop` runs **after** the method by default. That is the safe default: a rejected operation does
not throw away a good entry, because the value the cache holds is still the one the database holds.

```ts
@CacheDrop("user", {key: ([id]) => id})
async remove(id: string): Promise<void> { ... }   // evicts on success only
```

Use `before: true` for a delete that must not leave a readable entry behind when it fails half way:

```ts
@CacheDrop("user", {key: ([id]) => id, before: true})
async remove(id: string): Promise<void> { ... }
```

Now the entry is gone before the method runs, so a failure leaves a **miss** rather than a **stale
hit**. A miss is recoverable; a stale hit is not, because the application has no way to know it is
wrong.

The same choice exists on `@CacheWrite`, as `dropOnError`:

```ts
@CacheWrite("user", {key: ([user]) => user.id})                    // evicts on failure (default)
@CacheWrite("user", {key: ([user]) => user.id, dropOnError: false}) // leaves the old entry
```

Evicting on failure is the default because a write that threw may have partially applied, and an entry
believed to be current is worse than no entry.

## When the store is down

`failOpen` (default `true`) decides, and it decides per operation:

| Situation | Behaviour |
|---|---|
| the store is unreachable, `failOpen` on | serve uncached, count the error |
| the store is unreachable, `failOpen` off | the call fails |
| a write path throws | the entry is evicted, unless `dropOnError: false` |
| a `@CacheDrop` throws, `failOpen` on | counted, the method's result is returned |
| a `@CacheDrop` throws, `failOpen` off | the drop error escapes and the method's result is lost |
| a single flight outlives `lockTimeout` | the waiter produces the value itself and counts an error |

The last two rows are worth reading carefully. With `failOpen` on — the default — a failed drop is
counted and the method's result survives, because throwing would turn a stale cache into a failed
request and lose the work the method just did. With `failOpen` off the error escapes the decorator
instead, so the caller sees it and the method's result is lost.

`failOpen: false` is for a cache that is load bearing: if you cannot serve from it, you would rather
fail than serve something you cannot trust.

## Negative caching

A lookup for a row that does not exist is the case a naive cache gets wrong: it caches nothing, so
every request for the missing id reaches the database.

```ts
@CachingConfiguration({
  policies: {
    user: {ttl: 60, negativeTtl: 10}
  }
})
```

A `null` result is stored for `negativeTtl` seconds and served as a hit. `0` disables it, and a
decorator may override the policy:

```ts
@Cached("user", {key: ([id]) => id, negativeTtl: 30})   // remember misses longer
@Cached("user", {key: ([id]) => id, negativeTtl: 0})    // never remember this one
```

`undefined` is never cached, on any policy — see [Usage](usage.md). `null` is a value; `undefined` means
the method has not finished.

## Watching it

```ts
const hub = injector.getSharedInjector().get(CacheHub);
hub.stats();   // {hits, misses, writes, drops, errors}
```

`errors` counts what `failOpen` swallowed and the single flights a caller gave up on, so a silently
degraded cache stays visible. A hit rate that collapses to zero while `errors` climbs is the signature
of an unreachable store, not of a cache that stopped working.

## Next

- [Usage](usage.md) — the model and the transports
- [Keys and tags](keys-and-tags.md) — naming an entry and a set
- [Configuration](configuration.md) — every option
- [Redis](redis.md) — what each operation costs on the wire