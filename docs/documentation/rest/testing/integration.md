---
template: main.html
title: Integration Testing
description: >-
  Integration test a resty application against a real HTTP server through pipeServer and a real
  HTTP client.
---

# Integration testing

Unlike unit testing, which focuses on individual modules and classes, integration testing covers the
interaction of classes and modules through the real router and request pipeline.

Boot the real application on an ephemeral loopback port, send real HTTP requests and close the
server in `finally`:

```ts
import {createServer, request as httpRequest} from "http";
import {AddressInfo} from "net";
import {pipeServer} from "@typeix/resty";
import {ApplicationModule} from "@app/application.module";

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

describe("Home controller", () => {
  it("answers GET /", async () => {
    const server = createServer();
    await pipeServer(server, ApplicationModule);
    await new Promise<void>(resolve => server.listen(0, "127.0.0.1", resolve));
    const port = (server.address() as AddressInfo).port;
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

This exercises HTTP parsing, method matching, request/response injection, interceptor order,
response serialization and the `response.finish` scope cleanup that production relies on. Feature
packages mount on the same server with `pipeGraphQL`, `pipeSwagger`, `pipeWebSocket`, `pipeStomp`,
`pipeGrpc`, `pipeKafka`, `pipeBullMQ` or `pipeAI`.

For concurrent isolation tests, start at least 20 concurrent requests and synchronize them with a
barrier so they genuinely overlap, then assert each response contains only its own request state.
See [Isolation and Lifecycle](../../testing/isolation-and-lifecycle.md) for the barrier pattern and
the full scope model.
