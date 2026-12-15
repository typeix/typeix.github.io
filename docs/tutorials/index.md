---
template: main.html
title: Tutorials
description: >-
  Deep dives into fourteen complete Typeix applications: REST with TypeORM and Postgres or MongoDB,
  code-first GraphQL, OpenAPI documentation, server-side rendering with file uploads, WebSocket,
  Socket.IO, STOMP or gRPC controllers, a Kafka consumer, a security chain, a full chat application,
  a secured AI agent whose tools carry their own authorization, and OpenTelemetry tracing over every
  route with the recorded spans readable over HTTP.
---

# Tutorials

The [documentation](../documentation/getting-started.md) explains the framework piece by piece.
These tutorials do the opposite: each page takes one complete, runnable application from
[resty-starters](https://github.com/typeix/resty-starters) and explains how the concepts fit
together in it — the module graph, where dependency injection happens, how a request travels
through the stack, and why the code is written the way it is.

Every starter is deliberately small. There is no generated CRUD layer and no hidden abstraction:
you can read the whole application in a few minutes, then extend it.

## The fourteen starters

| Starter | Surface | Concepts covered |
|---|---|---|
| [REST API on Postgres](api-typeorm-sql.md) | REST + OpenAPI | Modules with exports, async providers, TypeORM `DataSource` lifecycle, a transactional request interceptor, migrations |
| [REST API on MongoDB](api-typeorm-mongo.md) | REST + OpenAPI | `MongoRepository`, `ObjectId` as an identifier, documenting a type that has no JSON Schema equivalent |
| [Code-first GraphQL](ts-graphql.md) | REST + GraphQL + OpenAPI | Schema from decorators, resolvers as providers, arguments, field resolvers, method interceptors on resolvers |
| [GraphQL over TypeORM](graphql-typeorm-sql.md) | GraphQL + REST + OpenAPI | One class as TypeORM entity *and* GraphQL object type, resolvers inside a feature module, database-free schema tests |
| [Server-rendered app with uploads](web-app-file-upload.md) | HTML + multipart | Handlebar rendering, streaming file upload, custom route rules, response caching, controller-level error handling |
| [WebSockets](websockets.md) | HTTP + WebSocket | `@WebSocketController`, subscriptions, socket injection |
| [Socket.IO](webapp-socket-io.md) | HTTP + Socket.IO | `@SocketIOController`, event subscriptions, middleware hooks |
| [Securing a REST API](api-resty-security.md) | REST + OpenAPI | One rule list over every route, JWT and Basic login, custom checkers, tenant isolation, `@Guard` / `@GuardResult`, request-scoped identity |
| [Chat system](chat-system.md) | REST + HTML + STOMP | One policy gate behind three transports, per-connection socket controllers, store-then-publish ordering, broker relay, sixteen ES modules |
| [REST and gRPC](grpc-resty.md) | REST + gRPC + OpenAPI | Two protocols on one module graph, a service shared by both, proto-driven boot validation, health and reflection |
| [REST and Kafka](kafka-resty.md) | REST + Kafka | A producer and a consumer in one process, one worker per partition assignment, at-least-once delivery and the dead-letter topic |
| [A secured AI agent](resty-ai.md) | REST + AI + OpenAPI | Streaming and buffered model calls, tools with a zod schema, authorization **inside** a tool, a grant plus an argument check, human approval, a middleware ceiling |
| [A cached catalogue](api-caching.md) | REST + OpenAPI | `@Cached` / `@CacheWrite` / `@CacheDrop` as method interceptors, three policies over two stores, negative caching, a conditional key, tag and generation invalidation |
| [Traced orders](api-observe.md) | REST + OpenAPI + OTel | `@ObserveConfiguration` as the whole wire-up, `@TracedRequest` and `@TracedMethod` nesting into one trace, attributes before versus after the body, and the recorded spans readable over HTTP |

## Common anatomy

All fourteen share one bootstrapping shape, which is the single most important pattern to internalise:

```ts
import {pipeServer} from "@typeix/resty";
import {createServer} from "http";

async function bootstrap() {
  const server = createServer();
  await pipeServer(server, AppModule);   // 1. builds the injector, registers routes
  await pipeGraphQL(server, AppModule);  // 2. optional: attach more protocols
  await pipeStomp(server, AppModule);    //    to the same module graph
  await pipeSwagger(server, AppModule);
  server.listen(8080);
}
```

1. `pipeServer` resolves the module graph, instantiates providers, attaches the router and
   registers every route a controller declares. It stores the module injector on the root module
   class.
2. `pipeGraphQL`, `pipeStomp`, `pipeSwagger` and `pipeWebSocket` read that stored injector. They must
   therefore run **after** `pipeServer`, and they reuse the same providers rather than constructing a
   second application.

That ordering is the reason a GraphQL resolver and a REST controller can share the same
`UserService` instance, and why the OpenAPI document is generated from the routes the router
actually registered.

!!! note "Decorators are metadata"

    The decorators in these starters (`@Controller`, `@RootModule`, `@Query`, `@ApiProperty`, …)
    only write metadata. Nothing is registered or executed until `pipeServer` scans it. That is
    what makes build-time tools possible: the GraphQL and OpenAPI pages can build a schema or a
    document from a module class without opening a socket.

## Running a starter

```shell
git clone https://github.com/typeix/resty-starters
cd resty-starters
docker compose up -d --wait      # postgres, mongo, activemq, kafka and redis, already configured
cd api-typeorm-sql
npm install
npm run start                    # or: npm run start:dev
```

The repository ships a `docker-compose.yml` at its root that starts every service the starters
need, with the credentials already committed in each `src/ormconfig.json`:

| Service | Image | Credentials | Used by |
|---|---|---|---|
| `postgres` | `postgres:16-alpine` | `postgres` / `admin`, database `typeix` | `api-typeorm-sql`, `graphql-typeorm-sql`, `chat-system` |
| `mongo` | `mongo:7` | no auth, database `typeix` | `api-typeorm-mongo`, `resty-ai` |
| `activemq` | `apache/activemq-artemis:2.44.0` | `artemis` / `artemis`, console on 8161 | `chat-system` (STOMP relay on 61613) |
| `kafka` | `apache/kafka:4.1.0` | none, plain text on 9092 | `kafka-resty` (the `orders.created` topic and listener) |
| `redis` | `redis:7-alpine` | no auth, database 0 | `api-caching` (the `listing` policy) |

```shell
docker compose up -d postgres    # only what the starter you run needs
docker compose up -d mongo
docker compose up -d redis
docker compose down              # keep volumes
docker compose down -v           # drop the schema and start clean
```

Seven starters talk to a service. Five need one: `api-typeorm-sql` and `graphql-typeorm-sql` (Postgres),
`api-typeorm-mongo` (Mongo), `chat-system` (Postgres plus ActiveMQ Artemis) and `kafka-resty` (Kafka). Two
**degrade** without it: `api-caching` boots and serves on the in-process store when no Redis is listening,
and `resty-ai` treats Mongo as optional, warning and serving every endpoint when no database is up. The
remaining seven need no external service:

```shell
cd resty-starters/ts-graphql && npm install && npm run start
```

!!! note "Both Postgres starters share one database"

    `api-typeorm-sql` and `graphql-typeorm-sql` ship the same migration and both target the `typeix`
    database. The migration is recorded once in the `migrations` table, so the second application
    sees it as applied and both starters read the same rows — convenient when comparing the REST and
    GraphQL implementations against identical data.

| Script | Effect |
|---|---|
| `npm run start` | `typeix start`, compiles and runs from source |
| `npm run start:dev` | `typeix start --watch \| npx pino-pretty` |
| `npm run start:debug` | `typeix start --debug --watch \| npx pino-pretty` |
| `npm run build` | `typeix build`, emits `dist/` |
| `npm run start:prod` | `node dist/bootstrap.js` |
| `npm test` | Jest, unit and in-process integration tests (`testMatch` under `src/`) |
| `npm run test:e2e` | Jest with `test/jest-e2e.json` (`.e2e-spec.ts`) |
| `npm run lint` | ESLint over the starter sources |

The starters pin `@typeix/*` at `10.2.0` (see each `package.json`) and require Node `^26.0.0`; each
`tsconfig.json` enables `experimentalDecorators` and `emitDecoratorMetadata`, which every decorator in this
section depends on.

## How the starters are tested

Two patterns appear throughout, and both are worth copying:

**In-process HTTP tests.** The simple REST starters use `fakeHttpServer`, which pipes the application
with `isMockServer: true` and gives typed helpers, so a test exercises the real router, the real
injector and the real interceptors without binding a port:

```ts
const app = await fakeHttpServer(AppModule);
const response = await app.GET("/");
expect(response.getStatusCode()).toEqual(200);
```

**Real listeners where a socket is required.** Transports need a real server: the GraphQL integration
tests (`ts-graphql`, and the gRPC, Kafka, STOMP, caching, AI and observe starters) bind port `0` on an
`http.createServer()` listener and drive it with real HTTP requests or a real protocol client, because
`pipeGraphQL`, `pipeGrpc`, `pipeKafka`, `pipeStomp` and the WebSocket upgrade path need a listening
server. The WebSocket/Socket.IO starters check the HTTP surface through `fakeHttpServer` and the socket
behaviour against a real listener or client. A throwaway port `0` avoids fixed ports in CI.

**Build-time artefacts.** The OpenAPI and GraphQL starters assert the *generated* artefact
(`SwaggerModule.createDocument(...)`, `GraphQLModule.printSchema(...)`) instead of scraping HTTP
responses. A schema regression is then caught by a fast unit test with no server and no database.

## Where to start

* New to the framework: [REST API on Postgres](api-typeorm-sql.md) covers modules, providers,
  controllers, interceptors and tests in one application.
* Serving GraphQL: [Code-first GraphQL](ts-graphql.md) builds a schema from decorators and runs it
  beside REST on one module graph.
* Building something user-facing: [Server-rendered app with uploads](web-app-file-upload.md) shows
  the parts of the framework that are not JSON APIs.
* Building something authenticated: [Securing a REST API](api-resty-security.md) puts every security feature
  behind a real route — one rule list, JWT and Basic login, tenant isolation and method guards.
