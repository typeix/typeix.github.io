---
template: main.html
title: AWS Lambda
description: >-
  Run a resty application as an AWS Lambda handler with @typeix/resty-aws-lambda and an API Gateway proxy.
---
# Resty AWS Lambda Adapter

`@typeix/resty-aws-lambda` runs a resty application as an AWS Lambda handler. You can deploy the build with Terraform
on top of Lambda and put API Gateway in front as a proxy, which forwards requests to the function. Make sure the
function has the permissions API Gateway needs to invoke it.

Azure and GCP adapters are planned.

## Requirements

- Node.js `^26.0.0`
- `@typeix/resty` `^10.2.0`

## Installing

```bash
npm i @typeix/resty-aws-lambda
```

## API

| Export | Purpose |
|---|---|
| `lambdaServer(ApplicationModule, config?)` | returns a promise of an AWS Lambda handler wrapping the resty application |
| `isGatewayProxyEvent(event)` | is the event an API Gateway proxy event |
| `isGatewayProxyAuthEvent(event)` | is the event an API Gateway proxy event with an authorizer |
| `LambdaEvent()` | parameter decorator injecting the current Lambda event |
| `LambdaContext()` | parameter decorator injecting the current Lambda context |

The adapter builds the resty application once, then reuses it across invocations, so the module graph and every
singleton provider are created on the first (cold) invocation only.

```ts
import {Controller, GET} from "@typeix/resty";
import {LambdaContext, LambdaEvent} from "@typeix/resty-aws-lambda";

@Controller({path: "/"})
class HomeController {
  @GET()
  actionGet(@LambdaEvent() event: any, @LambdaContext() context: any) {
    return {requestId: context.awsRequestId, path: event.path};
  }
}
```

## Configuration

`LambdaServerConfig`:

| Option | Purpose |
|---|---|
| `path` | request path used when the event is not an API Gateway proxy event |
| `httpMethod` | request method used when the event is not an API Gateway proxy event |
| `fakeHttpServer` | reuse an existing fake server instead of building one |

## Usage

`lambdaServer` is asynchronous, because it bootstraps the module graph before returning the handler. Export a wrapper
that awaits it, so a cold invocation cannot race the initialisation:

```ts
import {
  Controller, Inject, ResolvedRoute, IResolvedRoute,
  GET, POST, OnError, RootModule, Logger, Router
} from "@typeix/resty";
import {IncomingMessage, ServerResponse} from "http";
import {lambdaServer} from "@typeix/resty-aws-lambda";

@Controller({
  path: "/"
})
class HomeController {

  @Inject() private request: IncomingMessage;
  @Inject() private response: ServerResponse;
  @ResolvedRoute() private route: IResolvedRoute;

  @GET()
  actionGet() {
    return this.route.method.toUpperCase() + " ACTION";
  }

  @POST()
  actionAjax(body: Buffer) {
    return JSON.stringify(body.toString());
  }

  @OnError("*")
  errorCase() {
    return "FIRE ERROR CASE";
  }
}

@RootModule({
  imports: [],
  shared_providers: [Router],
  providers: [],
  controllers: [HomeController]
})
class ApplicationModule {}

const ready = lambdaServer(ApplicationModule);

export const handler = async (event: any, context: any, callback: any) => {
  const lambda = await ready;
  return lambda(event, context, callback);
};
```

The handler also works with non-proxy events by passing `path` and `httpMethod`:

```ts
const ready = lambdaServer(ApplicationModule, {path: "/", httpMethod: "GET"});
```
