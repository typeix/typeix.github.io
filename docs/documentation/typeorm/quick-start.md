---
template: main.html
title: TypeORM quick start
description: >-
  Connect a typeix application to PostgreSQL with TypeORM in six steps: install, the DataSource factory
  provider, an entity, a repository, a controller and a transaction.
---
# TypeORM quick start

Six steps to a controller that reads and writes PostgreSQL through the injector. There is no adapter
package to install — TypeORM is wired in as ordinary providers.

## Requirements

- Node.js `^26.0.0`
- `@typeix/resty` `^10.0.0`
- `typeorm` and a database driver
- a database to talk to

## 1. Install

```bash
npm i typeorm pg
```

A local PostgreSQL for development:

```bash
docker run -p 5432:5432 --name typeorm-pg \
  -e POSTGRES_DB=typeix -e POSTGRES_PASSWORD=admin -e POSTGRES_USER=postgres \
  -d postgres
```

## 2. The connection options

```json
{
  "type": "postgres",
  "host": "localhost",
  "port": 5432,
  "username": "postgres",
  "password": "admin",
  "database": "typeix",
  "synchronize": false,
  "migrationsRun": true,
  "logging": true,
  "entities": ["dist/data-store/entity/**/*.js"],
  "migrations": ["dist/data-store/migration/**/*.js"]
}
```

The TypeORM CLI reads this file directly, which is why migrations never go through the injector.

## 3. The data source

```ts
import {CreateProvider, Injectable, Logger} from "@typeix/resty";
import {DataSource} from "typeorm";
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
    providers: [Logger]
  }) private dataSource: DataSource;

  getDataSource(): DataSource {
    return this.dataSource;
  }

  getRepository<T>(entity: any): any {
    return this.dataSource.manager.getRepository(entity);
  }
}
```

Two things to notice. The factory is **awaited**, so the connection exists before anything that
injects `DataSource` is constructed. And `providers: [Logger]` is what the factory receives as its
first argument — the list is positional.

## 4. The entity and the repository

```ts
import {Column, Entity, PrimaryGeneratedColumn} from "typeorm";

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
import {User} from "../entity/user.entity";
import {PgDataSource} from "../configs/pgdatasource.config";

@Injectable()
export class UserRepository {
  @Inject() private readonly dataSource: PgDataSource;

  findAll(): Promise<Array<User>> {
    return this.dataSource.getRepository(User).find();
  }

  save(user: User): Promise<User> {
    return this.dataSource.getRepository(User).save(user);
  }
}
```

## 5. The module and the controller

```ts
import {Module} from "@typeix/resty";

@Module({providers: [PgDataSource, UserRepository], controllers: []})
export class PgModule {}
```

```ts
import {Controller, Get, Inject} from "@typeix/resty";
import {UserRepository} from "../repository/user.repository";

@Controller({path: "/users"})
export class UserController {
  @Inject() private readonly users: UserRepository;

  @Get()
  list(): Promise<Array<User>> {
    return this.users.findAll();
  }
}
```

The `DataSource` belongs in `@RootModule({shared_providers})` when several feature modules share one
pool; listing it in a feature module gives that module its own.

## 6. Boot it

```ts
import {createServer} from "http";
import {RootModule, pipeServer} from "@typeix/resty";
import {PgModule} from "./data-store/pg.module";

@RootModule({shared_providers: [], controllers: [], imports: [PgModule]})
export class Application {}

async function bootstrap() {
  const server = createServer();
  await pipeServer(server, Application);
  server.listen(3000);
}

bootstrap();
```

```bash
curl http://localhost:3000/users
```

## A write in a transaction

Wrap the route in a transactional interceptor and the handler receives the transactional repository
without knowing about it:

```ts
@POST()
@Transactional(User)
create(@Inject() repository: Repository<User>): Promise<User> {
  return repository.save({firstName: "Igor", lastName: "Surname"});
}
```

See [Usage](usage.md#transactions) for the interceptor, and why it has to rethrow.

## Where to next

- [Usage](usage.md) — the factory provider, the scopes, transactions and logging
- [Relational databases](rdbms.md) — the full walkthrough, including subscribers and migrations
- [MongoDB](mongodb.md) — the same shape with a Mongo data source