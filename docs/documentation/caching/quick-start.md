---
template: main.html
title: Caching quick start
description: >-
  A cached read, a write-through and an invalidation with @typeix/resty-caching: one decorator each,
  no pipe, no server and no Redis required to start.
---
# Caching quick start

Caching needs no pipe and no port. There is nothing to mount — `@CachingConfiguration` publishes a hub
while the module graph is built, and the decorators resolve it from there.

## Requirements

- Node.js `^26.0.0`
- `@typeix/resty` `^10.0.0`
- a store: in-process to start, Redis when you have one

## Install

```bash
npm i @typeix/resty-caching
```

Nothing else. There is **no Redis client dependency** — `ioredis` or the official `redis` client is
yours to install, and the package accepts anything shaped like a Redis client.

## The service

```ts
import {Injectable} from "@typeix/resty";
import {Cached, CacheDrop, CacheWrite} from "@typeix/resty-caching";

export interface User {
  id: string;
  name: string;
}

@Injectable()
export class UsersService {
  private reads = 0;

  /** serves from the cache; the handler runs on a miss only */
  @Cached("user", {key: ([id]) => id, tags: ([id]) => [`user:${id}`]})
  async find(id: string): Promise<User> {
    this.reads++;
    return {id, name: `user-${id}`};
  }

  /** stores the result, so the next read answers with what was saved */
  @CacheWrite("user", {key: ([user]) => user.id})
  async save(user: User): Promise<User> {
    return user;
  }

  /** evicts the entry, so the next read runs the handler again */
  @CacheDrop("user", {key: ([id]) => id})
  async remove(id: string): Promise<void> {
    // ...
  }
}
```

Three decorators, three responsibilities. `key` is what makes the entry findable later — see
[Keys and tags](keys-and-tags.md).

## The application

```ts
import {RootModule} from "@typeix/resty";
import {CachingConfiguration} from "@typeix/resty-caching";
import {UsersService} from "./users.service";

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

`stores` says where entries live, `policies` says what they cost. The `user` policy gives every
`@Cached("user")` a one minute TTL and remembers a `null` for ten seconds.

`@CachingConfiguration` belongs on **one** module — the root. It defines the configuration on the
decorated class and builds the hub from it during boot, so a second declaration is a second hub, not a
merge. To compose two declarations, merge them yourself with `mergeCachingConfiguration` and pass the
result to a single `@CachingConfiguration`. See [Configuration](configuration.md).

## On a controller

The decorators are method interceptors, so a controller method is cached the same way:

```ts
import {Controller, GET, PathParam} from "@typeix/resty";

@Controller({path: "/users"})
export class UserController {
  constructor(private readonly users: UsersService) {}

  @GET("<id>")
  @Cached("user", {key: ([id]) => id})
  async find(@PathParam("id") id: string): Promise<User> {
    return this.users.find(id);
  }
}
```

Note the order: the route decorator sits **above** the caching decorator, which is the resty convention.

Caching on both the controller and the service would cache twice, once per layer. Pick the layer that
owns the data.

## Seeing it work

Run the application and call the same route twice:

```bash
npm start
curl localhost:3000/users/42   # handler runs
curl localhost:3000/users/42   # served from the cache
```

To confirm it, read the counters off the hub:

```ts
import {CacheHub} from "@typeix/resty-caching";

const hub = injector.getSharedInjector().get(CacheHub);
console.log(hub.stats());   // {hits, misses, writes, drops, errors}
```

`hits` counts a served entry **and** a remembered `null`, because both spare the source of truth.
`errors` counts what `failOpen` swallowed, so a silently degraded cache stays visible.

## Going to Redis

Add a client and wrap it:

```bash
npm i ioredis
```

```ts
import {RedisCacheStore} from "@typeix/resty-caching";
import Redis from "ioredis";

@CachingConfiguration({
  stores: {
    primary: {store: new RedisCacheStore(new Redis(process.env.REDIS_URL))}
  },
  policies: {
    user: {ttl: 60}
  }
})
```

The `store` field takes a ready made store and **always** takes precedence. That is the only way to get
a Redis store: the package never opens a connection of its own, so it never installs a client and never
decides when to close one. Your client, your lifecycle.

!!! warning "`type: \"redis\"` is not usable"

    `CacheStoreDefinition` also declares `type`, `url`, `database`, `cluster` and `connectionTimeout`,
    and the configuration validator accepts `{type: "redis", url}`. Building the hub then **throws**
    `declared as redis without a client`, because `createStore` refuses to open a connection. Pass
    `{store: new RedisCacheStore(client)}` instead.

The two stores are held to identical semantics by a shared contract suite in the package's own tests, so
switching changes the lifetime of your entries and nothing else. See [Redis](redis.md).

## Next

- [Usage](usage.md) — the model, what a hit costs, the transports
- [Keys and tags](keys-and-tags.md) — naming an entry and a set
- [Invalidation](invalidation.md) — eviction by key, by tag and by policy
- [Configuration](configuration.md) — every option
- [Redis](redis.md) — the store and its key layout