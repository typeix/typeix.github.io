---
template: main.html
title: Unit Testing
description: >-
  Unit test a resty controller by resolving it from an Injector with mocked providers.
---

# Unit testing
What is unit testing? It's written code that has a purpose to validate every
single unit of application software that actually performs as designed.

Let's take a look at a resty controller:
```ts
@Controller({
  path: "/"
})
export class HomeController {
  @Inject() engine: TemplateEngine;

  @GET()
  async actionIndex(): Promise<Buffer> {
    return await this.engine.compileAndRender("home_id", {
      id: "NO_ID",
      name: "this is home page",
      title: "Home page example"
    });
  }
}
```

In the following example we will write a test for `actionIndex` in `HomeController`:
```ts
import {Injector} from "@typeix/resty";
import {HomeController} from "@app/controllers/home.controller";
import {TemplateEngine} from "@app/components/templating-engine.service";

describe("Home controller", () => {
  it("Should test index action", async () => {
    let templateMock = {
      compileAndRender: jest.fn()
    };
    const injector = await Injector.createAndResolve(HomeController, [
      {
        provide: TemplateEngine,
        useValue: templateMock
      }
    ]);
    const controller = injector.get(HomeController);

    await controller.actionIndex();

    expect(templateMock.compileAndRender).toHaveBeenCalledWith("home_id", {
      id: "NO_ID",
      name: "this is home page",
      title: "Home page example"
    });
  });
});
```

Use `Injector.Sync.createAndResolve(HomeController, providers)` instead when the test does not need async providers.
Either way, call `injector.destroy()` in `afterEach` if the test creates many injectors.
