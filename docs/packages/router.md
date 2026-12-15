---
template: main.html
title: Router
description: >-
  The @typeix/router package: http, https and http2 routing, param captures, error handlers and route matching.
---

# Router

Typeix Router is a very fast lightweight wrapper around Node.js http, https, http2 servers, which supports dynamic
routing, regex name capturing in route definitions, error handling on each route (global, local error handlers).

Versions from 6.x are not compatible with prior versions, the router works with http, https and http2 protocols.

Installing:
```bash
npm i @typeix/di @typeix/router --save
npm i @types/node --save-dev
```

Resolved or matched route will be delivered in route handler
```ts
interface IResolvedRoute {
  params: { [key: string]: string };
  headers: { [key: string]: any };
  url: URI;
  path: string;
  method: string;
  /** the registered IRoute instance that matched, stable across requests */
  rule?: IRoute;
  /** configured route template, e.g. "/users/<id>" */
  template?: string;
}
```
Router API:
```ts
class Router {
    static parseURI(path: string, headers: { [key: string]: any; }, defaultHost?: string): URI;
    addRules(rules: Array<IRouteConfig>): void;
    addRule(Class: TRoute, config?: IRouteConfig): void;
    pipe(server: Server): Server;
    get(path: string, handler: IRouteHandler): this;
    head(path: string, handler: IRouteHandler): this;
    post(path: string, handler: IRouteHandler): this;
    put(path: string, handler: IRouteHandler): this;
    delete(path: string, handler: IRouteHandler): this;
    connect(path: string, handler: IRouteHandler): this;
    options(path: string, handler: IRouteHandler): this;
    trace(path: string, handler: IRouteHandler): this;
    patch(path: string, handler: IRouteHandler): this;
    onError(path: string, handler: IRouteHandler): this;
}
```

## Defining Routes
Creating routes can be done via REST method api or via addRules, dynamic router can be implemented via addRule
but requires implementation of custom RouteRule.

```ts
import {Router, Injector} from "@typeix/router";
import {createServer, IncomingMessage, ServerResponse} from "http";
import {readFileSync} from "fs";

const router: Router = Injector.Sync.createAndResolve(Router, []).get(Router);

router.get("/", (injector: Injector, route: IResolvedRoute) => {});
router.post("/api/users", (injector: Injector, route: IResolvedRoute) => {});
router.get("/api/users", (injector: Injector, route: IResolvedRoute) => {});
router.get("/api/users/<id:(\\d+)>", (injector: Injector, route: IResolvedRoute) => {
    return {
        id: route.params.id,
        name: "Igor"
    }
});
router.patch("/api/users/<id:(\\d+)>", async (injector: Injector, route: IResolvedRoute) => {
    const request = injector.get(IncomingMessage);
    return {
        id: route.params.id,
        name: "Igor"
    }
});
router.get("/favicon.ico", (injector: Injector, route: IResolvedRoute) => {
    const response = injector.get(ServerResponse);
    response.end(readFileSync("./public/favicon.ico"));
});
```

## Error Handling
If any errors is thrown in route handler, router will forward exception to internal route handler.
When no matching `onError` route is found, the response keeps the original error status: a `RouterError` answers
with its own code and any other thrown error answers **500**. A failed error-route lookup no longer overwrites that
status with a 404.
```ts
import {Router, Injector} from "@typeix/router";
import {createServer, IncomingMessage, ServerResponse} from "http";

const router: Router = Injector.Sync.createAndResolve(Router, []).get(Router);

router.get("/",  (injector: Injector, route: IResolvedRoute) => {});
router.post("/api/users",  (injector: Injector, route: IResolvedRoute) => {});
router.get("/api/users",  (injector: Injector, route: IResolvedRoute) => {});
router.get("/api/users/<id:(\\d+)>", (injector: Injector, route: IResolvedRoute) => {});
router.patch("/api/users/<id:(\\d+)>", (injector: Injector, route: IResolvedRoute) => {});

router.onError("/api/(.*)", (injector: Injector, route: IResolvedRoute) => {
    const response = injector.get(ServerResponse);
    return {...route, handler: "[Function handler]", statusCode: response.statusCode};
});

router.onError("(.*)", (injector: Injector, route: IResolvedRoute) => {
    return "GLOBAL HANDLER";
});

const server = router.pipe(createServer());
server.listen(4000);
```

## Supported Servers
Router supports all implemented servers in Node.js however http2 is implemented via http2 compatibility API
`Http2ServerRequest, Http2ServerResponse`.

### HTTP

```ts
import {Router, Injector} from "@typeix/router";
import {createServer, IncomingMessage, ServerResponse} from "http";

const router: Router = Injector.Sync.createAndResolve(Router, []).get(Router);
router.get("/", (injector: Injector, route: IResolvedRoute) => {
    const request = injector.get(IncomingMessage);
    const response = injector.get(ServerResponse);
});

const server = router.pipe(createServer());
server.listen(4000);
```

