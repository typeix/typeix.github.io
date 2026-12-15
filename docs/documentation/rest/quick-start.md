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
- `module: "nodenext"`, `moduleResolution: "nodenext"`, `target: "ES2023"`, `strict` and `isolatedModules` enabled (the Typeix 10 build configuration)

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

## Accepting a payload

A handler returns an object and the router serialises it; `@Body()` is the same idea on the way in.
Add a `POST` route and the parameter arrives already decoded:

```ts
import {Body, Controller, POST, pipeServer, RootModule} from "@typeix/resty";

class CreateGreetingDto {
  message: string;
  language = "en";
}

@Controller({path: "/"})
class AppController {
  @POST("/greetings")
  create(@Body() greeting: CreateGreetingDto) {
    /** `greeting` is a CreateGreetingDto, and `language` defaults to "en" when omitted */
    return greeting;
  }
}
```

```shell
$ curl -X POST localhost:3000/greetings -H 'content-type: application/json' -d '{"message":"hi"}'
{"language":"en","message":"hi"}
```

The payload key is second because the class default is assigned by the constructor before the payload is
copied onto the instance. JSON object order carries no meaning, but the line above is the literal output.

A malformed payload answers **400** and a rejected content type **415**. The decorator is required —
a parameter without it is looked up as an injector token. See
[Request body](request-body.md) for `type`, `transform`, `validate`, `limit` and lists.

Next, read [Controllers](controllers.md) to learn about routing, request injection, status codes and payloads.
