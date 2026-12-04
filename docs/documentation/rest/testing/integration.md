---
template: main.html
title: Integration Testing
description: >-
  Integration test a resty application against the real router with fakeHttpServer and FakeServerApi.
---

# Integration testing
Unlike unit testing, which focuses on individual modules and classes,
integration testing covers the interaction of classes and modules.

Resty ships `fakeHttpServer`, which boots the real module graph and router without binding a socket, so an integration
test exercises the same route registration and handler pipeline as production.

In the following example we will write a test which starts a fake server and executes `GET /`
and compare the result that is actually sent to the client:
```ts
import {fakeHttpServer, FakeServerApi} from "@typeix/resty";
import {ApplicationModule} from "@app/application.module";

describe("Home controller", () => {
  let fakeServer: FakeServerApi;

  beforeEach(async () => {
    fakeServer = await fakeHttpServer(ApplicationModule);
  });

  test("GET /", async () => {
    const result = await fakeServer.GET("/");

    expect(result.getStatusCode()).toEqual(200);
    expect(result.getBody().toString()).toContain("Home page example");
  });
});
```

`fakeServer` exposes a method per HTTP method (`GET`, `POST`, `PUT`, `PATCH`, `DELETE`, ...). Each accepts a path,
optional headers and an optional body, and returns a `FakeServerResponse` with `getBody()`, `getStatusCode()`,
`getHeader(name)` and `getHeaders()`.

Use `fakeHttpServer(ApplicationModule, {mockProviders: [...]})` to replace a provider in the application graph for the
test. It uses the same `pipeServer` path, so feature packages such as websockets and GraphQL can be tested against the
same application instance.
