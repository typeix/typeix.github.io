---
template: main.html
title: Typeix Benchmarks
hide:
  - navigation
  - toc
description: >-
  Benchmark results for Typeix and comparable Node.js frameworks on Node 26, with a note on why micro benchmarks mislead.
---
# Benchmarks
I'm personally not a fan of micro benchmarks because applications can be optimized on multiple layers. The numbers
below compare the smallest possible "hello world" route across frameworks; treat them as a rough upper bound of routing
and serialization overhead, not as a prediction for a real application. Run the benchmark repository on your own
hardware and Node version before drawing conclusions.

All frameworks are clustered over the available CPUs, so the figures describe throughput per container, not per core.

* __Machine:__ Apple M4 Max 16c/128GB | docker linux x64 | 4 vCPU | 4GB RAM
* __Node:__ `node:26`
* __Method:__ `autocannon -c 100 -d 40 -p 10 localhost:3000` (two rounds; one to warm-up, one to measure)

## 2026 — node:26, Typeix 9.x

Typeix was measured on the `9.1.0-rc.3` pre-release, pinned exactly; the other frameworks use the latest stable releases.

|                          | Version     | Router | Requests/s | Latency | Throughput/Mb |
| :--                      | --:         | --:    | :-:        | --:     | --:           |
|`@typeix/router`          | 9.1.0-rc.3  | ✓      | 331226     | 2.41    | 46.37         |
|`@typeix/resty`           | 9.1.0-rc.3  | ✓      | 325062     | 2.42    | 45.51         |
|`express`                 | ^5.3.0      | ✓      | 304806     | 2.80    | 57.00         |
|`fastify`                 | ^5.12.8     | ✓      | 295456     | 3.07    | 55.55         |
|`@nestjs/platform-fastify`| ^12.6.3     | ✓      | 295050     | 2.82    | 55.47         |
|`@nestjs/platform-express`| ^12.6.3     | ✓      | 260218     | 3.45    | 65.58         |

:fontawesome-brands-github: code you can find on [benchmarks repository](https://github.com/typeix/benchmarks)

## Historical results

??? note "2021 — node:14, Typeix 7.x"
    The original comparison, kept for reference. Frameworks here were single-process; later runs are clustered.

    * __Machine:__ Rayzen 7 3800x 8c/16t | docker linux x64 | 2 vCPU | 4GB RAM
    * __Node:__ `node:14`
    * __Method:__ `autocannon -c 100 -d 40 -p 10 localhost:3000` (two rounds; one to warm-up, one to measure)

    |                          | Version | Router | Requests/s | Latency | Throughput/Mb |
    | :--                      | --:     | --:    | :-:        | --:     | --:           |
    |`fastify`                 | ^3.0.0  | ✓      | 81185.61   | 11.82   | 15.18         |
    |`@nestjs/platform-fastify`| ^7.6.15 | ✓      | 68189.2    | 14.17   | 12.75         |
    |`@typeix/router`          | ^7.4.1  | ✓      | 65384.4    | 14.8    | 9.15          |
    |`@typeix/resty`           | ^7.4.1  | ✓      | 55476.8    | 17.53   | 7.77          |
    |`express`                 | ^4.16.4 | ✓      | 17665.6    | 56.1    | 3.30          |
    |`@nestjs/platform-express`| ^7.6.15 | ✓      | 14079      | 70.47   | 3.55          |
