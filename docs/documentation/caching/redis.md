---
template: main.html
title: Caching with Redis
description: >-
  RedisCacheStore in @typeix/resty-caching: bringing your own client, the key layout, why it is Redis
  Cluster safe, UNLINK over DEL, and what each operation costs on the wire.
---
# Caching with Redis

Redis is optional. The package ships **no Redis client** — not as a dependency, not as an optional one —
because a cache library that opens a connection has decided something about your process that is not
its call to decide.

You bring the client. The package adapts it.

## Bring your own client

```bash
npm i ioredis
```

```ts
import {RedisCacheStore} from "@typeix/resty-caching";
import Redis from "ioredis";

const client = new Redis(process.env.REDIS_URL);

@CachingConfiguration({
  stores: {
    primary: {store: new RedisCacheStore(client)}
  },
  policies: {
    user: {ttl: 60}
  }
})
@RootModule({shared_providers: [], controllers: []})
class Application {}
```

`RedisCacheStore` accepts anything shaped like `RedisClientLike` — `ioredis`, the official `redis` v5
client, or a test double. It needs `get`, `set`, `sadd`, `smembers`, `srem` and `incr`, and treats
`unlink` and `del` as optional.

Your client stays yours: you decide when to connect, when to retry, when to close it.

## What it needs

| Method | Required | Notes |
|---|---|---|
| `get(key)` | yes | returns the stored string or `null` |
| `set(key, value, "PX", ms)` | yes | the TTL is **always** passed as milliseconds |
| `sadd`, `smembers`, `srem` | yes | the tag sets |
| `incr(key)` | yes | the policy generation |
| `unlink(keys)` | no | preferred; falls back to `del` |
| `del(keys)` | no | used when `unlink` is absent |

A client with neither `unlink` nor `del` reports zero removals rather than throwing, so an eviction on
an incomplete double is a no-op, not a crash.

## `UNLINK`, not `DEL`

Eviction uses `UNLINK` when the client has it.

`DEL` frees memory on the Redis main thread, so deleting a large value or a large set blocks every other
client for the duration. `UNLINK` detaches the key and frees it on the background thread. On a cache
whose whole job is to be deleted often, that is the difference between a cache and a source of latency
spikes.

## The key layout

```text
app:cache:{user}:user:v3:42                  the value
app:cache:{user}:user:v3:42:__tags           the reverse index: which tags this key carries
{user:v3:users}:__tags                       a tag set: which keys carry this tag
{user}:__version                             the policy generation
```

Three shapes, and the third is the one that needs explaining.

### The value and its reverse index

Both carry `{user}` — a Redis Cluster **hash tag** — so they land in the same slot.

### The generation

`{user}:__version` also carries `{user}`, so a read of the generation and a read of the entry are in one
slot.

### The tag sets

A tag set is `{tag}:__tags` — keyed by the **tag**, not by the policy. That is deliberate: a set is
addressed by what a write names, and a write does not know which entries will join it later.

It does mean a tag set lives in a different slot from the entries it indexes. That is harmless here,
because sets are only read with `SMEMBERS` and removed one key at a time — they never take part in a
multi-key command. The package's own tests assert that **every multi-key removal stays inside one slot**,
which is the property that actually prevents `CROSSSLOT`.

## Binary safety

A `Buffer` is stored as **base64**, with one leading byte recording the payload format and whether it
was compressed.

Base64 costs about a third more space, and it is bought deliberately: raw bytes round-trip differently
through `ioredis` and the official client, and through a cluster proxy, and a cache that silently
corrupts a value is worse than one that is a third larger.

The format byte is what makes a wrong prefix visible. Read an entry written by a different namespace and
the format is refused by name, rather than parsed as garbage.

## What each operation costs

| Operation | Wire cost |
|---|---|
| a hit | one `GET` |
| a miss then a store | one `GET`, one `SET`, plus one `SADD` per tag |
| `@CacheDrop` by key | one `UNLINK`, one `SREM`, one `SREM` on the reverse index |
| `@CacheDrop` by tag | one `SMEMBERS`, then one `UNLINK` per member |
| `@CacheDrop({allEntries: true})` | one `INCR` |
| reading the generation | memoised for a second, so usually nothing |

The generation is memoised for one second per policy, which is why a burst of reads does not pay a round
trip for it. A flush drops the memo immediately, so the next read uses the new generation rather than
rebuilding the key it just made unreachable.

Note the tag eviction: it is proportional to the **size of the set**, not to the number of callers. A
tag named `users` on a million rows evicts a million keys. See [Invalidation](invalidation.md).

## Cluster

Every key the package writes carries a hash tag, and every multi-key command addresses keys of one
policy. `CROSSSLOT` therefore cannot happen — which matters because it only appears on a cluster, so a
key layout that is wrong for one is invisible in development.

A tag set is the one key that is not co-located with its members, and the reason it is safe is that no
multi-key command ever touches one.

## Memory and eviction policy

Set Redis's own `maxmemory-policy` to something that suits a cache — `allkeys-lru` is the usual choice.
The package sets a TTL on every entry, so entries expire on their own, but a flush only makes entries
*unreachable*; Redis reclaims the memory when the TTL elapses.

That is the trade `allEntries` makes: one `INCR` instead of a scan, at the cost of holding the old
entries until they expire.

## The in-process alternative

`{type: "memory"}` needs no client, no connection and no lifecycle, and is held to identical semantics
by a shared contract suite in the package's tests.

Use it for a single process worker, a test, or a cache that is purely a latency optimisation. The moment
you run more than one instance the caches diverge — each process holds its own copy, and a
`@CacheDrop` on one does not reach the others — so you want Redis for correctness, not just for scale.

## Next

- [Usage](usage.md) — the model and the transports
- [Keys and tags](keys-and-tags.md) — the key format and the hash tag
- [Invalidation](invalidation.md) — the three eviction paths
- [Configuration](configuration.md) — every option