---
template: main.html
title: Stress, Memory and Benchmarks
description: >-
  Configurable concurrency stress, separate-process memory checks and reproducible benchmarks for
  Typeix DI, metadata, HTTP and GraphQL execution.
---
# Stress, Memory and Benchmarks

Stress, memory and performance checks live next to the functional tests but are controlled so the
normal test suite stays fast.

## Configurable concurrency stress

The stress suite reads workloads from `STRESS_WORKLOADS`, a comma separated list of concurrency
counts. The package's `test:stress` script defaults to `20,100,1000`; the plain `npm test` run uses the
stress defaults `20,100` so a local or CI run stays quick.

```bash
STRESS_WORKLOADS=20,100,1000 npm run test:stress --workspace @typeix/testing
STRESS_WORKLOADS=20,100,1000,5000,10000 npm run test:stress --workspace @typeix/testing
```

Each workload drives real HTTP requests through `pipeServer` on a real server. Up to 200 concurrent
requests are held behind a barrier; larger workloads run in waves of 100 so socket/accept-queue limits
do not turn the assertion into a timeout. Each request mutates controller-scoped state, resolves a
nested dependency, waits, and asserts its own id. The suite also runs:

- 20 and 100 concurrent child injectors, each resolving from a parent singleton and destroying itself
- concurrent singleton construction (20 rounds × 20 racers), proving a singleton is constructed once
  and all racers receive the same instance
- child-injector accumulation loops, proving `destroy()` removes children rather than leaking them

Every concurrency scenario uses at least 20 concurrent users/requests/connections.

## Memory stress

`npm run stress:memory --workspace @typeix/testing` runs `scripts/memory-stress.js` in a separate
process with `node --expose-gc`. Two phases:

1. **Injector lifecycle** — 5 batches × 20,000 create/destroy injector cycles with child add/destroy
   loops. After each batch it forces GC, logs heap/RSS/external memory, asserts no live children and
   fails if post-GC heap growth exceeds 100 MB.
2. **HTTP request lifecycle** — 100,000 sequential real HTTP requests against a listening
   `pipeServer` instance. It logs heap/RSS every 20,000 requests and fails if post-GC heap growth
   exceeds 100 MB.

Latest measured result:

| Phase | Baseline heap | Final heap | Heap growth | RSS growth | Result |
| --- | ---: | ---: | ---: | ---: | --- |
| 100,000 injector cycles | 7.82 MB | 6.66 MB | -1.16 MB | +8.79 MB | PASS |
| 100,000 HTTP requests | 7.00 MB | 9.86 MB | +2.86 MB | +31.09 MB | PASS |

The HTTP phase completed 100,000 requests in about 4.2 seconds (~23,900 requests/sec) on the
measurement machine.

## Benchmarks

`npm run benchmark --workspace @typeix/testing` runs reproducible microbenchmarks and end-to-end
benchmarks against the built packages. It records operations per second, p50/p95/p99 latency, heap
delta, current heap/RSS/external memory and a GC observer count when the runtime reports GC entries.

| Benchmark | ops/sec | p50 ms | p95 ms | p99 ms |
| --- | ---: | ---: | ---: | ---: |
| injector create/destroy | 4,899,960 | 0.00013 | 0.00017 | 0.00042 |
| provider registration | 8,119,355 | 0.00008 | 0.00012 | 0.00013 |
| value provider resolution | 6,591,162 | 0.00012 | 0.00017 | 0.00017 |
| nested provider resolution | 828,136 | 0.00117 | 0.00146 | 0.00171 |
| async provider resolution | 2,731,152 | 0.00029 | 0.00046 | 0.00054 |
| singleton resolution | 14,040,097 | 0.00004 | 0.00008 | 0.00008 |
| request-scoped provider resolution | 749,673 | 0.00125 | 0.00167 | 0.00229 |
| metadata scan cold | 929,152 | 0.00092 | 0.00192 | 0.00317 |
| metadata cache hit | 18,540,547 | 0.00004 | 0.00004 | 0.00008 |
| controller creation | 873,223 | 0.00096 | 0.00129 | 0.00138 |
| full request execution (real HTTP server) | 18,518 | 0.04696 | 0.09254 | 0.12979 |
| GraphQL resolver execution (real HTTP server) | 8,298 | 0.11321 | 0.16729 | 0.23096 |

Measured on Node v26.13.1 on 2026-12-15. The full request benchmark boots a real `http.Server`
through `pipeServer` on an ephemeral loopback port and sends real requests over a keep-alive agent;
the GraphQL benchmark does the same with `pipeGraphQL`. Absolute numbers are not a cross-machine
contract — the deterministic assertions (isolation, no child accumulation, no unbounded heap growth)
are what the suite pins.

## Caveats

- Microbenchmarks run in one process on a quiet machine; noise affects absolute numbers.
- Memory tests run in their own process so forced GC and memory pressure do not contaminate the
  functional suite; correctness tests never depend on GC timing.
- The memory and stress scripts fail on their budget assertions rather than printing warnings, so they
  can be wired into CI when needed.
