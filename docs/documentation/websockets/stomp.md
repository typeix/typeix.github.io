---
template: main.html
title: STOMP over WebSockets
description: >-
  STOMP is not built into Typeix: the supported websocket transports and how to use a broker instead.
---
# STOMP

Typeix does not ship a STOMP adapter. The supported websocket transports are:

- [`@typeix/resty-ws`](../../packages/resty-ws.md) — raw `ws` event controllers
- [`@typeix/resty-socket-io`](../../packages/resty-socket-io.md) — Socket.IO

If you need STOMP, run a broker such as ActiveMQ Artemis or RabbitMQ with its STOMP plugin and connect to it from the
application, rather than mounting STOMP on the resty server.
