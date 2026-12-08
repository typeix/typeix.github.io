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
| `sub-app` | an application inside a workspace, registered in `typeix-cli.json` |
| `library` | a shared library under `libs/<name>`, registered in `typeix-cli.json` |
| `angular-app` | an Angular client, delegated to `@schematics/angular` |
| `module` | a `@Module()` class |
| `controller` | a `@Controller()` class |
| `service` | an injectable service, added to a module's `providers` |
| `provider` | a provider |
| `interceptor` | a request or method interceptor (`--type=request|method`) |
| `class` | a plain class — no decorator, no module declaration |
| `decorator` | a method decorator built on `createMethodDecorator` |

An `interceptor` defaults to `request`; `--type=method` generates the method shape instead:

```bash
typeix generate interceptor auth
typeix generate interceptor tracer --type=method
```

### Workspace generators

`sub-app` and `library` write into a workspace and record themselves in `typeix-cli.json`:

```json
{
  "collection": "@typeix/schematics",
  "sourceRoot": "src",
  "monorepo": true,
  "projects": {
    "admin": {"type": "application", "root": "apps/admin", "sourceRoot": "apps/admin/src", "entryFile": "bootstrap.ts"},
    "shared": {"type": "library", "root": "libs/shared", "sourceRoot": "libs/shared/src", "entryFile": "index.ts"}
  }
}
```

That `projects` map is what the CLI reads to offer a project choice for `typeix generate` and to
resolve a project's `sourceRoot`. A tree without `typeix-cli.json` still gets the files — registration
is skipped, not invented.

### The Angular client

`angular-app` delegates to `@schematics/angular`, which is **not** a dependency of this package — a
server-only project should not install Angular. Install it where you need the client:

```bash
npm i -D @schematics/angular
typeix generate angular-app web
```

Without it the generator stops with that instruction rather than a module stack.

## Usage

```bash
typeix generate controller users
ng generate @typeix/schematics:controller users
```

The CLI wraps the same collection, so the generator names and options are identical.
