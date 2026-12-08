---
template: main.html
title: Logger
description: >-
  The @typeix/logger package: a pino wrapper with level control, isLevelEnabled and development configuration.
---

# Logger

Resty comes with a built-in [Pino](https://github.com/pinojs/pino) logger wrapper which is used during application
bootstrapping such as displaying scanned routing info (i.e., system logging, bootstrap errors).

You can fully control the behavior of the logging system:

* disable logging entirely
* specify the log level of detail (e.g., display errors, warnings, debug information, etc.)
* customize the default logger by extending it
* create your own custom implementation, to log your own application-level events and messages.

For more advanced logging functionality, you can make use of any Node.js logging package, such
as [Winston](https://github.com/winstonjs/winston), to implement a completely custom, production grade logging system.

## Usage
```ts
import {Logger, LoggerOptions} from "@typeix/logger";

const options: LoggerOptions = {
    options: {
        level: "error"
    }
};
const logger = new Logger(options);
logger.info({id: 1, whatever: 2}, "Some nice custom message");
```

## Development configuration

`Logger.developmentConfig()` returns a pino options object that logs at `debug` and pipes through `pino-pretty`:

```ts
import {Logger} from "@typeix/logger";

new Logger({options: Logger.developmentConfig()});
```

`pino-pretty` is a dev dependency, so install it in the application that uses this configuration.

## Methods

`Logger` wraps the pino instance and returns `this`, so calls chain. `trace`, `debug`, `info`, `warn`, `error`,
`fatal` and `silent` all accept pino's `(obj?, msg?, ...interpolation)` arguments.

## `isLevelEnabled(level)`

```ts
if (logger.isLevelEnabled("debug")) {
  logger.debug(`Router.add ${path} for controller ${name} on method ${method}`);
}
```

Check this before building an expensive message on a hot path. A discarded log still costs the wrapper call plus pino's
own level check, and the template string is evaluated *before* the call — measured at ~1.1 µs per discarded `info`,
enough to matter when it runs once per route during boot.

`@typeix/resty`, `@typeix/resty-ws` and `@typeix/resty-socket-io` use it exactly this way: per-route registration is
logged at `debug`, with the level checked once per loop rather than once per item.

## `verifyLoggerInProviders(providers)`

A helper a package uses when it builds providers by hand: it **appends** a default `Logger` provider
(level `info`, via a factory) unless one is already present. It mutates the array in place and returns
`void` — do not assign its result:

```ts
import {verifyLoggerInProviders} from "@typeix/logger";

const providers: Array<Function | IProvider> = [MyService];
verifyLoggerInProviders(providers);      // providers now also carries Logger
```

An application rarely needs it — `pipeServer` already publishes a `Logger` on the shared injector. It
exists for a library that constructs its own module injector and cannot assume the host does.

## Log levels used by the framework

| Level | What you get |
|---|---|
| `info` | bootstrap summary, server listening |
| `debug` | one line per registered route and per socket controller |
| `error` | bootstrap failures |

Set `level: "debug"` to get the route registration lines back. At `info` they are no longer printed, which keeps
production boot output to a handful of lines instead of one per route.
