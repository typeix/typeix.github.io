---
template: main.html
title: Resty
description: >-
  The resty framework: controllers, REST decorators, interceptors, request injection and the async pipeServer bootstrap.
---
# Resty
Fast, unopinionated, minimalist REST framework for building efficient and scalable applications.
It uses modern TypeScript and combines elements of OOP, Functional Programming and Reactive Programming.

Resty has unique features:

* Dependency Injection
* Method Interceptors
* Modular Application Design
* Request Interceptors
* Typed Request Bodies (`@Body()`)
* Routing (Dynamic & Static)
* AWS Lambda Adapter
* Supports MVC Structure

## Requirements

| | |
|---|---|
| Node.js | `^26.0.0` (LTS only) |
| TypeScript | 6.x, with `experimentalDecorators` and `emitDecoratorMetadata` enabled; `strict` and `isolatedModules` recommended |
| Module system | `module: "Node16"` with `moduleResolution: "Node16"` and `target: "ES2023"` (CommonJS output on Node 26) |

Decorator metadata is what makes the framework work, so `emitDecoratorMetadata` is required, not optional. Since
Typeix 10 the framework packages build with the strict TypeScript 6 configuration (`strict`, `isolatedModules`,
`module: "Node16"`, `target: "ES2023"`, `useDefineForClassFields: false`) and declare type-only exports with
`export type` and type-only imports with `import type`. See [Upgrading to Typeix 10](../documentation/upgrading-to-10.md).

## Bootstrapping

`pipeServer` initialises the module graph, registers every route on the `Router` and stores the module injector on the
root module class under the `"@typeix:moduleInjector"` key, then seals that class. Feature packages read that key, so
they must run **after** `pipeServer` and reuse the same server:

```ts
import {createServer} from "http";
import {pipeServer} from "@typeix/resty";

async function bootstrap() {
  const server = createServer();
  await pipeServer(server, Application);

  await pipeWebSocket(server, Application);                       // @typeix/resty-ws
  await pipeGraphQL(server, Application, {path: "/graphql"});     // @typeix/resty-graphql
  await pipeSwagger(server, Application, {path: "/docs"});        // @typeix/resty-swagger

  server.listen(3000);
}

bootstrap();
```

Things worth knowing:

- **Calling `pipeServer` twice on one server does not merge applications.** Each call pipes its own `Router`, both
  listen to `request`, and the one that does not match answers 404 — so every request fails. Put all modules in one
  graph and use module `path` for versioning.
- **The root module class is sealed**, so `pipeServer` cannot be used to stash state on it. Feature packages keep their
  state in `WeakMap`s keyed by the class.
- **Route registration is logged at `debug` level**, not `info`. Use `level: "debug"` on the `Logger` to see one line
  per route.

### Server config

`pipeServer(server, Application, config?)` accepts a `ServerConfig`:

| Option | Purpose |
|---|---|
| `useSyncInjector` | build the module graph with `ModuleInjector.Sync` instead of the async injector |
| `mockProviders` | providers injected only into the test injector |
| `isMockServer` | marks the run as a fake server, used by `fakeHttpServer` |

The async injector is the default because it supports async factory and value providers.

## Usage
In example below you can find basic application server starter:
```ts
import {
  pipeServer, Controller, Inject, ResolvedRoute, IResolvedRoute,
  GET, POST, OnError, RootModule, Logger, Router,
  addRequestInterceptor, BodyAsBufferInterceptor
} from "@typeix/resty";
import {IncomingMessage, ServerResponse, createServer} from "http";
// resty supports http, https, http2

@Controller({
  path: "/",
  interceptors: [], // controller request interceptors executed in order
  providers: []  // providers created on each request
})
class HomeController {

  @Inject()
  private request: IncomingMessage;

  @Inject()
  private response: ServerResponse;

  @ResolvedRoute()
  private route: IResolvedRoute;

  @GET()
  actionGet() {
    return this.route.method.toUpperCase() + " ACTION";
  }

  @POST()
  @addRequestInterceptor(BodyAsBufferInterceptor)
  actionAjax(body: Buffer) {
    return JSON.stringify(body.toString());
  }

  // will match all routes on this controller
  @OnError("*")
  errorCase() {
    return "FIRE ERROR CASE";
  }

  @GET("redirect")
  actionRedirect() {
    this.response.setHeader("Location", "/mypage");
    this.response.writeHead(307);
    this.response.end();
  }
}

// DEFINE MODULE
@RootModule({
  imports: [], // import other modules, created at application bootstrap
  shared_providers: [
    {
      provide: Logger,
      useFactory: () => new Logger({ options: {level: "debug"}})
    },
    Router
  ],
  providers: [], // providers created at application bootstrap
  controllers: [HomeController] // define controllers
})
class ApplicationModule {}

// START SERVER
async function bootstrap() {
  const server = createServer();
  const injector = await pipeServer(server, ApplicationModule);
  server.on("error", e => console.error(e));
  server.listen(3000);
  return injector;
}

export default bootstrap();
```

