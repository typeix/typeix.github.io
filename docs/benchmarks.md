---
template: main.html
title: Typeix Benchmarks
hide:
  - navigation
  - toc
description: >-
  Typeix benchmark results against Express, Fastify and NestJS on Node 26, plus the exact source code each framework ran.
---

# Benchmarks

I am not a fan of micro benchmarks, because real applications can be optimised on many layers. The plain
implementations below answer `GET /` returning `{"hello":"world"}`, while the five secured variants (with `security`
or `passport-jwt`, with or without `/swagger`) cycle through all 14 operations across 8 routes with guards, request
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
| `@typeix/router`                                  | ^10.2.0     | ✓      | 315680 (310400–315885) | 2.59 (2.54–2.63) | 44.20 (43.46–44.22) |
| `@typeix/resty`                                   | ^10.2.0     | ✓      | 315002 (309088–316339) | 2.54 (2.54–2.64) | 44.10 (43.28–44.29) |
| `express`                                         | ^5.3.0      | ✓      | 298477 (292904–319430) | 2.87 (2.50–3.04) | 55.81 (54.77–59.73) |
| `@nestjs/platform-fastify`                        | ^12.7.0     | ✓      | 294022 (292838–294246) | 2.82 (2.81–2.83) | 55.28 (55.05–55.32) |
| `fastify`                                         | ^5.12.9     | ✓      | 281355 (279691–283738) | 3.19 (3.15–3.20) | 52.90 (52.58–53.34) |
| `@typeix/resty` + security                        | ^10.2.0     | ✓      | 228035 (227514–232963) | 3.90 (3.81–3.91) | 33.75 (33.67–34.48) |
| `@typeix/resty` + security/swagger                | ^10.2.0     | ✓      | 220726 (220646–223853) | 4.04 (3.98–4.05) | 32.67 (32.65–33.13) |
| `@nestjs/platform-express`                        | ^12.7.0     | ✓      | 195325 (194726–198512) | 4.62 (4.55–4.65) | 49.23 (49.07–50.03) |
| `@nestjs/platform-fastify` + passport-jwt         | ^12.7.0     | ✓      | 110142 (108283–110979) | 8.59 (8.52–8.74) | 21.71 (21.34–21.87) |
| `@nestjs/platform-express` + passport-jwt         | ^12.7.0     | ✓      | 85573 (85312–86094)    | 11.19 (11.12–11.22) | 22.33 (22.27–22.47) |
| `@nestjs/platform-express` + passport-jwt/swagger | ^12.7.0     | ✓      | 85086 (85067–86310)    | 11.25 (11.09–11.26) | 22.21 (22.20–22.53) |

:fontawesome-brands-github: Source, harness and raw results: [typeix/benchmarks](https://github.com/typeix/benchmarks).
Each row comes from the matching file in `results/`; the first column is the module the harness forked.

## What is measured

The measured workload is deliberately trivial: one route, one small JSON object, no templating, no I/O. That isolates
the framework's own cost — route matching, dependency resolution, serialization — and keeps the comparison
like-for-like across eleven very different designs. The five secured variants cycle through all 14 operations across 8
routes on every request mix, with security guards and optional Swagger annotations, measuring the cost of carrying
those layers.

Every implementation is wrapped in the same cluster helper, so all eleven use every CPU in the container:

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

The full run is eleven implementations × (1 warm-up + 3 measured) rounds × 40 s, in a container pinned to the benchmark hardware:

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

    const API_TOKEN = process.env.API_TOKEN ?? "benchmark-api-token";

    const authenticator = {
      provide: DefaultAuthenticator,
      useFactory: () => new DefaultAuthenticator()
        .add(new TokenChecker(token =>
          token === API_TOKEN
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

=== "`@typeix/resty` + security"

    ```ts title="src/typeix-resty-security.ts"
    import {createServer} from "http";
    import {
      pipeServer, Controller, GET, POST, PUT, PATCH, DELETE, Body, PathParam, RootModule, Logger, Router
    } from "@typeix/resty";
    import {
      CurrentIdentity, DefaultAuthenticator, Guard, Identity, SecurityConfiguration, TokenChecker, identityOf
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

    const API_TOKEN = process.env.API_TOKEN ?? "benchmark-api-token";

    const authenticator = {
      provide: DefaultAuthenticator,
      useFactory: () => new DefaultAuthenticator()
        .add(new TokenChecker(token =>
          token === API_TOKEN
            ? identityOf({name: "bench", grants: ["ROLE_USER", "users:read", "users:write"]})
            : null
        ))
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


## Reading the numbers honestly

- **Express and NestJS report higher throughput/MB with fewer requests.** Their responses carry more headers, so the
  same request count moves more bytes. Bytes per second is not a quality signal; requests per second and latency are.
- **The single-route spread is modest.** Among the plain implementations, the range is roughly 316k vs 195k requests/s
  — about 1.6×. At this level, framework choice is rarely what limits an application; your database calls and payload
  sizes are.
- **Clustering flattens differences.** With four workers per container, per-request CPU cost is divided by four, so
  absolute numbers are container-shaped. Compare ratios, not absolute request counts.
- **`@typeix/router` and `@typeix/resty` are not rivals.** Resty is the full framework built on the same router; both
  are near the top of the plain rows here — router at about 316k against resty's 315k, and resty's security-only
  variant lands at about 228k with 14 routes and guards versus 221k with Swagger.
- **The secured rows measure a different workload.** They cycle through all 14 operations across 8 routes, including
  guarded POST/PUT/PATCH/DELETE requests and token or JWT verification, so NestJS Express falls from about 195k on
  `GET /` to 86k without Swagger and 85k with it, while Typeix resty falls from about 315k to 228k (security) and
  221k (security/swagger). Compare the secured rows with each other rather than with the single-route rows.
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
