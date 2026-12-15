---
template: main.html
title: Typeix Benchmarks
hide:
  - toc
description: >-
  Typeix benchmark results against Express, Fastify and NestJS on Node 26, plus the exact source code each framework ran.
---

# Benchmarks

I am not a fan of micro benchmarks, because real applications can be optimised on many layers. Every implementation
below answers `GET /` returning `{"hello":"world"}` — the two `* + security/swagger` variants also register 14
operations across 8 routes with guards and Swagger annotations, so their numbers include that extra setup and guard
overhead while the measured request is still `GET /`. The numbers describe routing, security checking and serialization
overhead, not the cost of your database, your templates or your business logic. Use them as an upper bound on framework
overhead and as a starting point, then measure your own workload.

Both the code and the numbers on this page are generated from the
[benchmarks repository](https://github.com/typeix/benchmarks), so what you read is what ran.

## Results — 2026, Node 26

All implementations are **clustered across the available CPUs**, so throughput is per container, not per core.

* __Machine:__ Apple M4 Max, 16 cores, 128 GB
* __Container:__ `node:26`, 4 vCPU, 4 GB RAM, linux/x64
* __Method:__ `autocannon -c 100 -d 40 -p 10 localhost:3000` — two rounds per implementation, one to warm up and one to
  measure. The second round is what is reported.

|                          | Version     | Router | Requests/s | Latency | Throughput/MB |
| :--                      | :--         | :--:   | --:        | --:     | --:           |
| `@typeix/router`                                  | ^10.0.0     | ✓      |     341958 | 2.36    |         47.87 |
| `@typeix/resty`                                   | ^10.0.0     | ✓      |     337773 | 2.33    |         47.29 |
| `@typeix/resty` + security/swagger                | ^10.0.0     | ✓      |     332896 | 2.35    |         46.61 |
| `express`                                         | ^5.3.0      | ✓      |     309549 | 2.62    |         57.88 |
| `fastify`                                         | ^5.12.9     | ✓      |     303251 | 2.84    |         57.01 |
| `@nestjs/platform-fastify`                        | ^12.7.0     | ✓      |     296126 | 2.80    |         55.67 |
| `@nestjs/platform-express`                        | ^12.7.0     | ✓      |     199949 | 4.49    |         50.39 |
| `@nestjs/platform-express` + passport-jwt/swagger | ^12.7.0     | ✓      |     192560 | 4.69    |         48.52 |

:fontawesome-brands-github: Source, harness and raw results: [typeix/benchmarks](https://github.com/typeix/benchmarks).
Each row comes from the matching file in `results/`; the first column is the module the harness forked.

## What is measured

The measured workload is deliberately trivial: one route, one small JSON object, no templating, no I/O. That isolates
the framework's own cost — route matching, dependency resolution, serialization — and keeps the comparison
like-for-like across eight very different designs. The two secured variants additionally register 14 operations across
8 routes with security guards and Swagger annotations, measuring the cost of carrying those layers.

Every implementation is wrapped in the same cluster helper, so all eight use every CPU in the container:

```ts title="src/cluster.ts"
import {availableParallelism} from "node:os";
import cluster from "node:cluster";

const numCPUs = availableParallelism();

export function clusterNode(callback: () => void, enabled: boolean = true): void {
  if (cluster.isPrimary && enabled) {
    console.log(`Primary ${process.pid} is running`);
    for (let i = 0; i < numCPUs; i++) {
      cluster.fork();
    }
    cluster.on('exit', (worker, code, signal) => {
      console.log(`worker ${worker.process.pid} died`);
    });
  } else {
    callback();
    console.log(`Worker ${process.pid} started`);
  }
}
```

The harness forks the implementation, waits for the port to accept connections, then fires autocannon three times:
an unrecorded warm-up, and a recorded round whose JSON is written to `results/`:

```js title="lib/bench.js"
#!/usr/bin/env node
'use strict'

const { fork } = require('child_process')
// ora is ESM-only, require() exposes its default export on .default
const ora = require('ora').default
const path = require('path')
const { fire } = require('./autocannon')

const doBench = async (opts, handler) => {
  const spinner = ora(`Started ${handler}`).start()
  const forked = fork(path.join(__dirname, '..', 'benchmarks', handler))
  try {
    spinner.color = 'magenta'
    spinner.text = `Warming ${handler}`
    await fire(opts, handler, false)
  } catch (error) {
    return console.log(error)
  } finally {
    spinner.color = 'yellow'
    spinner.text = `Working ${handler}`
  }

  try {
    await fire(opts, handler, true)
    forked.kill('SIGINT')
    spinner.text = `Results saved for ${handler}`
    spinner.succeed()
    return true
  } catch (error) {
    return console.log(error)
  }
}

let index = 0
const start = async (opts, list) => {
  if (list.length === index) {
    return true
  }

  try {
    await doBench(opts, list[index])
    index += 1
    return start(opts, list)
  } catch (error) {
    return console.log(error)
  }
}

module.exports = start
```

The full run is eight implementations × 2 rounds × 40 s, in a container pinned to the benchmark hardware:

```docker title="Dockerfile"
FROM node:26
COPY . /usr/src/app
WORKDIR /usr/src/app
RUN rm -fR node_modules
RUN ls -la
RUN npm install
RUN ls -la
CMD ["node", "benchmark-bench-selected.js"]
```

```shell
docker build . -t typeix/benchmarks
docker run --cpus=4 --volume=$(pwd)/results:/usr/src/app/results typeix/benchmarks
```

## The code that was measured

These are the exact sources from the repository, shown as TypeScript where the harness compiles from TypeScript and as
JavaScript where the file is written directly. Every one of them produces the same response body.

=== "`@typeix/resty`"

    ```ts title="src/typeix-resty.ts"
    import {pipeServer, Controller, GET, RootModule, Logger, Router} from "@typeix/resty";
    import {createServer} from "http";
    import {clusterNode} from "./cluster";
    // resty supports http, https, http2

    // define controller
    @Controller({
      path: "/"
    })
    class HomeController {

      @GET()
      actionGet() {
        return {hello: "world"};
      }
    }

    // DEFINE MODULE
    @RootModule({
      imports: [], // here you can import other modules
      shared_providers: [
        {
          provide: Logger,
          useFactory: () => new Logger({
            options: {
              level: "info"
            }
          })
        },
        Router
      ],
      providers: [],
      controllers: [HomeController]
    })
    class ApplicationModule {
    }

    // START SERVER
    async function bootstrap() {
      const server = createServer();
      await pipeServer(server, ApplicationModule);
      server.listen(3000);
    }

    clusterNode(bootstrap);
    ```

=== "`@typeix/router`"

    ```ts title="src/typeix-router.ts"
    import {createServer} from "http";
    import {Injector, IResolvedRoute, Router} from "@typeix/router";
    import {clusterNode} from "./cluster";

    export function bootstrap() {
      let router: Router = Injector.Sync.createAndResolve(Router, []).get(Router);
      router.get("/", (injector: Injector, route: IResolvedRoute) => {
        return {hello: "world"};
      });
      let server = router.pipe(createServer());
      server.listen(3000);
    }

    clusterNode(bootstrap);
    ```

=== "Express"

    ```js title="benchmarks/express.js"
    'use strict'

    const cluster = require("./cluster");
    const express = require('express')

    cluster.clusterNode(() => {
      const app = express()
      app.disable('etag')
      app.disable('x-powered-by')
      app.get('/', function (req, res) {
        res.json({ hello: 'world' })
      })
      app.listen(3000);
    });
    ```

=== "Fastify"

    ```js title="benchmarks/fastify.js"
    'use strict'

    const cluster = require("./cluster");

    cluster.clusterNode(() => {
      const fastify = require('fastify')()
      const schema = {
        schema: {
          response: {
            200: {
              type: 'object',
              properties: {
                hello: {
                  type: 'string'
                }
              }
            }
          }
        }
      };
      fastify.get('/', schema, function (req, reply) {
        reply.send({ hello: 'world' })
      });
      fastify.listen({
        port: 3000
      });
    });
    ```

=== "Nest + Fastify"

    ```ts title="src/nestjs-fastify.ts"
    import {Controller, Get, Module} from "@nestjs/common";
    import {NestFactory} from "@nestjs/core";
    import {FastifyAdapter, NestFastifyApplication} from "@nestjs/platform-fastify";
    import {clusterNode} from "./cluster";

    @Controller("/")
    class HelloWorldController {
      @Get()
      helloWorld(): any {
        return {hello: "world"};
      }
    }

    @Module({
      controllers: [HelloWorldController]
    })
    export class AppModule {
    }


    async function bootstrap() {
      const app = await NestFactory.create<NestFastifyApplication>(
        AppModule,
        new FastifyAdapter(),
      );
      await app.listen(3000);
    }

    clusterNode(bootstrap);
    ```

=== "Nest + Express"

    ```ts title="src/nestjs-express.ts"
    import {Controller, Get, Module} from "@nestjs/common";
    import {NestFactory} from "@nestjs/core";
    import {clusterNode} from "./cluster";

    @Controller("/")
    class HelloWorldController {
      @Get()
      helloWorld(): any {
        return {hello: "world"};
      }
    }

    @Module({
      controllers: [HelloWorldController]
    })
    export class AppModule {
    }


    async function bootstrap() {
      const app = await NestFactory.create(AppModule);
      await app.listen(3000);
    }

    clusterNode(bootstrap);
    ```

=== "`@typeix/resty` + security/swagger"

    ```ts title="src/typeix-resty-secured.ts"
    import {createServer} from "http";
    import {
      pipeServer, Controller, GET, POST, PUT, PATCH, DELETE, Body, PathParam, RootModule, Logger, Router
    } from "@typeix/resty";
    import {
      ApiBearerAuth, ApiBody, ApiOperation, ApiParam, ApiProperty, ApiQuery, ApiResponse, ApiTags,
      SwaggerConfiguration, pipeSwagger
    } from "@typeix/resty-swagger";
    import {
      CurrentIdentity, DefaultAuthenticator, Guard, Identity, SecurityConfiguration, TokenChecker, identityOf
    } from "@typeix/resty-security";
    import {clusterNode} from "./cluster";

    class UserDto {
      @ApiProperty({example: "u-1"})
      id!: string;

      @ApiProperty({example: "Ada"})
      name!: string;
    }

    class CreateUserDto {
      @ApiProperty({example: "Ada"})
      name!: string;
    }

    class ProductDto {
      @ApiProperty({example: "p-1"})
      id!: string;

      @ApiProperty({example: "Keyboard"})
      name!: string;
    }

    class OrderDto {
      @ApiProperty({example: "o-1"})
      id!: string;

      @ApiProperty({example: "u-1"})
      userId!: string;
    }

    @ApiTags("root")
    @Controller({path: "/"})
    class RootController {
      @GET()
      @ApiOperation({summary: "Hello world"})
      @ApiResponse({status: 200, description: "Hello payload"})
      hello() {
        return {hello: "world"};
      }
    }

    @ApiTags("health")
    @Controller({path: "/health"})
    class HealthController {
      @GET()
      @ApiOperation({summary: "Health check"})
      @ApiResponse({status: 200, description: "Service is healthy"})
      health() {
        return {status: "ok"};
      }
    }

    @ApiTags("users")
    @Controller({path: "/users"})
    class UsersController {
      @GET()
      @Guard("inGrant('ROLE_USER')")
      @ApiBearerAuth()
      @ApiOperation({summary: "List users"})
      @ApiQuery({name: "page", required: false, type: Number, example: 1})
      @ApiQuery({name: "limit", required: false, type: Number, example: 20})
      @ApiResponse({status: 200, type: UserDto, isArray: true})
      list() {
        return [{id: "u-1", name: "Ada"}];
      }

      @POST()
      @Guard("inGrant('ROLE_USER')")
      @ApiBearerAuth()
      @ApiOperation({summary: "Create a user"})
      @ApiBody({type: CreateUserDto})
      @ApiResponse({status: 201, type: UserDto})
      create(@Body() user: CreateUserDto) {
        return {id: "u-1", name: user.name};
      }

      @GET("/<id>")
      @Guard("inGrant('ROLE_USER')")
      @ApiBearerAuth()
      @ApiOperation({summary: "Get a user"})
      @ApiParam({name: "id", example: "u-1"})
      @ApiResponse({status: 200, type: UserDto})
      @ApiResponse({status: 404, description: "User not found"})
      get(@PathParam("id") id: string) {
        return {id, name: "Ada"};
      }

      @PUT("/<id>")
      @Guard("inGrant('ROLE_USER')")
      @ApiBearerAuth()
      @ApiOperation({summary: "Replace a user"})
      @ApiParam({name: "id", example: "u-1"})
      @ApiBody({type: CreateUserDto})
      @ApiResponse({status: 200, type: UserDto})
      replace(@PathParam("id") id: string, @Body() user: CreateUserDto) {
        return {id, name: user.name};
      }

      @PATCH("/<id>")
      @Guard("inGrant('ROLE_USER')")
      @ApiBearerAuth()
      @ApiOperation({summary: "Patch a user"})
      @ApiParam({name: "id", example: "u-1"})
      @ApiBody({type: CreateUserDto})
      @ApiResponse({status: 200, type: UserDto})
      patch(@PathParam("id") id: string, @Body() user: CreateUserDto) {
        return {id, name: user.name};
      }

      @DELETE("/<id>")
      @Guard("inGrant('ROLE_USER')")
      @ApiBearerAuth()
      @ApiOperation({summary: "Delete a user"})
      @ApiParam({name: "id", example: "u-1"})
      @ApiResponse({status: 204, description: "User deleted"})
      remove(@PathParam("id") id: string) {
        return {id, deleted: true};
      }
    }

    @ApiTags("me")
    @Controller({path: "/me"})
    class MeController {
      @GET()
      @Guard("identified()")
      @ApiBearerAuth()
      @ApiOperation({summary: "Current identity"})
      @ApiResponse({status: 200, description: "Current identity name"})
      me(@CurrentIdentity() who: Identity) {
        return {name: who.name};
      }
    }

    @ApiTags("products")
    @Controller({path: "/products"})
    class ProductsController {
      @GET()
      @ApiOperation({summary: "List products"})
      @ApiResponse({status: 200, type: ProductDto, isArray: true})
      list() {
        return [{id: "p-1", name: "Keyboard"}];
      }

      @GET("/<id>")
      @ApiOperation({summary: "Get a product"})
      @ApiParam({name: "id", example: "p-1"})
      @ApiResponse({status: 200, type: ProductDto})
      get(@PathParam("id") id: string) {
        return {id, name: "Keyboard"};
      }

      @POST()
      @ApiBearerAuth()
      @ApiOperation({summary: "Create a product"})
      @ApiBody({type: ProductDto})
      @ApiResponse({status: 201, type: ProductDto})
      create(@Body() product: ProductDto) {
        return product;
      }
    }

    @ApiTags("orders")
    @Controller({path: "/orders"})
    class OrdersController {
      @GET()
      @ApiOperation({summary: "List orders"})
      @ApiResponse({status: 200, type: OrderDto, isArray: true})
      list() {
        return [{id: "o-1", userId: "u-1"}];
      }

      @POST()
      @ApiBearerAuth()
      @ApiOperation({summary: "Create an order"})
      @ApiBody({type: OrderDto})
      @ApiResponse({status: 201, type: OrderDto})
      create(@Body() order: OrderDto) {
        return order;
      }
    }

    const authenticator = {
      provide: DefaultAuthenticator,
      useFactory: () => new DefaultAuthenticator()
        .add(new TokenChecker(token =>
          token === process.env.API_TOKEN
            ? identityOf({name: "bench", grants: ["ROLE_USER", "users:read", "users:write"]})
            : null
        ))
    };

    // DEFINE MODULE
    @SwaggerConfiguration({
      path: "/docs",
      info: {title: "Typeix resty benchmark API", version: "1.0.0"},
      securitySchemes: {bearer: {type: "http", scheme: "bearer", bearerFormat: "JWT"}}
    })
    @SecurityConfiguration({
      authenticator,
      guards: guards => guards
        .match("/", "allow()")
        .match("/health", "allow()")
        .match("/docs/**", "allow()")
        .anyRequest("identified()")
    })
    @RootModule({
      imports: [],
      shared_providers: [
        {
          provide: Logger,
          useFactory: () => new Logger({
            options: {
              level: "info"
            }
          })
        },
        Router
      ],
      providers: [],
      controllers: [
        RootController,
        HealthController,
        UsersController,
        MeController,
        ProductsController,
        OrdersController
      ]
    })
    class ApplicationModule {
    }

    // START SERVER
    async function bootstrap() {
      const server = createServer();
      await pipeServer(server, ApplicationModule);
      await pipeSwagger(server, ApplicationModule);
      server.listen(3000);
    }

    clusterNode(bootstrap);
    ```

=== "Nest + Express + passport-jwt/swagger"

    ```ts title="src/nestjs-express-secured.ts"
    import {
      Body, CanActivate, Controller, Delete, ExecutionContext, Get, Injectable, Module, Param, Patch,
      Post, Put, SetMetadata, UseGuards
    } from "@nestjs/common";
    import {NestFactory, Reflector} from "@nestjs/core";
    import {AuthGuard, PassportStrategy} from "@nestjs/passport";
    import {JwtModule} from "@nestjs/jwt";
    import {ExtractJwt, Strategy} from "passport-jwt";
    import {
      ApiBearerAuth, ApiBody, ApiOperation, ApiParam, ApiProperty, ApiQuery, ApiResponse, ApiTags,
      DocumentBuilder, SwaggerModule
    } from "@nestjs/swagger";
    import {clusterNode} from "./cluster";

    const JWT_SECRET = process.env.JWT_SECRET ?? "benchmark-jwt-secret";

    class UserDto {
      @ApiProperty({example: "u-1"})
      id!: string;

      @ApiProperty({example: "Ada"})
      name!: string;
    }

    class CreateUserDto {
      @ApiProperty({example: "Ada"})
      name!: string;
    }

    class ProductDto {
      @ApiProperty({example: "p-1"})
      id!: string;

      @ApiProperty({example: "Keyboard"})
      name!: string;
    }

    class OrderDto {
      @ApiProperty({example: "o-1"})
      id!: string;

      @ApiProperty({example: "u-1"})
      userId!: string;
    }

    @Injectable()
    class JwtStrategy extends PassportStrategy(Strategy) {
      constructor() {
        super({
          jwtFromRequest: ExtractJwt.fromAuthHeaderAsBearerToken(),
          ignoreExpiration: false,
          secretOrKey: JWT_SECRET
        });
      }

      validate(payload: {sub: string; grants?: Array<string>}) {
        return {name: payload.sub, grants: payload.grants ?? []};
      }
    }

    @Injectable()
    class RolesGuard implements CanActivate {
      constructor(private readonly reflector: Reflector) {
      }

      canActivate(context: ExecutionContext): boolean {
        const roles = this.reflector.get<Array<string>>("roles", context.getHandler());
        if (!roles || roles.length === 0) {
          return true;
        }
        const request = context.switchToHttp().getRequest();
        const grants: Array<string> = request.user?.grants ?? [];
        return roles.some(role => grants.includes(role));
      }
    }

    const Roles = (...roles: Array<string>) => SetMetadata("roles", roles);

    @ApiTags("root")
    @Controller()
    class RootController {
      @Get()
      @ApiOperation({summary: "Hello world"})
      @ApiResponse({status: 200, description: "Hello payload"})
      helloWorld(): any {
        return {hello: "world"};
      }
    }

    @ApiTags("health")
    @Controller("health")
    class HealthController {
      @Get()
      @ApiOperation({summary: "Health check"})
      @ApiResponse({status: 200, description: "Service is healthy"})
      health(): any {
        return {status: "ok"};
      }
    }

    @ApiTags("users")
    @UseGuards(AuthGuard("jwt"), RolesGuard)
    @Controller("users")
    class UsersController {
      @Get()
      @Roles("ROLE_USER")
      @ApiBearerAuth()
      @ApiOperation({summary: "List users"})
      @ApiQuery({name: "page", required: false, type: Number, example: 1})
      @ApiQuery({name: "limit", required: false, type: Number, example: 20})
      @ApiResponse({status: 200, type: UserDto, isArray: true})
      list(): Array<UserDto> {
        return [{id: "u-1", name: "Ada"}];
      }

      @Post()
      @Roles("ROLE_USER")
      @ApiBearerAuth()
      @ApiOperation({summary: "Create a user"})
      @ApiBody({type: CreateUserDto})
      @ApiResponse({status: 201, type: UserDto})
      create(@Body() user: CreateUserDto): UserDto {
        return {id: "u-1", name: user.name};
      }

      @Get(":id")
      @Roles("ROLE_USER")
      @ApiBearerAuth()
      @ApiOperation({summary: "Get a user"})
      @ApiParam({name: "id", example: "u-1"})
      @ApiResponse({status: 200, type: UserDto})
      @ApiResponse({status: 404, description: "User not found"})
      get(@Param("id") id: string): UserDto {
        return {id, name: "Ada"};
      }

      @Put(":id")
      @Roles("ROLE_USER")
      @ApiBearerAuth()
      @ApiOperation({summary: "Replace a user"})
      @ApiParam({name: "id", example: "u-1"})
      @ApiBody({type: CreateUserDto})
      @ApiResponse({status: 200, type: UserDto})
      replace(@Param("id") id: string, @Body() user: CreateUserDto): UserDto {
        return {id, name: user.name};
      }

      @Patch(":id")
      @Roles("ROLE_USER")
      @ApiBearerAuth()
      @ApiOperation({summary: "Patch a user"})
      @ApiParam({name: "id", example: "u-1"})
      @ApiBody({type: CreateUserDto})
      @ApiResponse({status: 200, type: UserDto})
      patch(@Param("id") id: string, @Body() user: CreateUserDto): UserDto {
        return {id, name: user.name};
      }

      @Delete(":id")
      @Roles("ROLE_USER")
      @ApiBearerAuth()
      @ApiOperation({summary: "Delete a user"})
      @ApiParam({name: "id", example: "u-1"})
      @ApiResponse({status: 204, description: "User deleted"})
      remove(@Param("id") id: string): any {
        return {id, deleted: true};
      }
    }

    @ApiTags("me")
    @UseGuards(AuthGuard("jwt"))
    @Controller("me")
    class MeController {
      @Get()
      @ApiBearerAuth()
      @ApiOperation({summary: "Current identity"})
      @ApiResponse({status: 200, description: "Current identity name"})
      me(): any {
        return {name: "bench"};
      }
    }

    @ApiTags("products")
    @UseGuards(AuthGuard("jwt"))
    @Controller("products")
    class ProductsController {
      @Get()
      @ApiOperation({summary: "List products"})
      @ApiResponse({status: 200, type: ProductDto, isArray: true})
      list(): Array<ProductDto> {
        return [{id: "p-1", name: "Keyboard"}];
      }

      @Get(":id")
      @ApiOperation({summary: "Get a product"})
      @ApiParam({name: "id", example: "p-1"})
      @ApiResponse({status: 200, type: ProductDto})
      get(@Param("id") id: string): ProductDto {
        return {id, name: "Keyboard"};
      }

      @Post()
      @ApiBearerAuth()
      @ApiOperation({summary: "Create a product"})
      @ApiBody({type: ProductDto})
      @ApiResponse({status: 201, type: ProductDto})
      create(@Body() product: ProductDto): ProductDto {
        return product;
      }
    }

    @ApiTags("orders")
    @UseGuards(AuthGuard("jwt"))
    @Controller("orders")
    class OrdersController {
      @Get()
      @ApiOperation({summary: "List orders"})
      @ApiResponse({status: 200, type: OrderDto, isArray: true})
      list(): Array<OrderDto> {
        return [{id: "o-1", userId: "u-1"}];
      }

      @Post()
      @ApiBearerAuth()
      @ApiOperation({summary: "Create an order"})
      @ApiBody({type: OrderDto})
      @ApiResponse({status: 201, type: OrderDto})
      create(@Body() order: OrderDto): OrderDto {
        return order;
      }
    }

    @Module({
      imports: [
        JwtModule.register({secret: JWT_SECRET})
      ],
      controllers: [
        RootController,
        HealthController,
        UsersController,
        MeController,
        ProductsController,
        OrdersController
      ],
      providers: [
        JwtStrategy,
        RolesGuard
      ]
    })
    export class AppModule {
    }

    async function bootstrap() {
      const app = await NestFactory.create(AppModule);
      const config = new DocumentBuilder()
        .setTitle("NestJS benchmark API")
        .setVersion("1.0.0")
        .addBearerAuth()
        .build();
      const document = SwaggerModule.createDocument(app, config);
      SwaggerModule.setup("docs", app, document);
      await app.listen(3000);
    }

    clusterNode(bootstrap);
    ```


## Reading the numbers honestly

- **Express and NestJS report higher throughput/MB with fewer requests.** Their responses carry more headers, so the
  same request count moves more bytes. Bytes per second is not a quality signal; requests per second and latency are.
- **The spread is modest.** Roughly 342k vs 193k requests/s between the fastest and slowest implementation here — about
  77%. At this level, framework choice is rarely what limits an application; your database calls and payload sizes are.
- **Clustering flattens differences.** With four workers, per-request CPU cost is divided by four, so absolute numbers
  are container-shaped. Compare ratios, not absolute request counts.
- **`@typeix/router` and `@typeix/resty` are not rivals.** Resty is the full framework built on the same router; the two
  measure within noise of each other, and resty's secured variant adds guards and Swagger with only a small drop.
- **The secured NestJS variant costs more.** Passport-JWT guards and Swagger on top of Express bring NestJS from about
  200k to 193k requests/s here; the Typeix secured variant keeps pace with plain resty at about 333k.
- **Node version matters more than the framework.** These are Node 26 LTS figures; the 2021 numbers below are ten to
  twenty times lower on Node 14 with a different machine.

Reproduce them on your own hardware before drawing conclusions about your deployment.

## From benchmarks to verification

Benchmarking did more than measure overhead: running every transport and every request path turned up framework
defects that a happy-path test suite would not have seen. That work grew into the private `@typeix/testing`
verification package — 23 suites, 134 specs — which exercises DI, request isolation, lifecycle cleanup, security,
GraphQL, WebSocket, Socket.IO, STOMP, Kafka, BullMQ, gRPC, AWS Lambda, Swagger, caching, observe and AI against
real servers and clients, with at least 20 concurrent users/requests/connections in every scenario.

That suite pinned and helped fix nine framework defects — including provider/export ordering, recursive injector
destroy, the error status when no `@OnError` route matches, expired identity enforcement, throwing credential
checker handling and GraphQL resolver `@Guard` / `@CurrentIdentity()` — all documented under
[Testing](documentation/testing/index.md) and [Verification Findings](documentation/testing/findings.md).

## Historical results

??? note "2021 — node:14, Typeix 7.x"
    The original comparison, kept for reference. Frameworks here were single-process; later runs are clustered.

    * __Machine:__ Ryzen 7 3800X, 8c/16t | docker linux x64 | 2 vCPU | 4GB RAM
    * __Node:__ `node:14`
    * __Method:__ `autocannon -c 100 -d 40 -p 10 localhost:3000` (two rounds; one to warm-up, one to measure)

    |                           | Version | Router | Requests/s | Latency | Throughput/Mb |
    | :--                       | --:     | --:    | :-:        | --:     | --:           |
    |`fastify`                  | ^3.0.0  | ✓      | 81185.61   | 11.82   | 15.18         |
    |`@nestjs/platform-fastify` | ^7.6.15 | ✓      | 68189.2    | 14.17   | 12.75         |
    |`@typeix/router`           | ^7.4.1  | ✓      | 65384.4    | 14.8    | 9.15          |
    |`@typeix/resty`            | ^7.4.1  | ✓      | 55476.8    | 17.53   | 7.77          |
    |`express`                  | ^4.16.4 | ✓      | 17665.6    | 56.1    | 3.30          |
    |`@nestjs/platform-express` | ^7.6.15 | ✓      | 14079      | 70.47   | 3.55          |
