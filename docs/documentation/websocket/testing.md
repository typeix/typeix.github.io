---
template: main.html
title: WebSocket testing
description: >-
  Integration testing a @typeix/resty-ws controller: booting the application, driving a real socket,
  and the teardown that keeps a failed assertion from becoming a timeout.
---
# WebSocket testing

A websocket controller can be tested end to end against a real socket: boot the application the way
production does, connect a client, and assert on what arrives.

## Testing
You can fully do integration test for your implementation of sockets. `pipeWebSocket` must run after `pipeServer`,
because it reads the module injector stored on the root module class.
```ts
import {createServer} from "http";
import {pipeServer, RootModule} from "@typeix/resty";
import {pipeWebSocket, WebSocket} from "@typeix/resty-ws";

describe("WebSocket", () => {
  it("Integration test", async () => {

    @RootModule({
      shared_providers: [],
      controllers: [AppControllerSocket]
    })
    class WebSocketApplication {

    }

    const server = createServer();
    await pipeServer(server, WebSocketApplication);
    await pipeWebSocket(server, WebSocketApplication);

    return await new Promise((resolve) => {
      server.listen(0, () => {
        const address: AddressInfo = <AddressInfo>server.address();
        const ws = new WebSocket("ws://localhost:" + address.port + "/ws", {
          headers: {
            Authorization: "Basic " + Buffer.from("admin:admin").toString("base64")
          }
        });
        ws.on("open", () => ws.send(message));
        ws.on("message", data => messages.push(data.toString()));

        setTimeout(() => {
          expect(messages).toContain(message);
          ws.terminate();
          server.close();
          resolve(true);
        }, 1000);
      });
    });
  });
});
```


## The teardown that matters

`server.close()` waits for every connection, so a test that leaves a client open turns a failed
assertion into a timeout — the runner reports 20 s of waiting instead of the expectation that was
wrong. Two ways out, and the second is the one that reports the real failure:

```ts
finally {
  ws.close();                              // or ws.terminate()
  server.closeAllConnections();
  await new Promise(resolve => server.close(() => resolve()));
}
```

!!! warning "Do not let `close()` be the only teardown step"

    Close the client first, or call `closeAllConnections()` before `close()`. Only then does a wrong
    expectation report itself as a wrong expectation.

A fixed `setTimeout` is the other hazard: it makes a slow machine fail and a fast one waste time.
Prefer resolving on the event you are waiting for, with a timeout as the failure path.

## Next

- [Usage](usage.md) — the lifecycle and the options
- [Socket Events](events.md) — what a handler receives
- [Package reference](../../packages/resty-ws.md) — every export
