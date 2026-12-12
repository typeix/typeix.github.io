---
template: main.html
title: Caching keys and tags
description: >-
  How @typeix/resty-caching names a cache entry: the key format, the Redis Cluster hash tag, key
  functions, identity that must come from an argument, and tags as the only way to invalidate a set.
---
# Caching keys and tags

A key is the only thing that connects a read to the entry a write stored. Get it wrong and the cache
does not fail — it simply never hits, or worse, serves one caller's data to another.

## The key format

Every entry lives under a key this shape:

```text
app:cache:{user}:user:v3:42
 │    │     │     │    │  └─ the suffix your key function returned
 │    │     │     │    └──── the policy generation
 │    │     │     └───────── the policy name, or its prefix
 │    │     └─────────────── the same policy, as a Redis Cluster hash tag
 │    └───────────────────── a literal, so a monitor can tell caches from anything else
 └────────────────────────── the namespace
```

Two segments carry the policy name on purpose. `{user}` is what a cluster hashes; `user` is what a
human reads in a monitor. A key is therefore both slot safe and legible.

### The hash tag

`{user}` is a **Redis Cluster hash tag**. Everything a read needs from one policy — the value and its
reverse index — lands in the same slot, and every multi-key command this package issues addresses keys
of a single policy, so none answers `CROSSSLOT`.

That failure only appears on a cluster, which is exactly why it is designed out rather than documented
as a caveat.

Tag *set* keys are the exception, and deliberately so: a set is addressed by tag (`{user:42}:__tags`),
not by policy, because a tag is what a write names and a write does not know which entries will join it
later. Sets are only read with `SMEMBERS` and removed one key at a time, so they never take part in a
multi-key command.

### The generation

`v3` is the policy's generation, a counter bumped by `@CacheDrop({allEntries: true})`. It is how a whole
policy is invalidated in **one** `INCR` instead of a scan: every old key stays unreachable, and Redis
collects it by TTL.

The generation also makes a deploy safe. Changing the namespace or the policy's `prefix` moves every key
to a new generation, so an old version of the application and a new one cannot read each other's
entries during a rolling deploy.

## Naming an entry

`key` turns the method's arguments into the suffix.

```ts
@Cached("user", {key: ([id]) => id})
async find(id: string): Promise<User> { ... }
```

The arguments arrive as an array, in declaration order. Return a string or a number, and the operation
proceeds.

### The default key

Without `key`, the suffix is the arguments encoded in order:

```ts
@Cached("user")
async find(id: string): Promise<User> { ... }   // suffix: "42"
```

That is enough for a single-argument lookup and **wrong the moment two methods share a policy**,
because the suffix carries no method identity. Write the `key` function.

### `1` and `"1"` are different entries

The default encoding JSON-encodes each argument, so `find(1)` and `find("1")` produce different keys.
This is deliberate: a cache that conflated a number and a string would serve an entry written for one
call to the other.

### Skipping an operation

Returning `undefined` or `null` from `key` **skips the operation**:

```ts
@Cached("user", {key: ([id, tenant]) => tenant.public ? id : null})
async find(id: string, tenant: Tenant): Promise<User> { ... }
```

The method runs and returns its value; nothing is cached and nothing is evicted. This is how a
conditional key is expressed, and it is why the suffix is never `…:undefined` — a key that ends in the
literal word `undefined` would collide with a real argument of that name.

An empty string is quoted to `''` rather than dropped, so a call with an empty id does not produce a key
that ends on a separator and reads as a different entry.

### Several entries from one key

`key` may return an array. `@CacheDrop` addresses **every** entry it names:

```ts
@CacheDrop("user", {key: ([ids]) => ids})
async removeMany(ids: string[]): Promise<void> { ... }
```

A read serves one value, so an array on `@Cached` addresses only its first entry.

## Identity has to be an argument

This is the constraint that follows from being a method interceptor, and the one that causes real bugs:
**a decorator cannot read the request.**

There is no `Authorization` header, no session, no `req.user`. So a per-user entry has to take the
identity as a parameter:

```ts
@Cached("user", {key: ([user, id]) => `${user.id}:${id}`})
async find(@CurrentIdentity() user: Identity, id: string): Promise<User> { ... }
```

A key that ignores the identity serves one user's data to the next. On a shared cache that is a data
leak, not a performance problem, so it is worth a test of its own.

The same rule applies to anything else request shaped: a tenant from a header, a locale from a
negotiation, an `Accept-Language`. If the cache must vary on it, the value has to reach the method.

## Tags

A tag is how you invalidate a set the arguments cannot enumerate. Every page of a list, every view of a
tenant, every entry a background job touches — a `key` function cannot name them, because at write time
you do not know which entries will join the set later.

```ts
@Cached("user", {
  key: ([id]) => id,
  tags: ([id]) => [`user:${id}`, "users"]
})
async find(id: string): Promise<User> { ... }
```

Tags may be a static array or a function of the arguments. A static list is the common case; a function
is for a tag derived from the data.

Dropping by tag evicts every entry carrying it:

```ts
@CacheDrop("user", {tags: () => ["users"]})
async create(user: CreateUser): Promise<User> { ... }
```

### Tags are scoped by generation

A tag set is stored under the policy's generation, so `@CacheDrop({allEntries: true})` invalidates the
tags along with the entries without touching the set itself. Two policies may use the same tag name
without collision.

### A tag names a set, not an entry

`tags` adds the entry to a set. It does not make the tag a second way to read the entry — reads are by
key only. The pair you want is almost always both:

```ts
@CacheWrite("user", {key: ([user]) => user.id, tags: ([user]) => [`user:${user.id}`]})
async save(user: User): Promise<User> { ... }
```

The key evicts one entry precisely; the tag evicts everything that depends on it. See
[Invalidation](invalidation.md).

## What a key must not contain

- **A timestamp or a random value.** It would never hit, and would fill the store with entries nobody
  reads again.
- **A serialised object.** Two objects with the same content in a different property order produce
  different keys.
- **The identity of the caller, if it is not an argument.** See above — it is not available.
- **`:` or `{` inside the namespace.** Both are refused when the configuration is validated, because
  either would open a segment or a hash tag of its own and move every key somewhere unintended. A
  policy `prefix` is not validated, so keep it to a plain word.

## Next

- [Usage](usage.md) — the model and the transports
- [Invalidation](invalidation.md) — eviction by key, by tag and by policy
- [Configuration](configuration.md) — namespace, prefix and `maxKeyLength`
- [Redis](redis.md) — how the layout is stored and why it is cluster safe