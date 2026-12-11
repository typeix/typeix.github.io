---
template: main.html
title: TypeORM usage
description: >-
  Using TypeORM with typeix: a DataSource as a factory provider, entities and repositories as
  services, a transactional interceptor, and why there is no adapter package.
---
# TypeORM usage

There is **no `@typeix/typeorm` package**, and there will not be one. TypeORM is integrated the way any
library is integrated into a typeix application: a `DataSource` is an ordinary provider, an entity
repository is an ordinary service, and a transaction is an ordinary request interceptor.

That is the whole integration. Nothing in the framework knows the word "typeorm", which is also why it
works the same way for [MongoDB](mongodb.md) and for any other data source.

```ts
import {Inject, Injectable} from "@typeix/resty";
import {Repository} from "typeorm";

@Injectable()
export class UserRepository {
  constructor(@Inject(Repository) private readonly repository: Repository<User>) {}

  async find(id: string): Promise<User | null> {
    return this.repository.findOne({where: {id}});
  }
}
```

## Wiring

The `DataSource` is built by a **factory provider**, which is the piece that makes TypeORM fit the
injector: the connection is asynchronous, and a factory provider is awaited before anything that
depends on it is constructed.

```ts
import {CreateProvider, Inject, Injectable, Logger} from "@typeix/resty";
import {DataSource, EntityManager, Repository, EntityTarget} from "typeorm";
import {PgDataSourceLogger} from "./pg.logger.config";
import {pgConfig} from "./pg.config";

@Injectable()
export class PgDataSource {
  @CreateProvider({
    provide: DataSource,
    useFactory: async (logger: Logger) => new DataSource({
      ...pgConfig,
      name: "default",
      logging: process.env.NODE_ENV !== "prod",
      logger
    }).initialize(),
    providers: [PgDataSourceLogger, Injector]
  }) private dataSource: DataSource;

  getDataSource(): DataSource {
    return this.dataSource;
  }

  getEntityManager(): EntityManager {
    return this.dataSource.manager;
  }

  getRepository<T>(entity: EntityTarget<T>): Repository<T> {
    return this.dataSource.manager.getRepository(entity);
  }
}
```

| part | what it does |
|---|---|
| `provide: DataSource` | the token everything else injects |
| `useFactory` | builds and **initialises** the connection; it is awaited |
| `providers` | the factory's dependencies, resolved before it runs |

!!! warning "The factory arguments are positional"

    `useFactory` receives the `providers` array **in order**: `providers: [PgDataSourceLogger, Injector]`
    means the first parameter is the logger and the second is the injector. Reorder the array and every
    argument shifts — the types will not save you, because a `Logger` and an `Injector` are both
    objects.

The wrapper class is optional. What it buys is a place to put `getRepository`, an EntityManager accessor
and the connection's own lifecycle, instead of injecting `DataSource` and reaching through it.

## The module

```ts
import {Module} from "@typeix/resty";
import {User} from "../entity/user.entity";
import {PgDataSource} from "./configs/pgdatasource.config";

@Module({
  providers: [PgDataSource, User],
  controllers: []
})
export class PgModule {}
```

Import it from the root module, or from a feature module that owns the data:

```ts
@RootModule({shared_providers: [], controllers: [], imports: [PgModule]})
export class Application {}
```

Where the module lives decides the **scope**, and that is the decision worth making deliberately:

| declared in | lifetime | use it for |
|---|---|---|
| `@RootModule({shared_providers})` | one for the process | the `DataSource` — a pool is meant to be shared |
| a feature `@Module({providers})` | one per module injector | a repository or a service over it |
| `@Controller({providers})` | per request | never the `DataSource`; a repository only if a request must own it |

A `DataSource` in `shared_providers` is the usual shape: connections are expensive, and a pool that is
rebuilt per request is a pool that is never warm.

## Entities and repositories

An entity is a class TypeORM maps to a table; a repository is the service that queries it. Both are
ordinary typeix providers:

```ts
import {Entity, Column, PrimaryGeneratedColumn} from "typeorm";

@Entity()
export class User {
  @PrimaryGeneratedColumn()
  id: string;

  @Column()
  firstName: string;

  @Column()
  lastName: string;
}
```

```ts
import {Inject, Injectable} from "@typeix/resty";
import {Repository} from "typeorm";
import {User} from "../entity/user.entity";

@Injectable()
export class UserRepository {
  @Inject() private readonly dataSource: PgDataSource;

  async findAll(): Promise<Array<User>> {
    return this.dataSource.getRepository(User).find();
  }
}
```

The repository pattern is a convention, not a framework feature — you may inject `EntityManager` and
write queries directly, and both work because both resolve from the same module injector.

## Transactions