## Controllers

A controller is a class with `@Controller({path, interceptors?, providers?})`. Its `path` is prefixed to every route it
declares.

- **A new controller instance is created per request** from a child injector that is destroyed on `response.finish`.
  That is what makes `@Inject() private request: IncomingMessage` legal, and it also means anything in
  `@Controller({providers: [...]})` is per request.
- **Handler arguments come from the injector**, not from parameter decorators. `getProviders` resolves them; a
  parameter decorated with `@Inject(TOKEN)` is injected, and the rest reflect their declared type.
- **The return value is written directly**: an object is `JSON.stringify`-ed, a `Buffer` or string is sent as is, and
  `undefined` ends the response with no body.

## Decorators

Resty re-exports everything from `@typeix/di`, `@typeix/modules`, `@typeix/metadata`, `@typeix/logger`,
`@typeix/router` and `@typeix/utils`, so a single import is usually enough.

| Decorator | Level | Purpose |
|---|---|---|
| `@Controller({path, interceptors?, providers?})` | class | declare a controller and its path prefix |
| `@RootModule({...})` | class | application root module |
| `@Module({...})` | class | feature module |
| `@GET(path?)` `@POST` `@PUT` `@DELETE` `@PATCH` `@HEAD` `@OPTIONS` `@TRACE` `@CONNECT` | method | REST route, `path` may be a string or a `RegExp` |
| `@OnError(path?)` | method | error handler for the controller, `"*"` matches all routes |
| `@PathParam(name)` | parameter | inject the named route parameter |
| `@Body(options?)` | parameter | inject the decoded request payload — see [Request body](#request-body) |
| `@ResolvedRoute()` | property/parameter | inject the resolved route |
| `@Inject(token?)` | property/parameter | inject a provider |
| `@Injectable()` | class | register a class as a provider |
| `@AfterConstruct()` | method | run immediately after the instance is created |
| `@CreateProvider()` | property | create a fresh provider at the injection point, ignoring the parent |
| `@AsyncInterceptor()` | method | intercept an async method call |
| `@Produces(contentType)` | method | declare the response content type |
| `@addRequestInterceptor(Class, args?)` | method | request interceptor for one route, executed in order |

Route paths support `<param>` and `<param:(regex)>`:

```ts
@GET("/users/<id:(\\d+)>")   // only digits
@GET("/files/<name>")        // any single segment
@GET("*")                    // catch-all
```

## Request body

A handler returns a plain object and the router serialises it. `@Body()` is the counterpart on the way
in — the parameter arrives already decoded, so the signature says what the endpoint accepts:

```ts
import {Body, Controller, POST} from "@typeix/resty";

class CreateOrderDto {
  id: string;
  total: number;
  currency = "EUR";          // survives when the payload omits it
}

@Controller({path: "/orders"})
export class OrdersController {
  @Inject() orders: OrderService;

  @POST()
  create(@Body() order: CreateOrderDto) {
    return this.orders.create(order);
  }
}
```

`order` is an **instance** of `CreateOrderDto`, so `instanceof` holds and a class default the payload
did not carry is still there. A TypeScript interface erases to `Object` at runtime, so name the type
when the parameter is an interface or `any`:

```ts
@POST()
create(@Body({type: CreateOrderDto}) order: CreateOrderDto) {}
```

| Option | Effect |
|---|---|
| `type` | what to build, for an interface or `any` parameter; `[Dto]` for a list |
| `transform` | `(raw: Buffer, contentType: string) => any`; wins over `type`, a throw becomes a 400 |
| `validate` | `(value) => void`; a throw becomes a 400 |
| `required` | an empty body is a 400 instead of `undefined` |
| `raw` | deliver the bytes untouched instead of parsing |
| `contentType` | accepted types; anything else is a 415. Unset accepts any type, decoding JSON as JSON and the rest as a string |
| `limit` | maximum bytes; a 400 above it |

```ts
@POST("/import")
import(@Body({raw: true, limit: 5_000_000}) csv: Buffer) {}

@POST("/orders/bulk")
createMany(@Body({type: [CreateOrderDto]}) orders: CreateOrderDto[]) {}
```

Failures carry a real status: a malformed payload answers **400** and a rejected content type answers
**415**, not a 404.

`@Body()` is not tied to a verb — `POST`, `PUT`, `PATCH` and `DELETE` all reach the handler with the
decoded value. A `DELETE` body is legal but unusual: it has no defined semantics and a proxy may strip
it, so reserve it for payloads you control end to end.

It maps the **top level only**; use `transform` for a nested or non-JSON format.

A parameter **without** `@Body()` is looked up as an injector token rather than bound to the request:
`create(body: any)` fails with `No provider Object`, and a DTO that happens to be a registered provider
silently receives an empty instance. The decorator is required, never inferred.

The body is read immediately before the handler, so an interceptor that refuses a request never buffers
or parses it. `@typeix/resty-swagger` reads the same declaration and documents the request body without
an `@ApiBody` — see [Body from `@Body()`](resty-swagger.md#body-from-body).

Full reference: [Request body](../documentation/rest/request-body.md).

## Interceptors

A request interceptor runs before the handler and may transform the body:

```ts
@POST()
@addRequestInterceptor(BodyAsBufferInterceptor)
action(body: Buffer) {
  return body.toString();
}
```

`BodyAsBufferInterceptor` is exported by resty. Method interceptors come from `@typeix/di` (`@AsyncInterceptor()` plus
`createMethodInterceptor` / `createInterceptors` for programmatic use). See [Interceptors](../documentation/rest/interceptors.md)
for both patterns.

## Telemetry

resty carries a dependency-free telemetry contract: publish a provider under the `TELEMETRY` token on
the shared injector and every instrumented package starts spans through `runInTelemetrySpan`. The HTTP
server span (`HTTP <METHOD> <path>`) is opened before routing by a typeix-internal global middleware,
so unmatched routes and `OPTIONS` preflights are covered too; application code cannot register global
middleware of its own.

```ts
export const TELEMETRY = "@typeix:telemetry";
export const ROUTE_INFO = "@typeix:routeInfo";
export const runInTelemetrySpan = ...;
```

`getTelemetry(injector)`, `getRouteInfo(injector)`, `currentTelemetry()` and
`currentTelemetryContext()` read the contract, and `@typeix/resty-observe` supplies the OpenTelemetry
adapter plus `@TracedRequest` and `@TracedMethod`. See [Observe](../documentation/observe/usage.md) and
[Spans](../documentation/observe/spans.md).

## Ecosystem

| Package | Adds |
|---|---|
| [`@typeix/resty-ws`](resty-ws.md) | websocket controllers on the same injector |
| [`@typeix/resty-socket-io`](resty-socket-io.md) | Socket.IO adapter |
| [`@typeix/resty-stomp`](../documentation/stomp/usage.md) | STOMP 1.2 transport, in process or relayed to a broker |
| [`@typeix/resty-swagger`](resty-swagger.md) | OpenAPI document and docs UI |
| [`@typeix/resty-graphql`](resty-graphql.md) | GraphQL endpoint |
| [`@typeix/resty-security`](resty-security.md) | identity and access rules as one guard chain |
| [`@typeix/resty-grpc`](resty-grpc.md) | gRPC services from a `.proto` |
| [`@typeix/resty-kafka`](resty-kafka.md) | Kafka consumers and a producer |
| [`@typeix/resty-bullmq`](resty-bullmq.md) | BullMQ queue controllers and a producer |
| [`@typeix/resty-caching`](resty-caching.md) | declarative caching as method interceptors |
| [`@typeix/resty-ai`](resty-ai.md) | AI endpoints on the Vercel AI SDK |
| [`@typeix/resty-observe`](resty-observe.md) | OpenTelemetry adapter and span decorators |
| [`@typeix/resty-aws-lambda`](resty/aws-lambda-integration.md) | Lambda handler |
