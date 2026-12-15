---
template: main.html
title: Modules
description: >-
  The @typeix/modules package: @Module metadata, the module dependency graph, imports, exports and ModuleInjector.
---
# Modules
Package provides Modules API with Dependency Injection. A module is a class annotated with a `@Module()` decorator.
The `@Module()` decorator provides metadata information to ModuleInjector, that makes use of to organize application
module dependency graph.

![Tree Traversal](../assets/module-object-tree.png){ align=left width=400 }
Injector uses deep-tree left traversal algorithm to create application module instances,
that means that deepest three objects are created first.

Objects would be created in order **A → C → E → D → B → H → I → G → F**.
If we illustrate that would look like:
```text
       A       H
     /   \     |
    C     E    I
     \   /     |
       D       G
       |      /
       B     /
        \   /
          F
```
You can easily extend application module decorator to provide custom metadata API in own projects,
due to large application graph application modules should be initialized once on application start or bootstrap time.

Resty builds on this package and adds `controllers`, `path` and `shared_providers`; see
[Resty modules](../documentation/rest/modules.md) for those details.

Installing:
```bash
npm i @typeix/modules @typeix/di --save
npm i @types/node typescript --save-dev
```
## Decorators
`@Module()` decorator contains metadata information of import modules, export providers and providers to be created.