A transaction is a **request interceptor**. It opens a query runner, starts a transaction, publishes the
transactional repository on the request injector, runs the handler, and commits or rolls back:

```ts
import {
  addRequestInterceptor, Inject, Injectable, Injector,
  InterceptedRequest, RequestInterceptor
} from "@typeix/resty";
import {Repository} from "typeorm";

@Injectable()
class TransactionalInterceptor implements RequestInterceptor {
  @Inject() injector: Injector;
  @Inject() config: PgDataSource;

  async invoke(request: InterceptedRequest): Promise<any> {
    const queryRunner = this.config.getDataSource().createQueryRunner();
    await queryRunner.connect();
    await queryRunner.startTransaction("READ COMMITTED");
    try {
      const repository = await queryRunner.manager.getRepository(request.args.type);
      this.injector.set(Repository, repository);
      await request.handler();
      await queryRunner.commitTransaction();
    } catch (error) {
      await queryRunner.rollbackTransaction();
      throw error;
    } finally {
      await queryRunner.release();
    }
  }
}

export function Transactional<T>(type: T) {
  return addRequestInterceptor(TransactionalInterceptor, {type});
}
```

```ts
@Controller({path: "/"})
export class AppController {
  @POST("users")
  @Transactional(User)
  createUser(@Inject() repository: Repository<User>) {
    return repository.save({firstName: "Igor", lastName: "Surname"});
  }
}
```

The handler injects `Repository` and gets the **transactional** one, because the interceptor published
it on the request injector under that token. Everything inside the request therefore runs in the
transaction without knowing it.

!!! warning "Rethrow, or the client is told the work succeeded"

    The version above rethrows after rolling back. An interceptor that catches, rolls back and returns
    `undefined` does **not** produce an error: `request.handler()` already ran the handler and cached
    its result, so the chain finishes with that cached value and the client gets a 200 — for rows the
    rollback just discarded. Rethrowing is what turns a failed unit of work into a failed request.

Three details that decide whether this works:

- **The interceptor must run before the handler**, which `addRequestInterceptor` guarantees by
  registering it as a method interceptor.
- **`this.injector.set(Repository, repository)` publishes on the request injector**, so the handler's
  parameter resolves to the transactional repository rather than the pooled one.
- **`release()` in `finally`**, or a failed transaction leaks a connection from the pool.

## Logging

TypeORM's logger is an interface, so it can be an injectable and route every query through the
framework's `Logger`:

```ts
import {Inject, Injectable, Logger} from "@typeix/resty";
import {Logger as TypeOrmLogger} from "typeorm";

@Injectable()
export class PgDataSourceLogger implements TypeOrmLogger {
  @Inject() private readonly logger: Logger;

  logQuery(query: string): void {
    this.logger.info(`Query: ${query}`);
  }

  logQueryError(error: string | Error, query: string): void {
    this.logger.error(error);
  }
}
```

That is why `PgDataSourceLogger` is in the factory's `providers` array: the logger has to be resolved
by the injector *before* the connection is built, so TypeORM's queries are logged by typeix's logger
rather than by `console`.

`logging: true` in the connection options turns the levels on; `maxQueryExecutionTime` logs the queries
that take too long.

## Migrations

Migrations are a **build-time** concern and do not go through the injector at all — the TypeORM CLI
reads `ormconfig.json` directly:

```json
{
  "scripts": {
    "migration:run": "typeorm -f src/ormconfig.json migration:run",
    "migration:create": "typeorm -f src/ormconfig.json migration:create -n"
  }
}
```

`migrationsRun: true` in the connection options runs the pending ones when the `DataSource` is
initialised, which is what the factory above does — so an application that boots against a fresh
database migrates itself. Keep `synchronize: false` outside a prototype: it drops and alters columns to
match the entities, which is not something a migration can undo.

## What it decides for you

| decision | default | change it with |
|---|---|---|
| who owns the connection | the module that declares the factory provider | where you list it, see the scope table |
| when it connects | at boot, awaited by the factory | `migrationsRun`, or a lazy getter |
| which repository a handler gets | the pooled one | a transactional interceptor publishing `Repository` |
| how queries are logged | TypeORM's own | an injectable implementing `TypeOrmLogger` |
| schema changes | `synchronize: false` | migrations, or `synchronize` in development |

## Next

- [Quick start](quick-start.md) — the first connection, step by step
- [Relational databases](rdbms.md) — the full PostgreSQL walkthrough, entities, repositories, subscribers, migrations
- [MongoDB](mongodb.md) — the same shape with a Mongo data source
- [Providers](../rest/providers.md) — scopes and injection points
- [Interceptors](../rest/interceptors.md) — the request interceptor the transaction uses
- [Fundamentals](../fundamentals/providers-and-scopes.md) — what a scope decides