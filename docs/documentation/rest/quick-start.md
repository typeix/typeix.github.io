---
template: main.html
title: Resty - Quick Start
description: >-
  Create a resty project with the Typeix CLI and boot a REST API: modules, controllers, providers and pipeServer.
---

# Resty
Build REST APIs with Typeix Resty. REST stands for Representational State Transfer, an architectural style for
designing networked applications introduced by Roy Fielding in his doctoral dissertation in 2000.

**Key characteristics of REST include:**

**Statelessness**:
In REST, each request from a client to a server must contain all the information needed to understand and process the
request. The server does not store any information about the client's state between requests.

**Client-Server Architecture**:
REST separates the concerns of the client and the server. The client is responsible for the user interface and user
experience, while the server is responsible for processing and storing data.

**Uniform Interface**:
RESTful APIs provide a standardized way for clients to interact with resources. This includes well-defined endpoints
(URIs), standard methods (GET, POST, PUT, DELETE), and consistent data formats (usually JSON or XML).

**Resource-Based**:
Resources are the core entities that a RESTful API deals with. Each resource is uniquely identified by a URI.

**Stateless Operations**:
RESTful APIs utilize standard HTTP methods (GET, POST, PUT, DELETE) to perform operations on resources. These methods
correspond to basic CRUD (Create, Read, Update, Delete) operations.

RESTful APIs have become the standard for building web services due to their simplicity, scalability, and compatibility
with the HTTP protocol.

## Requirements

- Node.js `^26.0.0`
- TypeScript 6 with `experimentalDecorators` and `emitDecoratorMetadata` enabled

## Quick Start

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
  server.listen(3000);
}

bootstrap();
```

Next, read [Controllers](controllers.md) to learn about routing, request injection, status codes and payloads.
