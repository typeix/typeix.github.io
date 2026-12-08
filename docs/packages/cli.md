---
template: main.html
title: CLI
description: >-
  The Typeix CLI: every command and option — new, add, update, remove, generate, build, start and info —
  plus aliases, the schematic list, and what each flag does.
---
# CLI

`@typeix/cli` initialises, generates, builds and runs a Typeix application. The binary is `typeix`.

## Installation

```bash
npm install -g @typeix/cli
```

## Requirements

- Node.js `^26.0.0`

## Commands

| Command | Alias | Arguments | Purpose |
|---|---|---|---|
| `new` | `n` | `[name]` | scaffold an application |
| `add` | `a` | `<package>` | install a package into the project |
| `update` | `u` | `<package>` | update one package |
| `remove` | `r` | `<package>` | uninstall a package |
| `generate` | `g` | `<schematic> [name] [path]` | run a schematic |
| `start` | – | – | run the application |
| `build` | – | – | compile the application |
| `info` | – | – | print environment details |

Global options: `-v, --version` prints the version, `-h, --help` prints usage.

### `typeix new`

```bash
typeix new my-app
typeix new my-app -l js
```

| Option | Default | Meaning |
|---|---|---|
| `--directory [directory]` | the name | destination directory |
| `-p, --package-manager [manager]` | – | `npm`, `yarn` or `pnpm` |
| `-l, --language [language]` | `ts` | `ts` or `js` |
| `--tpx-version [version]` | the CLI's own version | the `@typeix/*` version written into the project |
| `-c, --collection [name]` | `@typeix/schematics` | schematic collection |
| `-s, --skip-install` | `false` | scaffold without installing |
| `-g, --skip-git` | `false` | do not initialise a git repository |
| `-d, --dry-run` | `false` | report actions without writing |

### `typeix generate`

```bash
typeix generate controller users
typeix generate service billing --flat
```

| Option | Meaning |
|---|---|
| `-p, --project [project]` | project to generate into |
| `--flat` | generate without a folder per element |
| `--spec` / `--no-spec` | force or suppress the spec file |
| `-c, --collection [name]` | schematic collection |
| `-d, --dry-run` | report actions without writing |

`typeix generate --help` lists the six element generators with their aliases:

| `--help` name | Alias |
|---|---|
| `application` | `application` |
| `controller` | `ctl` |
| `interceptor` | `int` |
| `module` | `mdl` |
| `provider` | `prv` |
| `service` | `srv` |
| `class` | `cls` |
| `decorator` | `dec` |
| `library` | `lib` |
| `sub-app` | `sub` |
| `angular-app` | `ng` |

Those eleven are the whole collection — [`@typeix/schematics`](schematics.md) ships nothing else, so an
unknown name fails with `Invalid schematic "<name>"`.

`library`, `sub-app` and `angular-app` are workspace generators. The first two record themselves in
`typeix-cli.json` under `projects`; `angular-app` delegates to `@schematics/angular`, which you install
in the project that needs the client:

```bash
typeix generate class money
typeix generate decorator cached
typeix generate library shared      # libs/shared, registered in projects
typeix generate sub-app admin       # apps/admin, registered in projects
npm i -D @schematics/angular
typeix generate angular-app web
```

Once `projects` is non-empty, `typeix generate` asks which project to target unless you pass
`--project <name>` — that prompt is how a monorepo routes a generator to the right `sourceRoot`.

### `typeix generate interceptor`

An interceptor has two shapes. `request` is the default; pass `--type=method` for the other:

```bash
typeix generate interceptor auth                 # a RequestInterceptor
typeix generate interceptor tracer --type=method # a method interceptor
```

### `typeix build`

```bash
typeix build
typeix build --watch
typeix build --webpack
```

| Option | Default | Meaning |
|---|---|---|
| `-p, --path [path]` | current directory | project or `tsconfig` to build |
| `-w, --watch` | `false` | rebuild on change |
| `--webpack` | `false` | compile with webpack instead of `tsc` |
| `--webpackPath [path]` | – | a webpack configuration |
| `--preserveWatchOutput` | `false` | keep the previous watch output on screen |
| `--file [filePath]` | `dist/bootstrap.js` | the entry the build targets |

### `typeix start`

Accepts every `build` option, plus:

| Option | Default | Meaning |
|---|---|---|
| `-d, --debug [hostport]` | – | run under `--inspect` |
| `-e, --exec [binary]` | `node` | the interpreter to run with |

`typeix start --watch` is what the generated `start:dev` script wraps, piped through `npx pino-pretty`
so the log is readable. `--webpack` produces one bundle, which is what a Lambda deployment wants.

### `typeix add` / `update` / `remove`

```bash
typeix add @typeix/resty-kafka
typeix update @typeix/resty
typeix remove lodash
```

| Command | Extra option | Meaning |
|---|---|---|
| `add` | `-d, --dry-run` | report without installing |
| `update` | `-f, --force` | reinstall instead of updating |
| `update` | `-d, --dry-run` | report without installing |
| `remove` | `-d, --dry-run` | report without uninstalling |

They shell out to the project's package manager, so the lockfile stays the one the project uses.

### `typeix info`

Prints the Node version, the package manager and the Typeix packages of the current project. Useful in
a bug report.

## Create a project

```bash
typeix new project-name
cd project-name
npm run start:dev
```

The generated project carries `start`, `start:dev`, `start:debug`, `start:prod`, `build`, `lint`,
`format`, `test`, `test:watch`, `test:cov`, `test:debug` and `test:e2e`.

See [Getting started](../documentation/getting-started.md) for the generated layout.

## What it delegates to

| Concern | Package |
|---|---|
| scaffolding and generation | [`@typeix/schematics`](schematics.md) |
| compilation and the dev loop | the project's own `typescript`, `ts-node`, or `--webpack` |
| the application itself | [`@typeix/resty`](resty.md) |