- `imports` — can only contain modules or module imports
- `exports` — providers to be exported which are created or imported at module creation
- `providers` — list of providers that are created at module creation
- `shared_providers` — providers built **once** on the shared injector, so every module of the application
  resolves them. Any module may declare them; since 9.6.1 the root module is no longer the only place that
  can publish something globally. See [Shared providers from any module](#shared-providers-from-any-module).

```ts
export interface IModuleMetadata {
  imports?: Array<Function | IProvider>;
  exports?: Array<Function | IProvider>;
  providers: Array<Function | IProvider>;
  shared_providers?: Array<Function | IProvider>;
}
```
Extending module decorator in custom projects can be done as following:
```ts
import {Module as AModule, IModuleMetadata as AIModuleMetadata} from "@typeix/modules";

export interface IModuleMetadata extends AIModuleMetadata {
    controllers?: Array<Function | IProvider>;
    path?: string;
}

export function Module(config: IModuleMetadata): ClassDecorator {
    if (!isArray(config.exports)) {
        config.exports = [];
    }
    return AModule(config);
}
```

## Usage
Once created asynchronously modules can be accessed via ModuleInjector, in example we can see that `ApplicationModuleD`
create providers AService and BService and exports them to other modules, what that means is
that same object reference will be provided to `ApplicationModuleC` or module with imports `ApplicationModuleD`,
however `ApplicationModuleB` will receive same instance of service `BService` but `AService` will be newly created object
since is defined as provider in `providers: [AService]`

```ts
import {Module, ModuleInjector} from "@typeix/modules";
import {Injector, Injectable, Inject} from "@typeix/di";

@Injectable()
class AService {
}

@Injectable()
class BService {
  @Inject() aService: AService;
  doWhatever() {}
}

@Module({
  providers: [AService, BService],
  exports: [AService, BService]
})
class ApplicationModuleD {
  @Inject() bService: BService;
  @Inject() aService: AService;
}
```
ApplicationModuleC implements ApplicationModuleD and BService, AService are same references exported from ApplicationModuleD.
```ts
@Module({
  imports: [ApplicationModuleD],
  exports: [AService, BService],
  providers: []
})
class ApplicationModuleC {
  @Inject() bService: BService;
  @Inject() aService: AService;
}
```
ApplicationModuleB implements ApplicationModuleC and BService is same reference however AService is new instance
of AService class, because it's provided as new provider on ApplicationModuleB.
```ts
@Module({
  imports: [ApplicationModuleC],
  providers: [AService]
})
class ApplicationModuleB {
  @Inject() bService: BService;
  @Inject() aService: AService;
}

```

Exported providers of an imported module are bound **before** the importing module's own providers are constructed,
so a provider declared in `providers` can inject a provider exported by an imported module. When the importing module
also declares the same token itself, the local declaration wins.


## ModuleInjector
!!! note "Mutable providers"
    By default all providers are immutable, however you can define mutable provider keys.
    If provider is not mutable, and you are trying to create new instance of same provider on current ModuleInjector instance,
    injector will throw error.

### Async
Since version 8.x default Injector behavior is converted to async API, if you want to use sync api you need to use
`ModuleInjector.Sync.createAndResolve`  difference is that Async API supports Async providers,
it's allowed to use of async/await in factory and return Promises in value provider!

`ModuleInjector.createAndResolve(Class, sharedProviders)` special sharedProviders property will create all providers
which are provided and visible to all modules, however if module have same provider provided in `providers` module metadata,
new instance will be delivered to that module.
```ts
class ModuleInjector {
    static createAndResolve(Class: Function | IProvider, sharedProviders: Array<Function | IProvider>, mutableKeys?: Array<any>): Promise<ModuleInjector>;
    get(Class: Function | IProvider): any;
    getInjector(Class: Function | IProvider): Injector;
    has(Class: IProvider | Function): boolean;
    remove(Class: Function | IProvider): boolean;
    getAllMetadata(): Map<any, IModuleMetadata>;
    createAndResolveSharedProviders(providers: Array<Function | IProvider>): Promise<Injector>;
    createAndResolve(Class: Function | IProvider, mutableKeys?: Array<any>): Promise<Injector>;
}
```


Once modules are created by ModuleInjector all objects and references can be accessed via API
```ts
const injector = await ModuleInjector.createAndResolve(ApplicationModuleB);
```

### Sync API
Sync api is accessible via `ModuleInjector.Sync.createAndResolve(Class, sharedProviders)` or by simply importing `SyncModuleInjector`
```ts
class SyncModuleInjector {
    static createAndResolve(Class: Function | IProvider, sharedProviders: Array<Function | IProvider>, mutableKeys?: Array<any>): SyncModuleInjector;
    get(Class: Function | IProvider): any;
    getInjector(Class: Function | IProvider): SyncInjector;
    has(Class: IProvider | Function): boolean;
    remove(Class: Function | IProvider): boolean;
    getAllMetadata(): Map<any, IModuleMetadata>;
    createAndResolveSharedProviders(providers: Array<Function | IProvider>): SyncInjector;
    createAndResolve(Class: Function | IProvider, mutableKeys?: Array<any>): SyncInjector;
}
```

In following example we can see sync api usage:
```ts
const injector = ModuleInjector.Sync.createAndResolve(ApplicationModuleB);
const dModule: ApplicationModuleD = injector.get(ApplicationModuleD);
const cModule: ApplicationModuleC = injector.get(ApplicationModuleC);
const bModule: ApplicationModuleB = injector.get(ApplicationModuleB);
bModule.myAction();
const bModuleInjector = injector.getInjector(ApplicationModuleB);
const bService = bModuleInjector.get(BService);
bService.doWhatever();
```
In example above injected service references are evaluated as true
```ts
const dModuleInjector = injector.getInjector(ApplicationModuleD);
const cModuleInjector = injector.getInjector(ApplicationModuleC);
const bModuleInjector = injector.getInjector(ApplicationModuleB);

bModuleInjector.get(BService) === cModuleInjector.get(BService)
bModuleInjector.get(BService) === dModuleInjector.get(BService)

cModuleInjector.get(AService) === dModuleInjector.get(AService)
bModuleInjector.get(AService) != cModuleInjector.get(AService)
bModuleInjector.get(AService) != dModuleInjector.get(AService)
```

## Injector API

Both `ModuleInjector` and `ModuleInjector.Sync` extend the same base and expose:

| Method | Behaviour |
|---|---|
| `get(Class)` | the module instance |
| `getInjector(Class)` | the `Injector` that owns the module, `undefined` when unknown |
| `has(Class)` | is the module initialised |
| `remove(Class)` | destroys the module injector, returns `false` for a module that was never initialised |
| `getAllMetadata()` | `Map<moduleClass, IModuleMetadata>` of every initialised module |
| `createAndResolve(Class, sharedInjector, mutableKeys?)` | initialise a module |
| `createAndResolveSharedProviders(providers)` | build the shared injector |

Two details that matter:

- **`remove()` returns `false` instead of throwing** when the module was never initialised. It used to dereference
  `undefined` and throw a `TypeError`.
- **`getAllMetadata()` returns a copy.** Clearing or mutating the returned `Map` does not affect the injector. All
  internal consumers only iterate it.

## How imports and exports are resolved

`processImportsAndExports` walks `imports` depth first, initialises each module once, then re-exports what the imported
module lists in `exports` by binding the exported token to the resolved instance:

```ts
providers = shiftLeft(providers, verifyProviders(exportedConfig.exports).map(exportedProvider => ({
  provide: exportedProvider.provide,
  useValue: this.getInjector(importedProvider).get(exportedProvider.provide)
})));
```

`shiftLeft` merges two provider lists keeping `source` precedence, so a locally declared provider always wins over an
exported one with the same token. `shiftRight` does the same but puts `source` last. Both use a `Set` for the token
comparison, so merging is linear instead of quadratic.

A module can only export what it declares itself. Re-exporting an import requires listing it in `exports` explicitly.

## Bootstrap contributors

A package that adds a feature to the graph needs somewhere to publish what it built. Before 9.6.1 a
package wrote a metadata key of its own and hoped a transport read it; `@typeix/resty-security` did exactly
that with `APPLICATION_INTERCEPTOR_FACTORIES`. Bootstrap contributors replace that with one channel owned
by this package.

`@typeix/modules` **carries** the contributions, it does not interpret them — a transport decides what an
entry means.

```ts
import {addBootstrapContributors, IBootstrapContext, IBootstrapContribution} from "@typeix/modules";

const contributor = (context: IBootstrapContext): IBootstrapContribution => ({
  providers: [MyService],
  interceptors: [{provide: GuardChain, useValue: new GuardChain(context.injector)}]
});

export function MyFeature(config: FeatureConfig): ClassDecorator {
  return target => {
    addBootstrapContributors(target, {after: [contributor]});
  };
}
```

### The two phases

| phase | when | what it may use |
|---|---|---|
| `before-graph` | after the declared shared providers are built, before any module injector exists | configuration only — `context.injector` is `undefined` |
| `after-graph` | once the whole import graph is built | anything: scan controllers, read what the application declared, publish on `context.shared` |

A contributor that needs application services therefore has to be `after-graph`. That is why the security
chain moved to that phase: the authenticator factory resolves providers from the graph.

`context` carries `phase`, `shared` (the injector every module injector descends from — the only place a
value is visible everywhere), `isSync`, `rootClass`, `config` (opaque, handed in by the transport that
builds the graph — `@typeix/resty` passes its `ServerConfig`, and this package never reads it), plus
`moduleInjector` and `injector`, both `undefined` in `before-graph`.

### Reading contributions back

```ts
import {collectBootstrapContributors, getBootstrapContributors, providersOf, interceptorsOf} from "@typeix/modules";

getBootstrapContributors(Application, "after-graph");   // one class, one phase
collectBootstrapContributors(Application, "after-graph"); // the whole graph, dependencies first
providersOf(contribution);      // the providers, whichever form was returned
interceptorsOf(contribution);   // what a transport consumes; empty for a bare array
```

`collectBootstrapContributors` walks **dependencies first**, which is what makes an override possible: a
token contributed by an imported module is installed before the one contributed by the module importing
it, so the application — the last module visited — ends up owning the binding.

A contributor may also return a **bare provider array** instead of the object form, or return nothing and
publish by writing to `context.shared` itself.

!!! warning "The synchronous injector cannot await"

    `SyncModuleInjector` has no way to await a contribution, and silently storing a `Promise` is worse
    than refusing the boot — so `isThenable` is checked and an async contribution under the sync injector
    fails the boot rather than binding a promise.

## Shared providers from any module

Until 9.6.1 the root module was the only place that could publish something globally. Now **any** module
in the import graph may declare `shared_providers`, and importing the module is enough for the provider to
be built on the shared injector where every module injector resolves it:

```ts
@Module({
  shared_providers: [AuditService]
})
export class AuditModule {}
```

`collectSharedProviders` walks the graph and deduplicates by token. Three rules, all verified:

- **Order is dependencies first**, the same order the walk uses. Each entry is resolved with no dependency
  list of its own, because a shared provider may inject a shared provider declared in a module it imports.
- **The identical declaration repeated is not a conflict** — it is deduplicated. That is what lets a
  transport keep passing the root list while the graph declares it too.
- **Two modules declaring different providers for one token fail the boot**, naming both:

  ```text
  Shared provider AuditService is declared in both AuditModule and FeatureModule, remove one of them
  ```

  A duplicate global binding is nearly always a mistake, and it is far cheaper to read in a boot message
  than to debug a value that is silently the wrong instance.

!!! note "The walk is transitive"

    `walkModuleGraph` follows `imports` only, and only through classes that carry `@Module` metadata. A
    module nothing imports is never visited, so its `shared_providers` are never collected — and a
    conflicting declaration in it therefore does not throw. If a shared provider seems to have vanished,
    check that the module is reachable from the root.

Declarations win over the explicit list a transport passes to `createAndResolveSharedProviders`, because
`createAndResolve` never overwrites a token that is already bound.

## Boot cost

Measured on Node 26, a root importing N feature modules that each declare one provider and export it:

| imports | boot |
|---|---|
| 50 | 0.14 ms |
| 100 | 0.25 ms |
| 200 | 0.48 ms |
| 400 | 1.20 ms |

Near linear. A realistic application with under 100 modules boots in well under a millisecond, so module-level
injection is not a bottleneck.

`createAndResolveSharedProviders` resolves shared providers **sequentially**. That is required for dependency order,
not an oversight.
