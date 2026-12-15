---
template: main.html
title: Writing Tests
description: >-
  Test your resty application with jest: unit tests through the injector, integration tests against
  a real HTTP server, transport tests, security tests and deterministic concurrency patterns.
---
# Writing Tests

Typeix uses [Jest](https://jestjs.io/) as its test runner. The framework is designed so tests can
exercise the same code path a production request uses while keeping each test isolated and fast.

## Unit tests through the injector

A controller, service or interceptor is just a class resolved by the injector. Override its
dependencies with `useValue` or `useFactory` and call it directly.

```ts
import {Injector} from "@typeix/resty";
import {HomeController} from "@app/controllers/home.controller";
import {TemplateEngine} from "@app/components/templating-engine.service";

describe("Home controller", () => {
  it("renders the home page", async () => {
    const templateEngine = {compileAndRender: jest.fn()};
    const injector = await Injector.createAndResolve(HomeController, [
      {provide: TemplateEngine, useValue: templateEngine}
    ]);
    const controller = injector.get(HomeController);

    await controller.actionIndex();

    expect(templateEngine.compileAndRender).toHaveBeenCalledWith("home_id", expect.any(Object));
    injector.destroy();
  });
});
```

Use `Injector.Sync.createAndResolve` when the test does not involve async providers. Destroy injectors
in `afterEach` when a suite creates many of them.

To test DI guarantees directly, create a child scope the same way the router does:

```ts
const parent = await Injector.createAndResolve(SharedConfig, [SharedConfig]);
const first = await Injector.createAndResolveChild(parent, RequestState, [RequestState]);
const second = await Injector.createAndResolveChild(parent, RequestState, [RequestState]);

expect(first.get(RequestState)).not.toBe(second.get(RequestState));
expect(first.get(SharedConfig)).toBe(parent.get(SharedConfig));

first.destroy();
second.destroy();
parent.destroy();
```

## Integration tests against a real HTTP server

Integration tests must prove the same route registration, request injection, interceptor chain,
serialization and scope cleanup as production. Boot the real application on an ephemeral loopback
port:

```ts
import {createServer, request as httpRequest} from "http";
import {AddressInfo} from "net";
import {pipeServer} from "@typeix/resty";
import {ApplicationModule} from "@app/application.module";

async function boot() {
  const server = createServer();
  await pipeServer(server, ApplicationModule);
  await new Promise<void>(resolve => server.listen(0, "127.0.0.1", resolve));
  const port = (server.address() as AddressInfo).port;
  return {server, port};
}

function send(port: number, path: string): Promise<{status: number; body: string}> {
  return new Promise((resolve, reject) => {
    const req = httpRequest({host: "127.0.0.1", port, path, method: "GET", agent: false}, res => {
      let body = "";
      res.on("data", chunk => body += chunk);
      res.on("end", () => resolve({status: res.statusCode as number, body}));
    });
    req.on("error", reject);
    req.end();
  });
}

describe("Home endpoint", () => {
  it("answers GET /", async () => {
    const {server, port} = await boot();
    try {
      const response = await send(port, "/");
      expect(response.status).toBe(200);
      expect(response.body).toContain("Home page example");
    } finally {
      await new Promise<void>(resolve => server.close(() => resolve()));
    }
  });
});
```

The real server is required: it exercises HTTP parsing, router method matching, request/response
binding, response serialization and `response.finish` cleanup. Use `pipeGraphQL`, `pipeSwagger`,
`pipeWebSocket`, `pipeStomp`, `pipeGrpc`, `pipeKafka`, `pipeBullMQ` or `pipeAI` on that same server
when testing those transports.

If a test creates keep-alive connections, close the agent or call `server.closeAllConnections()`
before `server.close()` so the suite does not hang.

## Testing request isolation

A request-scoped provider declared in `@Controller({providers: [...]})` must be visible to that
request's controller and interceptors, and invisible to every other request. Force overlap with a
barrier instead of relying on timing:

```ts
import {deferred, barrier} from "./helpers";

@Injectable()
class RequestState {
  id = "";
}

@Controller({path: "/isolation", providers: [RequestState]})
class IsolationController {
  @Inject() state: RequestState;

  @GET("/echo")
  async echo(@Query() query: any): Promise<object> {
    this.state.id = String(query.id);
    await gate.wait();
    return {id: this.state.id};
  }
}
```

Send 20 or more requests concurrently, hold them at the barrier, then verify each response carries its
own id. Run the same scenario for distinct tenants and for a failing request next to a healthy one.

## Testing security

Rules can be tested without a server with `buildGuards`:

```ts
import {buildGuards, identityOf} from "@typeix/resty-security";

const guards = buildGuards(g => g
  .match("/articles", "may('article:write')", ["POST"])
  .anyRequest("identified()"));

const editor = identityOf({name: "ada", grants: ["ROLE_EDITOR", "article:write"]});
expect(guards.allows({path: "/articles", method: "GET"}, editor).allowed).toBe(true);
```

Prove the wiring with a real server: start `pipeServer` with `@SecurityConfiguration`, send real HTTP
requests and assert `401` for anonymous callers, `403` for authenticated callers without the grant,
`200` for granted callers, and that a guarded malformed body never reaches `@Body()` parsing. Test
expired `expiresAt` identities and throwing credential checkers explicitly — both must be treated as
unauthenticated. See [Security Testing](security-testing.md).

## Testing transports

- **WebSocket / Socket.IO / STOMP:** open real client connections, exchange messages concurrently,
  assert each connection sees only its own state, and verify the connection injector is cleared after
  close/disconnect.
- **gRPC:** start a real gRPC server on an ephemeral port and call it with a generated client.
- **Kafka:** use the package's `MemoryBroker` transport and wait for processed records with `waitFor`.
- **BullMQ:** use `MemoryQueueTransport`; test job/worker/singleton scope and retries.
- **AWS Lambda:** invoke the exported handler directly with gateway proxy events; the adapter has no
  listening socket.

Always close servers, clients and agents in `finally`. Keep tests deterministic with deferred promises,
barriers and seeded random inputs.
