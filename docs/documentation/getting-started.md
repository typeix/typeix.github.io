---
template: main.html
title: Getting started
description: >-
  Install the Typeix CLI, scaffold a TypeScript or JavaScript project and boot a resty application with pipeServer.
---

# Getting started

Typeix is a progressive Node.js framework for building server-side applications with TypeScript, or with JavaScript
through Babel. An application is a graph of **modules**: each module declares the **controllers** that answer HTTP
requests and the **providers** they depend on. Decorators attach that metadata, the injector builds the graph at boot,
and `pipeServer` exposes it over HTTP.

The framework is split into small packages, so you can take the whole stack or a single layer of it. `@typeix/utils`,
`@typeix/metadata`, `@typeix/di` and `@typeix/router` have no dependency on the web framework and work in any project;
the `@typeix/resty-*` packages add GraphQL, OpenAPI, security, WebSockets, STOMP, gRPC, Kafka, AI and Lambda on
top of resty.

This page scaffolds a project with the CLI, explains the files it generates, and shows the code that boots a server
answering a single route. If you would rather add Typeix to an existing project, skip to [Bootstrap](#bootstrap) and
install `@typeix/resty` directly.

## Prerequisites

| | |
|---|---|
| Node.js | `^26.0.0` (LTS only) |
| TypeScript | 6.x |
| Compiler options | `experimentalDecorators` and `emitDecoratorMetadata` enabled; `strict` and `isolatedModules` recommended |
| Module system | `module: "Node16"` with `moduleResolution: "Node16"` and `target: "ES2023"` (CommonJS output on Node 26) |

Decorator metadata is what makes the framework work, so `emitDecoratorMetadata` is required, not optional. Since
Typeix 10 the framework packages are built with the strict TypeScript 6 configuration: `strict: true`,
`isolatedModules: true`, `module: "Node16"` with `moduleResolution: "Node16"`, `target: "ES2023"`, `tslib` for the
emitted helpers and `useDefineForClassFields: false` so class-field overrides keep their runtime semantics.
Type-only exports are declared with `export type` and type-only imports with `import type`, so a consumer build with
`isolatedModules` enabled stays compatible. See [Upgrading to Typeix 10](upgrading-to-10.md).

## Description

Typeix supports both TypeScript and JavaScript development with the Babel compiler.

## TypeScript

```shell
$ npm i -g @typeix/cli
$ typeix new project-name
$ cd project-name
$ typeix start --watch
```

The project directory will be created, node modules and a few other boilerplate
files will be installed, and a src/ directory will be created and populated with several core files.

```text
src
 L app.controller.spec.ts
 L app.controller.ts
 L app.module.ts
 L app.service.ts
 L bootstrap.ts
```

| File                     | Description                             |
| :--                      | --:                                     |
|`app.controller.spec.ts`  | The unit tests for the controller.      |
|`app.controller.ts`       | A basic controller with a single route. |
|`app.module.ts`           | The root module of the application.     |
|`app.service.ts`          | A basic service with a single method.   |
|`bootstrap.ts`            | Application Server Config File          |

## Bootstrap

`pipeServer` is asynchronous: it builds the module graph, registers the routes and stores the module injector on the
root module. Feature packages run after it and reuse the same server.

```ts
import {createServer} from "http";
import {pipeServer, Controller, GET, RootModule} from "@typeix/resty";

@Controller({path: "/"})
class AppController {
  @GET()
  index() {
    return {message: "Hello, Typeix!"};
  }
}

@RootModule({shared_providers: [], controllers: [AppController]})
class ApplicationModule {}

async function bootstrap() {
  const server = createServer();
  await pipeServer(server, ApplicationModule);

  // optional feature packages, in this order:
  // await pipeWebSocket(server, ApplicationModule);      // @typeix/resty-ws
  // await pipeGraphQL(server, ApplicationModule);        // @typeix/resty-graphql
  // await pipeSwagger(server, ApplicationModule);        // @typeix/resty-swagger
  // const kafka = await pipeKafka(ApplicationModule);    // @typeix/resty-kafka, needs no server
  // await pipeAI(server, ApplicationModule);             // @typeix/resty-ai

  server.listen(3000);
}

bootstrap();
```

Calling `pipeServer` twice on one server does not merge applications; each call pipes its own router and the one that
does not match ends the response with a 404. Keep every module in one graph and use module `path` for versioning.

## JavaScript

Babel 7.0.0 introduced a decorators `@babel/plugin-proposal-decorators` plugin for JavaScript.
Typeix is fully compatible with developing applications in JavaScript with the Babel compiler.

```shell
$ typeix new project-name -l js
$ cd project-name
$ npm run start:dev
```

The project directory will be created, and in src you can find boilerplate JavaScript files.

```text
src
 L app.controller.spec.js
 L app.controller.js
 L app.module.js
 L app.service.js
 L bootstrap.js
```

All decorators which are possible to use in TypeScript can be used the same way in JavaScript.
All Typeix packages are compatible with JavaScript development:
Resty, Dependency Injection, Metadata, Router, Logger and Resty Lambda.

| File                     | Description                             |
| :--                      | --:                                     |
|`app.controller.spec.js`  | The unit tests for the controller.      |
|`app.controller.js`       | A basic controller with a single route. |
|`app.module.js`           | The root module of the application.     |
|`app.service.js`          | A basic service with a single method.   |
|`bootstrap.js`            | Application Server Config File          |
