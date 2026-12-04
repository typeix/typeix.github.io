---
template: main.html
title: Getting started
---

# Getting started

## Prerequisites

| | |
|---|---|
| Node.js | `^26.0.0` (LTS only) |
| TypeScript | 6.x |
| Compiler options | `experimentalDecorators` and `emitDecoratorMetadata` enabled |
| Module system | CommonJS output (`target: es2019`) |

Decorator metadata is what makes the framework work, so `emitDecoratorMetadata` is required, not optional.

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
