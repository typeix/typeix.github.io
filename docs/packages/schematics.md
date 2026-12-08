---
template: main.html
title: Schematics
description: >-
  The @typeix/schematics generators behind the Typeix CLI: application, module, controller, service and more.
---
# Schematics

Angular-style schematics that scaffold Typeix code. These are the generators used by
[`@typeix/cli`](cli.md), and they can also be run directly with the Angular CLI tooling or programmatically.

## Installation

```shell
npm install -g @typeix/schematics
```

## Generators

| Name | Produces |
|---|---|
| `application` | a new application |
| `controller` | a `@Controller()` class |
| `interceptor` | a request or method interceptor (`--type=request|method`) |
| `module` | a `@Module()` class |
| `provider` | a provider |
| `service` | an injectable service |

Those six are the whole collection today: a name outside it fails with
`Invalid schematic "<name>". Please, ensure that "<name>" exists in this collection.`

An `interceptor` defaults to `request`; `--type=method` generates the method shape instead:

```bash
typeix generate interceptor auth
typeix generate interceptor tracer --type=method
```

## Usage

```bash
typeix generate controller users
ng generate @typeix/schematics:controller users
```

The CLI wraps the same collection, so the generator names and options are identical.
