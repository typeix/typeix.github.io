---
template: main.html
title: Kafka quick start
description: >-
  A Kafka consumer and producer with @typeix/resty-kafka: one controller, one @Topic method, and
  pipeKafka joining the group.
---
# Kafka quick start

Kafka is not a request/response transport. A controller does not answer a call; it consumes a
partition that the broker handed it, and the process stays in the consumer group until it stops.

That difference is why `pipeKafka` has no server argument: there is no port to mount, no listener to
open.

## Requirements

- Node.js `^26.0.0`
- `@typeix/resty` `^10.0.0`
- a broker, local or managed

## Install

```bash
npm i @typeix/resty-kafka
```

`kafkajs` comes with it.

## The controller

```ts
import {Injectable} from "@typeix/resty";
import {KafkaBody, KafkaController, KafkaKey, Topic} from "@typeix/resty-kafka";

export interface OrderCreated {
  id: string;
  total: number;
}

@Injectable()
export class OrdersService {
  async handle(order: OrderCreated, options: {idempotencyKey: string}): Promise<void> {
    // ...
  }
}

@KafkaController({groupId: "orders-worker"})
export class OrdersController {
  constructor(private readonly orders: OrdersService) {}

  @Topic("orders.created")
  async created(@KafkaBody() order: OrderCreated, @KafkaKey() key: string): Promise<void> {
    await this.orders.handle(order, {idempotencyKey: key});
  }
}
```

`@KafkaController` makes the class a controller the injector can build; `@Topic` says which topic the
method consumes. The class goes into `controllers` like any other.

## The application

```ts
import {RootModule} from "@typeix/resty";
import {KafkaConfiguration, pipeKafka} from "@typeix/resty-kafka";

@KafkaConfiguration({
  brokers: ["localhost:9092"],
  clientId: "orders-service"
})
@RootModule({
  shared_providers: [OrdersService],
  controllers: [OrdersController]
})
class Application {}

const kafka = await pipeKafka(Application);

process.on("SIGTERM", async () => {
  await kafka.stop();
  process.exit(0);
});
```

`pipeKafka` builds the module injector when `pipeServer` did not, discovers the controllers, validates
them, and joins one consumer group per `groupId`.

## The producer

```ts
import {Injectable} from "@typeix/resty";
import {KafkaProducer} from "@typeix/resty-kafka";

@Injectable()
export class OrderPublisher {
  constructor(private readonly kafka: KafkaProducer) {}

  async created(order: OrderCreated): Promise<void> {
    await this.kafka.send("orders.created", order, {key: order.id});
  }
}
```

`KafkaProducer` is published on the root injector by `pipeKafka`, so it resolves anywhere in the graph.
The body is encoded for you: an object becomes JSON, a string becomes UTF-8, a `Buffer` is sent as it
is and `null` is a tombstone.

## Seeing it work

```bash
docker run -d --name kafka -p 9092:9092 apache/kafka:latest
npm start
```

Then publish by hand:

```bash
docker exec -it kafka /opt/kafka/bin/kafka-console-producer.sh \
  --bootstrap-server localhost:9092 --topic orders.created \
  --property parse.key=true --property key.separator=:
# ada:{"id":"ada","total":42}
```

The handler receives `{id: "ada", total: 42}` and `"ada"` as the key.

## REST and Kafka in one process

They share one module graph, so a service is a singleton for both:

```ts
await pipeServer(http, Application);
const kafka = await pipeKafka(Application);   // same injector
```

A worker needs neither `http` nor a port: `pipeKafka` alone is enough.

## Next

- [Usage](usage.md) — the lifetime model, topics, parameters, batches
- [Delivery](delivery.md) — commit strategies, retries, dead letters
- [Configuration](configuration.md) — every option
