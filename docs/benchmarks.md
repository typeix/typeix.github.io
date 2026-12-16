---
template: main.html
title: Typeix Benchmarks
hide:
  - navigation
  - toc
description: >-
  Typeix benchmark results against Express, Fastify, Hono and NestJS on Node 26, plus the exact source code each framework ran.
---

# Benchmarks

I am not a fan of micro benchmarks, because real applications can be optimised on many layers. The plain
implementations below answer `GET /` returning `{"hello":"world"}`, while the seven secured variants (with `security`,
`jwt` or `passport-jwt`, with or without `/swagger`) cycle through all 14 operations across 8 routes with guards, request
bodies and annotations, so their numbers include that extra setup and guard overhead on every route. The numbers
describe routing, security checking and serialization overhead, not the cost of your database, your templates or your
business logic. Use them as an upper bound on framework overhead and as a starting point, then measure your own
workload.

Both the code and the numbers on this page are generated from the
[benchmarks repository](https://github.com/typeix/benchmarks), so what you read is what ran.

## Results — 2026, Node 26

All implementations are **clustered across the available CPUs**, so throughput is per container, not per core.

* __Machine:__ Apple M4 Max, 16 cores, 128 GB
* __Container:__ `node:26`, 4 vCPU, 4 GB RAM, linux/x64
* __Method:__ `autocannon -c 100 -d 40 -p 10 localhost:3000` — one warm-up round plus three measured rounds per
  implementation; each cell reports the median and the min–max range across the measured rounds.

### 4 vCPU, 4 GB RAM

|                          | Version     | Router | Requests/s | Latency | Throughput/MB |
| :--                      | :--         | :--:   | --:        | --:     | --:           |
| `@typeix/router`                                  | ^10.2.0     | ✓      | 352787 (334630–358598) | 2.17 (2.16–2.34) | 49.39 (46.85–50.20) |
| `@typeix/resty`                                   | ^10.2.0     | ✓      | 346426 (338509–354458) | 2.21 (2.19–2.25) | 48.50 (47.39–49.62) |
| `express`                                         | ^5.3.0      | ✓      | 310579 (288998–316966) | 2.67 (2.51–3.08) | 58.08 (54.05–59.28) |
| `@nestjs/platform-fastify`                        | ^12.7.0     | ✓      | 298650 (295059–304032) | 2.78 (2.71–2.82) | 56.14 (55.47–57.16) |
| `hono`                                            | ^5.0.3      | ✓      | 298022 (285666–302176) | 2.94 (2.82–3.18) | 51.26 (49.14–51.97) |
| `fastify`                                         | ^5.12.9     | ✓      | 288346 (283085–291797) | 3.16 (3.15–3.17) | 54.20 (53.22–54.85) |
| `@nestjs/platform-express`                        | ^12.7.0     | ✓      | 197082 (191658–197594) | 4.57 (4.56–4.72) | 49.66 (48.30–49.79) |
| `@typeix/resty` + security/swagger                | ^10.2.0     | ✓      | 172083 (165898–175658) | 5.32 (5.22–5.54) | 25.47 (24.55–26.00) |
| `@typeix/resty` + security                        | ^10.2.0     | ✓      | 170733 (167438–176211) | 5.37 (5.21–5.48) | 25.27 (24.78–26.08) |
| `@nestjs/platform-fastify` + passport-jwt         | ^12.7.0     | ✓      | 110414 (107186–111456) | 8.57 (8.47–8.84) | 21.76 (21.12–21.96) |
| `hono` + jwt                                      | ^5.0.3      | ✓      | 87155 (86538–88150)    | 10.98 (10.85–11.06) | 15.69 (15.58–15.87) |
| `@nestjs/platform-express` + passport-jwt         | ^12.7.0     | ✓      | 86026 (86024–86072)    | 11.12 (11.12–11.13) | 22.45 (22.45–22.47) |
| `@nestjs/platform-express` + passport-jwt/swagger | ^12.7.0     | ✓      | 85437 (85131–87643)    | 11.22 (10.91–11.23) | 22.30 (22.22–22.88) |
| `hono` + jwt/swagger                              | ^5.0.3      | ✓      | 80920 (80342–82856)    | 11.86 (11.57–11.95) | 14.57 (14.46–14.91) |

:fontawesome-brands-github: Source, harness and raw results: [typeix/benchmarks](https://github.com/typeix/benchmarks).
Each row comes from the matching file in `results/`; the first column is the module the harness forked.

## What is measured

The measured workload is deliberately trivial: one route, one small JSON object, no templating, no I/O. That isolates
the framework's own cost — route matching, dependency resolution, serialization — and keeps the comparison
like-for-like across fourteen very different designs. The seven secured variants cycle through all 14 operations across 8
routes on every request mix, with security guards and optional Swagger annotations, measuring the cost of carrying
those layers.

Every implementation is wrapped in the same cluster helper, so all fourteen use every CPU in the container:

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

The harness forks the implementation, waits for the port to accept connections, fires one unrecorded warm-up round,
then runs three measured rounds and writes the median plus min–max range to `results/`:

```js title="lib/bench.js"
#!/usr/bin/env node
'use strict'

const { fork } = require('child_process')
// ora is ESM-only, require() exposes its default export on .default
const ora = require('ora').default
const path = require('path')
const { fire, measure, aggregate, writeResult } = require('./autocannon')

const doBench = async (opts, handler) => {
  const {rounds = 3, ...fireOpts} = opts
  const spinner = ora(`Started ${handler}`).start()
  const forked = fork(path.join(__dirname, '..', 'benchmarks', handler))
  try {
    spinner.color = 'magenta'
    spinner.text = `Warming ${handler}`
    await fire(fireOpts, handler, false)
  } catch (error) {
    return console.log(error)
  } finally {
    spinner.color = 'yellow'
    spinner.text = `Working ${handler}`
  }

  try {
    const results = []
    for (let round = 0; round < rounds; round++) {
      spinner.text = `Working ${handler} (${round + 1}/${rounds})`
      results.push(await measure(fireOpts, handler))
    }
    await writeResult(handler, aggregate(handler, results))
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

The full run is fourteen implementations × (1 warm-up + 3 measured) rounds × 40 s, in a container pinned to the benchmark hardware:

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
docker run --cpus=4 --memory=4g --volume=$(pwd)/results:/usr/src/app/results typeix/benchmarks
```

## The code that was measured

These are the exact sources from the repository, shown as TypeScript where the harness compiles from TypeScript and as
JavaScript where the file is written directly. The plain implementations all produce the same response body; the secured
variants exercise their guarded routes.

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

=== "Hono"

    ```ts title="src/hono.ts"
    import {Hono} from "hono";
    import {serve} from "@hono/node-server";
    import {clusterNode} from "./cluster";

    clusterNode(() => {
      const app = new Hono();
      app.get("/", c => c.json({hello: "world"}));
      serve({
        fetch: app.fetch,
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
      CurrentIdentity, DefaultAuthenticator, Guard, Identity, JwtTokenChecker, JwtVerifier, SecurityConfiguration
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
      @Guard("inGrant('USER')")
      @ApiBearerAuth()
      @ApiOperation({summary: "List users"})
      @ApiQuery({name: "page", required: false, type: Number, example: 1})
      @ApiQuery({name: "limit", required: false, type: Number, example: 20})
      @ApiResponse({status: 200, type: UserDto, isArray: true})
      list() {
        return [{id: "u-1", name: "Ada"}];
      }

      @POST()
      @Guard("inGrant('USER')")
      @ApiBearerAuth()
      @ApiOperation({summary: "Create a user"})
      @ApiBody({type: CreateUserDto})
      @ApiResponse({status: 201, type: UserDto})
      create(@Body() user: CreateUserDto) {
        return {id: "u-1", name: user?.name ?? "Ada"};
      }

      @GET("/<id>")
      @Guard("inGrant('USER')")
      @ApiBearerAuth()
      @ApiOperation({summary: "Get a user"})
      @ApiParam({name: "id", example: "u-1"})
      @ApiResponse({status: 200, type: UserDto})
      @ApiResponse({status: 404, description: "User not found"})
      get(@PathParam("id") id: string) {
        return {id, name: "Ada"};
      }

      @PUT("/<id>")
      @Guard("inGrant('USER')")
      @ApiBearerAuth()
      @ApiOperation({summary: "Replace a user"})
      @ApiParam({name: "id", example: "u-1"})
      @ApiBody({type: CreateUserDto})
      @ApiResponse({status: 200, type: UserDto})
      replace(@PathParam("id") id: string, @Body() user: CreateUserDto) {
        return {id, name: user?.name ?? "Ada"};
      }

      @PATCH("/<id>")
      @Guard("inGrant('USER')")
      @ApiBearerAuth()
      @ApiOperation({summary: "Patch a user"})
      @ApiParam({name: "id", example: "u-1"})
      @ApiBody({type: CreateUserDto})
      @ApiResponse({status: 200, type: UserDto})
      patch(@PathParam("id") id: string, @Body() user: CreateUserDto) {
        return {id, name: user?.name ?? "Ada"};
      }

      @DELETE("/<id>")
      @Guard("inGrant('USER')")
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
        return product ?? {id: "p-1", name: "Keyboard"};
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
        return order ?? {id: "o-1", userId: "u-1"};
      }
    }

    const JWT_SECRET = process.env.JWT_SECRET ?? "benchmark-jwt-secret";

    const authenticator = {
      provide: DefaultAuthenticator,
      useFactory: () => new DefaultAuthenticator()
        .add(new JwtTokenChecker(new JwtVerifier({algorithms: ["HS256"], secret: JWT_SECRET})))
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

=== "`@typeix/resty` + security"

    ```ts title="src/typeix-resty-security.ts"
    import {createServer} from "http";
    import {
      pipeServer, Controller, GET, POST, PUT, PATCH, DELETE, Body, PathParam, RootModule, Logger, Router
    } from "@typeix/resty";
    import {
      CurrentIdentity, DefaultAuthenticator, Guard, Identity, JwtTokenChecker, JwtVerifier, SecurityConfiguration
    } from "@typeix/resty-security";
    import {clusterNode} from "./cluster";

    class UserDto {
      id!: string;
      name!: string;
    }

    class CreateUserDto {
      name!: string;
    }

    class ProductDto {
      id!: string;
      name!: string;
    }

    class OrderDto {
      id!: string;
      userId!: string;
    }

    @Controller({path: "/"})
    class RootController {
      @GET()
      hello() {
        return {hello: "world"};
      }
    }

    @Controller({path: "/health"})
    class HealthController {
      @GET()
      health() {
        return {status: "ok"};
      }
    }

    @Controller({path: "/users"})
    class UsersController {
      @GET()
      @Guard("inGrant('USER')")
      list() {
        return [{id: "u-1", name: "Ada"}];
      }

      @POST()
      @Guard("inGrant('USER')")
      create(@Body() user: CreateUserDto) {
        return {id: "u-1", name: user?.name ?? "Ada"};
      }

      @GET("/<id>")
      @Guard("inGrant('USER')")
      get(@PathParam("id") id: string) {
        return {id, name: "Ada"};
      }

      @PUT("/<id>")
      @Guard("inGrant('USER')")
      replace(@PathParam("id") id: string, @Body() user: CreateUserDto) {
        return {id, name: user?.name ?? "Ada"};
      }

      @PATCH("/<id>")
      @Guard("inGrant('USER')")
      patch(@PathParam("id") id: string, @Body() user: CreateUserDto) {
        return {id, name: user?.name ?? "Ada"};
      }

      @DELETE("/<id>")
      @Guard("inGrant('USER')")
      remove(@PathParam("id") id: string) {
        return {id, deleted: true};
      }
    }

    @Controller({path: "/me"})
    class MeController {
      @GET()
      @Guard("identified()")
      me(@CurrentIdentity() who: Identity) {
        return {name: who.name};
      }
    }

    @Controller({path: "/products"})
    class ProductsController {
      @GET()
      list() {
        return [{id: "p-1", name: "Keyboard"}];
      }

      @GET("/<id>")
      get(@PathParam("id") id: string) {
        return {id, name: "Keyboard"};
      }

      @POST()
      create(@Body() product: ProductDto) {
        return product ?? {id: "p-1", name: "Keyboard"};
      }
    }

    @Controller({path: "/orders"})
    class OrdersController {
      @GET()
      list() {
        return [{id: "o-1", userId: "u-1"}];
      }

      @POST()
      create(@Body() order: OrderDto) {
        return order ?? {id: "o-1", userId: "u-1"};
      }
    }

    const JWT_SECRET = process.env.JWT_SECRET ?? "benchmark-jwt-secret";

    const authenticator = {
      provide: DefaultAuthenticator,
      useFactory: () => new DefaultAuthenticator()
        .add(new JwtTokenChecker(new JwtVerifier({algorithms: ["HS256"], secret: JWT_SECRET})))
    };

    // DEFINE MODULE
    @SecurityConfiguration({
      authenticator,
      guards: guards => guards
        .match("/", "allow()")
        .match("/health", "allow()")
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
      server.listen(3000);
    }

    clusterNode(bootstrap);
    ```

=== "Nest + Fastify + passport-jwt"

    ```ts title="src/nestjs-fastify-security.ts"
    import {
      Body, CanActivate, Controller, Delete, ExecutionContext, Get, Injectable, Module, Param, Patch,
      Post, Put, SetMetadata, UseGuards
    } from "@nestjs/common";
    import {NestFactory, Reflector} from "@nestjs/core";
    import {FastifyAdapter, NestFastifyApplication} from "@nestjs/platform-fastify";
    import {AuthGuard, PassportStrategy} from "@nestjs/passport";
    import {JwtModule} from "@nestjs/jwt";
    import {ExtractJwt, Strategy} from "passport-jwt";
    import {clusterNode} from "./cluster";

    const JWT_SECRET = process.env.JWT_SECRET ?? "benchmark-jwt-secret";

    class UserDto {
      id!: string;
      name!: string;
    }

    class CreateUserDto {
      name!: string;
    }

    class ProductDto {
      id!: string;
      name!: string;
    }

    class OrderDto {
      id!: string;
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

    @Controller()
    class RootController {
      @Get()
      helloWorld(): any {
        return {hello: "world"};
      }
    }

    @Controller("health")
    class HealthController {
      @Get()
      health(): any {
        return {status: "ok"};
      }
    }

    @UseGuards(AuthGuard("jwt"), RolesGuard)
    @Controller("users")
    class UsersController {
      @Get()
      @Roles("ROLE_USER")
      list(): Array<UserDto> {
        return [{id: "u-1", name: "Ada"}];
      }

      @Post()
      @Roles("ROLE_USER")
      create(@Body() user: CreateUserDto): UserDto {
        return {id: "u-1", name: user?.name ?? "Ada"};
      }

      @Get(":id")
      @Roles("ROLE_USER")
      get(@Param("id") id: string): UserDto {
        return {id, name: "Ada"};
      }

      @Put(":id")
      @Roles("ROLE_USER")
      replace(@Param("id") id: string, @Body() user: CreateUserDto): UserDto {
        return {id, name: user?.name ?? "Ada"};
      }

      @Patch(":id")
      @Roles("ROLE_USER")
      patch(@Param("id") id: string, @Body() user: CreateUserDto): UserDto {
        return {id, name: user?.name ?? "Ada"};
      }

      @Delete(":id")
      @Roles("ROLE_USER")
      remove(@Param("id") id: string): any {
        return {id, deleted: true};
      }
    }

    @UseGuards(AuthGuard("jwt"))
    @Controller("me")
    class MeController {
      @Get()
      me(): any {
        return {name: "bench"};
      }
    }

    @UseGuards(AuthGuard("jwt"))
    @Controller("products")
    class ProductsController {
      @Get()
      list(): Array<ProductDto> {
        return [{id: "p-1", name: "Keyboard"}];
      }

      @Get(":id")
      get(@Param("id") id: string): ProductDto {
        return {id, name: "Keyboard"};
      }

      @Post()
      create(@Body() product: ProductDto): ProductDto {
        return product ?? {id: "p-1", name: "Keyboard"};
      }
    }

    @UseGuards(AuthGuard("jwt"))
    @Controller("orders")
    class OrdersController {
      @Get()
      list(): Array<OrderDto> {
        return [{id: "o-1", userId: "u-1"}];
      }

      @Post()
      create(@Body() order: OrderDto): OrderDto {
        return order ?? {id: "o-1", userId: "u-1"};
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
      const app = await NestFactory.create<NestFastifyApplication>(
        AppModule,
        new FastifyAdapter(),
      );
      await app.listen(3000);
    }

    clusterNode(bootstrap);
    ```

=== "Nest + Express + passport-jwt"

    ```ts title="src/nestjs-express-security.ts"
    import {
      Body, CanActivate, Controller, Delete, ExecutionContext, Get, Injectable, Module, Param, Patch,
      Post, Put, SetMetadata, UseGuards
    } from "@nestjs/common";
    import {NestFactory, Reflector} from "@nestjs/core";
    import {AuthGuard, PassportStrategy} from "@nestjs/passport";
    import {JwtModule} from "@nestjs/jwt";
    import {ExtractJwt, Strategy} from "passport-jwt";
    import {clusterNode} from "./cluster";

    const JWT_SECRET = process.env.JWT_SECRET ?? "benchmark-jwt-secret";

    class UserDto {
      id!: string;
      name!: string;
    }

    class CreateUserDto {
      name!: string;
    }

    class ProductDto {
      id!: string;
      name!: string;
    }

    class OrderDto {
      id!: string;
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

    @Controller()
    class RootController {
      @Get()
      helloWorld(): any {
        return {hello: "world"};
      }
    }

    @Controller("health")
    class HealthController {
      @Get()
      health(): any {
        return {status: "ok"};
      }
    }

    @UseGuards(AuthGuard("jwt"), RolesGuard)
    @Controller("users")
    class UsersController {
      @Get()
      @Roles("ROLE_USER")
      list(): Array<UserDto> {
        return [{id: "u-1", name: "Ada"}];
      }

      @Post()
      @Roles("ROLE_USER")
      create(@Body() user: CreateUserDto): UserDto {
        return {id: "u-1", name: user?.name ?? "Ada"};
      }

      @Get(":id")
      @Roles("ROLE_USER")
      get(@Param("id") id: string): UserDto {
        return {id, name: "Ada"};
      }

      @Put(":id")
      @Roles("ROLE_USER")
      replace(@Param("id") id: string, @Body() user: CreateUserDto): UserDto {
        return {id, name: user?.name ?? "Ada"};
      }

      @Patch(":id")
      @Roles("ROLE_USER")
      patch(@Param("id") id: string, @Body() user: CreateUserDto): UserDto {
        return {id, name: user?.name ?? "Ada"};
      }

      @Delete(":id")
      @Roles("ROLE_USER")
      remove(@Param("id") id: string): any {
        return {id, deleted: true};
      }
    }

    @UseGuards(AuthGuard("jwt"))
    @Controller("me")
    class MeController {
      @Get()
      me(): any {
        return {name: "bench"};
      }
    }

    @UseGuards(AuthGuard("jwt"))
    @Controller("products")
    class ProductsController {
      @Get()
      list(): Array<ProductDto> {
        return [{id: "p-1", name: "Keyboard"}];
      }

      @Get(":id")
      get(@Param("id") id: string): ProductDto {
        return {id, name: "Keyboard"};
      }

      @Post()
      create(@Body() product: ProductDto): ProductDto {
        return product ?? {id: "p-1", name: "Keyboard"};
      }
    }

    @UseGuards(AuthGuard("jwt"))
    @Controller("orders")
    class OrdersController {
      @Get()
      list(): Array<OrderDto> {
        return [{id: "o-1", userId: "u-1"}];
      }

      @Post()
      create(@Body() order: OrderDto): OrderDto {
        return order ?? {id: "o-1", userId: "u-1"};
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
      await app.listen(3000);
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
        return {id: "u-1", name: user?.name ?? "Ada"};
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
        return {id, name: user?.name ?? "Ada"};
      }

      @Patch(":id")
      @Roles("ROLE_USER")
      @ApiBearerAuth()
      @ApiOperation({summary: "Patch a user"})
      @ApiParam({name: "id", example: "u-1"})
      @ApiBody({type: CreateUserDto})
      @ApiResponse({status: 200, type: UserDto})
      patch(@Param("id") id: string, @Body() user: CreateUserDto): UserDto {
        return {id, name: user?.name ?? "Ada"};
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
        return product ?? {id: "p-1", name: "Keyboard"};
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
        return order ?? {id: "o-1", userId: "u-1"};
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


=== "Hono + jwt"

    ```ts title="src/hono-security.ts"
    import {Hono, type MiddlewareHandler} from "hono";
    import {jwt} from "hono/jwt";
    import {serve} from "@hono/node-server";
    import {clusterNode} from "./cluster";

    const JWT_SECRET = process.env.JWT_SECRET ?? "benchmark-jwt-secret";

    const authenticate = jwt({secret: JWT_SECRET, alg: "HS256"});

    const requireGrant = (grant: string): MiddlewareHandler => async (c, next) => {
      const payload = c.get("jwtPayload") as {grants?: Array<string>} | undefined;
      const grants = payload?.grants ?? [];
      if (!grants.includes(grant)) {
        return c.json({message: "Forbidden"}, 403);
      }
      await next();
    };

    const userGrant = requireGrant("ROLE_USER");

    interface CreateUserDto {
      name?: string;
    }

    interface ProductDto {
      id?: string;
      name?: string;
    }

    interface OrderDto {
      id?: string;
      userId?: string;
    }

    clusterNode(() => {
      const app = new Hono();

      app.get("/", c => c.json({hello: "world"}));
      app.get("/health", c => c.json({status: "ok"}));

      app.get("/users", authenticate, userGrant, c => c.json([{id: "u-1", name: "Ada"}]));
      app.post("/users", authenticate, userGrant, async c => {
        const user = await c.req.json().catch(() => undefined) as CreateUserDto | undefined;
        return c.json({id: "u-1", name: user?.name ?? "Ada"});
      });
      app.get("/users/:id", authenticate, userGrant, c => c.json({id: c.req.param("id"), name: "Ada"}));
      app.put("/users/:id", authenticate, userGrant, async c => {
        const user = await c.req.json().catch(() => undefined) as CreateUserDto | undefined;
        return c.json({id: c.req.param("id"), name: user?.name ?? "Ada"});
      });
      app.patch("/users/:id", authenticate, userGrant, async c => {
        const user = await c.req.json().catch(() => undefined) as CreateUserDto | undefined;
        return c.json({id: c.req.param("id"), name: user?.name ?? "Ada"});
      });
      app.delete("/users/:id", authenticate, userGrant, c => c.json({id: c.req.param("id"), deleted: true}));

      app.get("/me", authenticate, c => {
        const payload = c.get("jwtPayload") as {sub?: string} | undefined;
        return c.json({name: payload?.sub ?? "bench"});
      });

      app.get("/products", authenticate, c => c.json([{id: "p-1", name: "Keyboard"}]));
      app.get("/products/:id", authenticate, c => c.json({id: c.req.param("id"), name: "Keyboard"}));
      app.post("/products", authenticate, async c => {
        const product = await c.req.json().catch(() => undefined) as ProductDto | undefined;
        return c.json(product ?? {id: "p-1", name: "Keyboard"});
      });

      app.get("/orders", authenticate, c => c.json([{id: "o-1", userId: "u-1"}]));
      app.post("/orders", authenticate, async c => {
        const order = await c.req.json().catch(() => undefined) as OrderDto | undefined;
        return c.json(order ?? {id: "o-1", userId: "u-1"});
      });

      serve({
        fetch: app.fetch,
        port: 3000
      });
    });
    ```

=== "Hono + jwt/swagger"

    ```ts title="src/hono-secured.ts"
    import {OpenAPIHono, createRoute, z} from "@hono/zod-openapi";
    import {swaggerUI} from "@hono/swagger-ui";
    import {jwt} from "hono/jwt";
    import type {MiddlewareHandler} from "hono";
    import {serve} from "@hono/node-server";
    import {clusterNode} from "./cluster";

    const JWT_SECRET = process.env.JWT_SECRET ?? "benchmark-jwt-secret";

    const authenticate = jwt({secret: JWT_SECRET, alg: "HS256"});

    const requireGrant = (grant: string): MiddlewareHandler => async (c, next) => {
      const payload = c.get("jwtPayload") as {grants?: Array<string>} | undefined;
      const grants = payload?.grants ?? [];
      if (!grants.includes(grant)) {
        return c.json({message: "Forbidden"}, 403);
      }
      await next();
    };

    const userGrant = requireGrant("ROLE_USER");

    const UserSchema = z.object({
      id: z.string().openapi({example: "u-1"}),
      name: z.string().openapi({example: "Ada"})
    }).openapi("User");

    const CreateUserSchema = z.object({
      name: z.string().openapi({example: "Ada"})
    }).openapi("CreateUser");

    const ProductSchema = z.object({
      id: z.string().openapi({example: "p-1"}),
      name: z.string().openapi({example: "Keyboard"})
    }).openapi("Product");

    const OrderSchema = z.object({
      id: z.string().openapi({example: "o-1"}),
      userId: z.string().openapi({example: "u-1"})
    }).openapi("Order");

    const IdParamSchema = z.object({
      id: z.string().openapi({param: {name: "id", in: "path"}, example: "u-1"})
    });

    const ProductIdParamSchema = z.object({
      id: z.string().openapi({param: {name: "id", in: "path"}, example: "p-1"})
    });

    const jsonContent = <T extends z.ZodTypeAny>(schema: T) => ({
      content: {"application/json": {schema}}
    });

    const jsonArrayContent = <T extends z.ZodTypeAny>(schema: T) => ({
      content: {"application/json": {schema: z.array(schema)}}
    });

    clusterNode(() => {
      const app = new OpenAPIHono();
      app.openAPIRegistry.registerComponent("securitySchemes", "bearerAuth", {
        type: "http",
        scheme: "bearer",
        bearerFormat: "JWT"
      });

      app.openapi(createRoute({
        method: "get",
        path: "/",
        tags: ["root"],
        summary: "Hello world",
        responses: {
          200: {
            description: "Hello payload",
            content: {"application/json": {schema: z.object({hello: z.string()})}}
          }
        }
      }), c => c.json({hello: "world"}, 200));

      app.openapi(createRoute({
        method: "get",
        path: "/health",
        tags: ["health"],
        summary: "Health check",
        responses: {
          200: {
            description: "Service is healthy",
            content: {"application/json": {schema: z.object({status: z.string()})}}
          }
        }
      }), c => c.json({status: "ok"}, 200));

      app.openapi(createRoute({
        method: "get",
        path: "/users",
        tags: ["users"],
        summary: "List users",
        security: [{bearerAuth: []}],
        middleware: [authenticate, userGrant],
        responses: {
          200: {description: "Users", ...jsonArrayContent(UserSchema)}
        }
      }), c => c.json([{id: "u-1", name: "Ada"}], 200));

      app.openapi(createRoute({
        method: "post",
        path: "/users",
        tags: ["users"],
        summary: "Create a user",
        security: [{bearerAuth: []}],
        middleware: [authenticate, userGrant],
        request: {
          body: {
            required: false,
            content: {"application/json": {schema: CreateUserSchema}}
          }
        },
        responses: {
          200: {description: "Created user", ...jsonContent(UserSchema)}
        }
      }), async c => {
        const user = await c.req.json().catch(() => undefined) as {name?: string} | undefined;
        return c.json({id: "u-1", name: user?.name ?? "Ada"}, 200);
      });

      app.openapi(createRoute({
        method: "get",
        path: "/users/{id}",
        tags: ["users"],
        summary: "Get a user",
        security: [{bearerAuth: []}],
        middleware: [authenticate, userGrant],
        request: {params: IdParamSchema},
        responses: {
          200: {description: "User", ...jsonContent(UserSchema)},
          404: {description: "User not found"}
        }
      }), c => c.json({id: c.req.param("id"), name: "Ada"}, 200));

      app.openapi(createRoute({
        method: "put",
        path: "/users/{id}",
        tags: ["users"],
        summary: "Replace a user",
        security: [{bearerAuth: []}],
        middleware: [authenticate, userGrant],
        request: {
          params: IdParamSchema,
          body: {
            required: false,
            content: {"application/json": {schema: CreateUserSchema}}
          }
        },
        responses: {
          200: {description: "User", ...jsonContent(UserSchema)}
        }
      }), async c => {
        const user = await c.req.json().catch(() => undefined) as {name?: string} | undefined;
        return c.json({id: c.req.param("id"), name: user?.name ?? "Ada"}, 200);
      });

      app.openapi(createRoute({
        method: "patch",
        path: "/users/{id}",
        tags: ["users"],
        summary: "Patch a user",
        security: [{bearerAuth: []}],
        middleware: [authenticate, userGrant],
        request: {
          params: IdParamSchema,
          body: {
            required: false,
            content: {"application/json": {schema: CreateUserSchema}}
          }
        },
        responses: {
          200: {description: "User", ...jsonContent(UserSchema)}
        }
      }), async c => {
        const user = await c.req.json().catch(() => undefined) as {name?: string} | undefined;
        return c.json({id: c.req.param("id"), name: user?.name ?? "Ada"}, 200);
      });

      app.openapi(createRoute({
        method: "delete",
        path: "/users/{id}",
        tags: ["users"],
        summary: "Delete a user",
        security: [{bearerAuth: []}],
        middleware: [authenticate, userGrant],
        request: {params: IdParamSchema},
        responses: {
          200: {
            description: "User deleted",
            content: {"application/json": {schema: z.object({id: z.string(), deleted: z.boolean()})}}
          }
        }
      }), c => c.json({id: c.req.param("id"), deleted: true}, 200));

      app.openapi(createRoute({
        method: "get",
        path: "/me",
        tags: ["me"],
        summary: "Current identity",
        security: [{bearerAuth: []}],
        middleware: [authenticate],
        responses: {
          200: {
            description: "Current identity name",
            content: {"application/json": {schema: z.object({name: z.string()})}}
          }
        }
      }), c => {
        const payload = c.get("jwtPayload") as {sub?: string} | undefined;
        return c.json({name: payload?.sub ?? "bench"}, 200);
      });

      app.openapi(createRoute({
        method: "get",
        path: "/products",
        tags: ["products"],
        summary: "List products",
        security: [{bearerAuth: []}],
        middleware: [authenticate],
        responses: {
          200: {description: "Products", ...jsonArrayContent(ProductSchema)}
        }
      }), c => c.json([{id: "p-1", name: "Keyboard"}], 200));

      app.openapi(createRoute({
        method: "get",
        path: "/products/{id}",
        tags: ["products"],
        summary: "Get a product",
        security: [{bearerAuth: []}],
        middleware: [authenticate],
        request: {params: ProductIdParamSchema},
        responses: {
          200: {description: "Product", ...jsonContent(ProductSchema)}
        }
      }), c => c.json({id: c.req.param("id"), name: "Keyboard"}, 200));

      app.openapi(createRoute({
        method: "post",
        path: "/products",
        tags: ["products"],
        summary: "Create a product",
        security: [{bearerAuth: []}],
        middleware: [authenticate],
        request: {
          body: {
            required: false,
            content: {"application/json": {schema: ProductSchema}}
          }
        },
        responses: {
          200: {description: "Product", ...jsonContent(ProductSchema)}
        }
      }), async c => {
        const product = await c.req.json().catch(() => undefined) as {id?: string; name?: string} | undefined;
        return c.json({id: product?.id ?? "p-1", name: product?.name ?? "Keyboard"}, 200);
      });

      app.openapi(createRoute({
        method: "get",
        path: "/orders",
        tags: ["orders"],
        summary: "List orders",
        security: [{bearerAuth: []}],
        middleware: [authenticate],
        responses: {
          200: {description: "Orders", ...jsonArrayContent(OrderSchema)}
        }
      }), c => c.json([{id: "o-1", userId: "u-1"}], 200));

      app.openapi(createRoute({
        method: "post",
        path: "/orders",
        tags: ["orders"],
        summary: "Create an order",
        security: [{bearerAuth: []}],
        middleware: [authenticate],
        request: {
          body: {
            required: false,
            content: {"application/json": {schema: OrderSchema}}
          }
        },
        responses: {
          200: {description: "Order", ...jsonContent(OrderSchema)}
        }
      }), async c => {
        const order = await c.req.json().catch(() => undefined) as {id?: string; userId?: string} | undefined;
        return c.json({id: order?.id ?? "o-1", userId: order?.userId ?? "u-1"}, 200);
      });

      app.doc("/doc", {
        openapi: "3.0.0",
        info: {title: "Hono benchmark API", version: "1.0.0"}
      });
      app.get("/docs", swaggerUI({url: "/doc"}));

      serve({
        fetch: app.fetch,
        port: 3000
      });
    });
    ```


## Reading the numbers honestly

- **Express and NestJS report higher throughput/MB with fewer requests.** Their responses carry more headers, so the
  same request count moves more bytes. Bytes per second is not a quality signal; requests per second and latency are.
- **The single-route spread is modest.** Among the plain implementations, the range is roughly 353k vs 197k requests/s
  — about 1.8×. At this level, framework choice is rarely what limits an application; your database calls and payload
  sizes are.
- **Clustering flattens differences.** With four workers per container, per-request CPU cost is divided by four, so
  absolute numbers are container-shaped. Compare ratios, not absolute request counts.
- **`@typeix/router` and `@typeix/resty` are not rivals.** Resty is the full framework built on the same router; both
  are near the top of the plain rows here — router at about 353k against resty's 346k, and resty's secured variants
  land at about 172k with Swagger and 171k without, both with 14 routes and guards.
- **The secured rows measure a different workload.** They cycle through all 14 operations across 8 routes, including
  guarded POST/PUT/PATCH/DELETE requests and JWT verification, so NestJS Express falls from about 197k on
  `GET /` to 86k without Swagger and 85k with it, hono from about 298k to 87k (jwt) and 81k (jwt/swagger), while
  Typeix resty falls from about 346k to 171k (security) and 172k (security/swagger). Compare the secured rows with
  each other rather than with the single-route rows.
- **Numbers drift between runs.** The whole table moves up or down together as container and host load changes;
  compare rows within one run, not against previous runs. Each cell reports the median of three measured rounds with
  the min–max range in parentheses, so a wide range means the host was noisy during that implementation's run.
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
