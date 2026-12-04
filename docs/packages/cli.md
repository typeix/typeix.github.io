---
template: main.html
title: CLI
description: >-
  The Typeix CLI: scaffold a project, generate code, build, run and inspect a Typeix application.
---
# CLI

The Typeix CLI is a command-line interface tool that helps you to initialize, develop, and maintain
your Typeix applications.

## Installation

```shell
npm install -g @typeix/cli
```

## Requirements

- Node.js `^26.0.0`

## Commands

The binary is `typeix`:

```bash
typeix new my-app        # scaffold a new application
typeix generate <name>   # run a schematic, e.g. controller, service, module
typeix add <library>     # add a library to the project
typeix remove <library>  # remove a library
typeix update            # update dependencies
typeix build             # build the project
typeix start             # start the project
typeix info              # print environment information
```

`typeix generate` delegates to [`@typeix/schematics`](schematics.md), which provides the
`application`, `sub-app`, `library`, `module`, `controller`, `service`, `provider`, `class`,
`decorator` and `interceptor` generators.

## Create a project

```bash
typeix new project-name
cd project-name
typeix start --watch
```

For a JavaScript project, pass `-l js`:

```bash
typeix new project-name -l js
```

See [Getting started](../documentation/getting-started.md) for the generated project layout.