### HTTPS

```ts
import {Router, Injector} from "@typeix/router";
import {createServer, IncomingMessage, ServerResponse} from "https";
import {readFileSync} from "fs";

const router: Router = Injector.Sync.createAndResolve(Router, []).get(Router);
router.get("/", (injector: Injector, route: IResolvedRoute) => {
    const request = injector.get(IncomingMessage);
    const response = injector.get(ServerResponse);
});

const options = {
    key: readFileSync('localhost-privkey.pem'),
    cert: readFileSync('localhost-cert.pem')
};

const server = router.pipe(createServer(options));
server.listen(4000);
```

### HTTP2

```ts
import {Router, Injector} from "@typeix/router";
import {createServer, Http2ServerRequest, Http2ServerResponse} from "http2";
import {readFileSync} from "fs";

const router: Router = Injector.Sync.createAndResolve(Router, []).get(Router);
router.get("/", (injector: Injector, route: IResolvedRoute) => {
    const request = injector.get(Http2ServerRequest);
    const response = injector.get(Http2ServerResponse);
});

const options = {
    key: readFileSync('localhost-privkey.pem'),
    cert: readFileSync('localhost-cert.pem')
};

const server = router.pipe(createServer(options));
server.listen(4000);
```

# Matching

Since Typeix 10.2.0 `Router#parseRequest` narrows routes through a per-method **segment-prefix index** and then
walks the candidates in registration order, returning the first match. The index only narrows the candidate set;
`RouteParser`'s regex still decides a match.

```ts
interface IRoute {
  // asynchronous by contract: a custom rule may resolve a route dynamically
  parseRequest(uri: URI, method: string, headers: { [key: string]: any }): Promise<IResolvedRoute>;
}

interface ICreatedRoute {
  rule: IRoute;
  injector: Injector;
  method?: string;   // from the rule config, used for the per-method index
  path?: string;     // template used to index a plain RouteRule by its literal leading segments
}
```

## Route index

Routes are grouped by HTTP method once, and a segment-prefix trie is built from each plain `RouteRule`'s
literal-safe leading path segments. A request walks the trie along its pathname, collects the candidates at each
visited node plus the always-checked list, and merges them back by registration index before running the regexes.

- A segment is indexed only when it is purely literal (`[A-Za-z0-9_-]+`). `<param>`, `<param:regex>`, `*`, a
  template starting with a parameter and any regex metacharacter such as the dot in `/v1.0/items` stop the prefix
  and leave the route in the always-checked list at that node, so regex and catch-all behaviour is unchanged.
- A custom `IRoute`, or a rule added without a config (no method, no template), is always checked.
- Both the method and route indexes are **skipped entirely** when any rule has no method, which keeps "first match
  wins" exact instead of risking a skipped rule.
- `RouteRule#parseRequest` checks the HTTP method before running its pattern and uses a single regex execution
  per candidate (`RouteParser#match(path)` returns params or `null`), instead of `isValid()` followed by
  `getParams()` running the same regex twice.

## Order rules

- **First match wins** inside a method, by registration order. Register more specific paths before catch-alls.
- **A rule only matches its own method**, so `GET /users` and `POST /users` are independent rules that can share a path.
- **A rule added after the first request is still visible.** `addRule` invalidates the resolved list, the method
  index and the route index, and the walk uses the new one.

## Why `parseRequest` is async

The contract is deliberately asynchronous: a custom `IRoute` may resolve its route dynamically — from a database, a
config service, a feature flag — before answering. A synchronous signature would forbid that, so the router always
`await`s it, even for the built-in `RouteRule`, which does pure regex work.

The cost is contained elsewhere:

- the list of created routes is awaited **once**, not once per rule walked;
- rules are grouped per HTTP method and indexed by literal path prefix, so a warm request walks only the
  candidates that can match its path.

Measured on Node 26 with the target route registered last (worst case), `npm run bench:routing --workspace @typeix/router`:

| Routes | Scenario | Before | After |
| ---: | --- | ---: | ---: |
| 51 | static route hit (matched last) | 3.37 µs | 0.61 µs |
| 51 | parameterized route hit (matched last) | 3.26 µs | 0.74 µs |
| 201 | static route hit (matched last) | 14.28 µs | 0.60 µs |
| 201 | 404 unmatched path | 17.51 µs | 1.33 µs |
| 401 | static route hit (matched last) | 29.92 µs | 0.70 µs |
| 401 | parameterized route hit (matched last) | 31.08 µs | 0.59 µs |
| 401 | 404 unmatched path | 33.73 µs | 1.21 µs |

Baseline, after and post-change raw results are stored in `bench/` in the router package
(`route-matching-baseline.json`, `route-matching-after.json`, `route-matching-results.md`).
