---
template: main.html
title: Tutorial - A cached catalogue
description: >-
  A deep dive into the api-caching starter: read-through, write-through and tag invalidation with
  @typeix/resty-caching, three policies over two stores, and a counter that proves the source of
  truth was not reached.
---

# A cached catalogue

Source: [`api-caching`](https://github.com/typeix/resty-starters/tree/master/api-caching)

The thirteenth starter, and the first whose interesting code is a **decorator** rather than a handler.

[`@typeix/resty-caching`](../packages/resty-caching.md) caches a method, not a route. `@Cached` is a
dependency injection **method interceptor**, so it sees the arguments and the result of a method — which
is why the same three lines cache a service, a repository, a gRPC handler or a Kafka handler alike. This
starter applies them to a small catalogue and then makes the result **observable**, because a cache that
cannot be shown to be working is indistinguishable from one that is silently doing nothing.

## The problem it is about

A cache is the one component whose failure is invisible. Three ways it can be wrong, and none of them
raises an error:

- **It is not being used.** The decorator is there, the store is up, and every request still reaches the
  database because the key function does not match between the read and the drop.
- **It is stale.** An update writes through, but the entry a *different* route cached under a different
  key is never invalidated.
- **It is a new outage.** The store goes down and the request fails with it, because the code treats a
  cache error as a request error.

Each of those has a different fix, and the fix depends on knowing which one you have. So the starter is
built around a counter rather than a response.

## What it demonstrates

| Case | Where |
|---|---|
| read-through with an explicit key and tags | `ProductService.find` |
| negative caching, and a policy that refuses it | `find` (`negativeTtl: 5`) vs `stockOf` (none) |
| a page tagged as a whole | `page`, tagged `catalogue` |
| write-through caching the *stored* value | `save` |
| drop by the key the read used | `remove` |
| drop a tag the arguments cannot enumerate | `restock` |
| drop a whole policy, explicitly | `importAll`, `POST /admin/flush` |
| evict *before* the method runs | `retire` |
| a conditional key that bypasses the cache | `inspect`, returns `null` for a debug call |
| a method returning `undefined` | `touch` |
| three policies over two stores | `@CachingConfiguration` |

## Project layout

```text
api-caching/src
├── application.ts                          @CachingConfiguration + @RootModule
├── bootstrap.ts                            pipeServer, the Redis probe, pipeSwagger
├── controllers/rest/
│   ├── catalogue.controller.ts             one route per caching case
│   └── cache.controller.ts                 /admin/{health,stats,reads,entries,reset,flush}
└── modules
    ├── cache/
    │   ├── mini-redis.ts                   a RedisClientLike over a socket
    │   ├── redis-store.ts                  the probe that decides whether Redis is there
    │   └── late-bound-store.ts             the store that forwards once discovered
    └── products/
        ├── product.ts                      the DTOs, with @ApiProperty
        ├── product.service.ts              every decorator
        └── products.module.ts              an imported module, deliberately
```

`ProductsModule` is **imported** rather than being the root, and that is not decoration: `@CachingConfiguration`
publishes `CacheHub` as a **shared** provider, and a hub registered only on the root module injector would
be invisible from a service in an imported module. That the decorators resolve one at all is the assertion
this layout makes.

## Booting

There is **no caching pipe**. The declaration is a decorator, and the package is transport agnostic:

```ts
@CachingConfiguration({
  stores: {
    primary: {type: "memory"},
    redis: {store: redisStore}          // a ready made store, not {type: "redis"}
  },
  defaultStore: "primary",
  policies: {
    product: {store: "primary", ttl: 60, negativeTtl: 5},
    transient: {store: "primary", ttl: 10},
    listing: {store: "redis", ttl: 15, jitter: 0.2}
  },
  namespace: () => process.env.APP_NAMESPACE ?? "app"
})
@RootModule({shared_providers: [ProductService], controllers: [...], imports: [ProductsModule]})
class Application {}
```

Three policies, because a policy is a **named bundle** — store, ttl, jitter and `negativeTtl` — and the
cases need different bundles. `product` remembers a miss for five seconds; `transient` does not, which is
what a stock figure wants; `listing` is short and jittered, which is what a page wants when a warm-up
writes many at once.

`namespace` is a **function**, read once per boot. That is the deploy trick: putting `APP_VERSION` in it
makes every key from the previous release unreachable without a single delete.

### The store has to exist when the class is decorated

This is the one genuinely awkward part, and it is worth understanding before you hit it.

`@CachingConfiguration` is a **class decorator**, so its declaration is frozen when the module is
*imported* — long before `bootstrap` can await a probe for a Redis server. `CacheHub.fromConfig` then
resolves every declared store **eagerly**, inside a `before-graph` bootstrap contributor. A store that is
not ready yet therefore still has to be a real object at decoration time.

`late-bound-store.ts` is that object. It implements `CacheStore`, answers "absent" until handed the real
store, and forwards afterwards:

```ts
export class LateBoundStore implements CacheStore {
  readonly kind = "redis";
  private target: CacheStore | undefined;

  bind(store: CacheStore): void { this.target = store; }

  async get(key: string): Promise<Buffer | undefined> {
    return this.target === undefined ? undefined : await this.target.get(key);
  }
  // …the rest of CacheStore, each one guarding on `target`
}
```

It works because the hub is built **lazily**, in a `useFactory`, and only calls into the store when
something injects `CacheHub` — which is at the first cached call, by which time the probe has finished.
Until then a read is a miss, so the application serves from the source of truth exactly as it would with
`failOpen` on.

### Why not just declare `{type: "redis"}`?

Because the package refuses, and says why:

```
Cache store "redis" is declared as redis without a client -
this package does not open connections, pass {store: new RedisCacheStore(client)}
```

That is deliberate. A framework that opened a connection would choose the client library, the retry
policy and the TLS settings for every application. `RedisClientLike` is a **nine-method subset** —
`get`, `set`, `unlink?`, `del?`, `sadd`, `smembers`, `srem`, `incr` — which `ioredis` and `redis` v5 both
satisfy with no adapter class.

This starter implements it over a socket in `mini-redis.ts`, with **no new dependency**, so the example
boots with nothing installed. A real deployment would pass `new RedisCacheStore(new Redis(url))`.

## The cases, and how to see each one

Start the server first:

```bash
npm install && npm start     # listens on 8080, Swagger at /docs
```

### The cache is actually being used

```bash
curl -s -X POST localhost:8080/admin/reset > /dev/null

curl -s localhost:8080/products/SKU-1        # miss
curl -s localhost:8080/admin/reads
# {"find:SKU-1":1}

curl -s localhost:8080/products/SKU-1        # hit
curl -s localhost:8080/admin/reads
# {"find:SKU-1":1}                           <- still 1
```

`GET /admin/reads` is the assertion that matters. `GET /admin/stats` reports `hits`, and a hit proves an
entry was *found* — but only the counter proves `ProductService.find` did not run again. `ProductService`
counts its own source-of-truth reads per method for exactly this reason.

### Negative caching

```bash
curl -s -o /dev/null -w "%{http_code}\n" localhost:8080/products/NOPE   # 404
curl -s -o /dev/null -w "%{http_code}\n" localhost:8080/products/NOPE   # 404
curl -s localhost:8080/admin/reads
# {"find:NOPE":1}                                                       <- read once, two 404s
```

`find` returns `null` for a missing sku, and `null` **is** cacheable — stored for `negativeTtl`, so a
scan for missing ids cannot reach the store once per hit. `stockOf` is the same read under the `transient`
policy, which declares no `negativeTtl`, so its misses are retried every time.

### A conditional key

Returning `null` from a key function **skips the operation** — the method runs, nothing is stored, nothing
is evicted:

```bash
curl -s -X POST localhost:8080/products/SKU-1/inspect
# {"sku":"SKU-1","debug":false}

curl -s -X POST "localhost:8080/products/SKU-1/inspect?debug=true"
curl -s -X POST "localhost:8080/products/SKU-1/inspect?debug=true"
curl -s localhost:8080/admin/reads
# {"inspect:SKU-1:true":2}          <- both debug calls reached the source
```

Note what is *absent*: no `inspect:SKU-1:false`. The plain call shares the key `find` wrote, so it is
served from the same entry — which is precisely why the read's key function and the drop's have to agree.
A drop that computes a different key succeeds, returns, and leaves a stale value behind.

### Tag invalidation

`restock` knows which sku changed but not which cached **pages** mentioned it, so it drops the tag:

```bash
curl -s "localhost:8080/products?page=1&size=10" > /dev/null
curl -s -X POST "localhost:8080/products/SKU-2/restock?units=5" > /dev/null
curl -s localhost:8080/admin/stats
# {"hits":3,"misses":3,"writes":3,"drops":1,"errors":0}
```

A tag is the only way to retire a set the arguments cannot enumerate — every page of a list, every view
of a tenant. It is written next to the value and dropped by set.

### The blunt instrument, and what it does *not* do

```bash
curl -s -X POST localhost:8080/admin/flush
curl -s localhost:8080/admin/entries
# {"kind":"memory","size":1}          <- NOT zero, and that is correct
```

`allEntries` is **O(1)**: the policy moves to the next generation and the old keys become unreachable
instead of being enumerated and deleted. They are still in the store until their ttl expires, so
`size()` — which counts live *entries* — still reports one. What proves the flush worked is the next read:

```bash
curl -s -X POST localhost:8080/admin/reset > /dev/null
curl -s localhost:8080/products/SKU-3 > /dev/null     # reads: 1
curl -s -X POST localhost:8080/admin/flush > /dev/null
curl -s localhost:8080/products/SKU-3 > /dev/null
curl -s localhost:8080/admin/reads
# {"find:SKU-3":2}                   <- had to go back to the source
```

Assert on the counter, not on the entry count, or the test looks like a bug.

### Which store answered

```bash
curl -s localhost:8080/admin/health
# {"status":"ok","stores":{"product":"memory","transient":"memory","listing":"redis"}}
```

`listing` reports `redis` whether or not a server is reachable, because the store reports the backend it
is *declared* for — which is what makes the declaration visible rather than the connection.

## Guards the package puts in your way

These are worth knowing, because each one replaces a silent failure with an error at the right moment:

- **`@Cached` needs a `Promise`-returning method.** A synchronous method is refused at *decoration* time,
  because the DI executor never awaits a sync chain and the interceptor would return a `Promise` where the
  declaration says otherwise.
- **Two caching decorators on one method are refused.** Every interceptor of a chain runs before the
  handler, so `@Cached` plus `@CacheWrite` would read and write the same key with an undefined order.
- **`@CacheDrop` demands `key`, `tags` or `allEntries`.** "No key and no tags" used to mean "flush the
  policy", which turned a forgotten option into a cache wipe.
- **A policy name that is not declared fails loudly**, rather than falling back to defaults and caching
  something with the wrong ttl.
- **`undefined` is not cacheable.** The executor treats it as "not computed" and would run the method
  again, so `touch()` stores nothing and returns the value.
- **A key function may only return a string or a finite number**, and `null`/`undefined` mean "skip".
  `undefined` would otherwise become the literal string `"undefined"`, so every call with a missing id
  would share one entry.

## Redis

```bash
docker compose up -d --wait redis     # from the workspace root, then restart the app
```

Redis is the one service in the workspace a starter **degrades** without. With no server listening the
application logs `no Redis at redis://127.0.0.1:6379 — starting without it` and every route still answers,
because the `listing` policy falls back to an empty store and `failOpen` turns a store failure into a miss.

`failOpen` defaults to `true` and is left alone on purpose. A store that is down answers the fallback and
counts an error, so an outage costs latency and never availability. Setting it `false` would make Redis a
new single point of failure for a read path.

The store writes **hash-tagged keys** (`{<policy>}:…`), so a tag set and a generation `INCR` land in one
slot. On a single node those tags are inert; switching to a Redis Cluster needs no code change. Removal
uses `UNLINK` rather than `DEL`, so freeing a large value runs on a background thread instead of blocking
the server.

## Testing it

```bash
npm test          # 30 specs, 3 suites, no network, no Redis
```

Three suites, and the split is deliberate:

- **`mini-redis-spec.ts`** runs `MiniRedis` and `RedisCacheStore` against a **real RESP server** built in
  the suite, rather than a mock of the client. A mistake in the encoder or the decoder then shows up as a
  wrong answer instead of being hidden behind a fake that agrees with it. It asserts `UNLINK` rather than
  `DEL`, tag sets in both directions, and the generation `INCR`.
- **`caching-spec.ts`** boots the application **once** and asserts the behaviour over HTTP, because
  `pipeServer` stores the module injector on the root module class and a second boot throws. Every case
  shares one `Application` and resets the service counters between cases instead of rebuilding the graph.
- **`modules/cache/late-bound-store-spec.ts`** covers `LateBoundStore` in both states — before a backend is
  bound every read answers absent and every write is swallowed, after it delegates to the real store — which
  is the guard that keeps a not-yet-ready cache from turning into a request failure under `failOpen`.

## Where to go next

- [`@typeix/resty-caching`](../packages/resty-caching.md) — the full API, `CacheStore` and how to write
  your own backend
- [`@typeix/resty`](../packages/resty.md) — the interceptor pipeline these decorators ride on
- [A secured AI agent](resty-ai.md) — another starter whose interesting behaviour is not a handler