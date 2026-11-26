# Week 07 · Performance and Elasticity

**Bashir Abdulkadir** · Docker Compose option

A Python API caches simulated database reads in one shared Redis instance. An Nginx reverse proxy distributes requests among the app containers. A host-side controller samples Docker CPU metrics and changes the replica count automatically.

## Architecture

```mermaid
flowchart LR
    C["Browser, curl, or load script"] --> N["Nginx load balancer"]
    N --> A["App pool · 2–6 replicas"]
    A --> R["Shared Redis · 60-second TTL"]
    A --> D["Simulated data source · 500 ms"]
    M["Docker CPU metrics"] --> S["Autoscaler"]
    S --> A
```

For `GET /api/data/demo`, an app replica checks `week07:data:demo` in Redis. A hit returns `X-Cache: HIT`. A miss simulates a database read, stores the result with Redis `SET … EX 60`, and returns `X-Cache: MISS`. Every response identifies the serving replica with `X-Worker`. Cache hits leave the original expiration in place. If Redis is unavailable, the data route can still serve the simulated record with `X-Cache: BYPASS`, and `/health` reports 503 until Redis responds again.

The separate `/api/compute` route does CPU-bound work on every request, modeling a workload that cannot benefit from cache hits. It returns `X-Cache: BYPASS`.

## Prerequisites and setup

Use Docker Desktop with Linux containers or Docker Engine with the Compose v2 plugin. Install Python 3 and curl on the host. On Windows, run these commands in PowerShell and use `curl.exe`. The local proxy listens on port 8080. Allocate at least 4 CPUs to Docker Desktop for the demo. Reaching six app replicas depends on host capacity and sustained load.

From the directory with `compose.yaml`:

```sh
docker version
docker compose version
docker compose config -q
docker compose up --build -d --wait --scale app=2
docker compose ps
curl -i http://127.0.0.1:8080/health
```

Compose supplies the container platform. Docker Engine supplies metrics through `docker stats`. The host-side `autoscale.py` takes the role of an HPA controller in this option. Start one copy in its own terminal and keep it running:

```sh
python autoscale.py
```

The CPU target is 50% of one vCPU. Each app replica is capped at one vCPU and 128 MiB of RAM. The controller samples average CPU across running app replicas. While CPU stays at or above 50%, it adds one replica per qualifying sample, up to six. It returns to the two-replica baseline after at least 25 continuous observed seconds at or below 15%. Missing samples reset the low-load timer. Nginx refreshes Docker DNS every two seconds to discover added or removed replicas.

## Live QA commands

### 1. Cache headers, latency, and expiration

In PowerShell use `curl.exe` for each curl command below. Run the first two requests within 60 seconds.

```sh
docker compose exec -T redis redis-cli DEL week07:data:demo
curl -sS -i -w "\nTotal: %{time_total}s\n" http://127.0.0.1:8080/api/data/demo
curl -sS -i -w "\nTotal: %{time_total}s\n" http://127.0.0.1:8080/api/data/demo
docker compose exec -T redis redis-cli TTL week07:data:demo
```

Wait a few seconds and repeat the TTL command. Expect a smaller positive TTL, a first response near 500 ms and a second below 15 ms on an idle local host. Watch `X-Worker` across repeated requests. A hit from a worker different from the one that served the miss demonstrates that the cache is shared.

### 2. CPU spike and scale-up

Keep the autoscaler terminal visible. In a separate terminal run:

```sh
docker compose ps app
python load.py --seconds 45 --clients 32
```

Watch for `avg_cpu` to reach 50% and the `replicas` field to rise above two. Run `docker compose ps app` in a third terminal to confirm the changing fleet. If the host has spare capacity but the load ends too early, rerun with `--seconds 75 --clients 48`. Record the observed peak and the HTTP status totals the load script prints.

### 3. Cooldown and scale-down

Let the load script finish while the autoscaler continues running. Check that the count holds above two during the low-CPU timer. Once the timer reaches 25 seconds, watch for `Scaled app from … to 2 replicas.` Confirm with:

```sh
docker compose ps app
curl -i http://127.0.0.1:8080/health
```

### 4. Browser and service health

Open DevTools → Network, then open `http://127.0.0.1:8080/api/data/demo` and refresh within 60 seconds. Select the request and show the 200 response, `X-Cache: HIT`, `X-Worker`, and the timing column. Run these checks after the scaling test:

```sh
docker compose ps
docker compose logs --tail=50 app redis proxy
```

Check service health, app warnings, and container restarts. Once the demo is finished, stop the autoscaler with Ctrl+C and run `docker compose down`.

## QA results

| Check | Result | Evidence to capture in the live run |
| --- | --- | --- |
| Cache miss, hit, shared state, and decreasing TTL | Local HTTP check measured 507.8 ms MISS and 1.8 ms HIT with a Redis stand-in. Live cross-replica and TTL checks pending. | First and second HTTP times, both headers, two worker IDs, and two Redis TTL readings |
| CPU trigger and replica growth | Scaling policy decision checks passed. Docker scale-up pending. | Baseline 2, CPU above the threshold, peak count, and load response totals |
| Cooldown and return to baseline | Policy checks passed for 24 seconds versus 25 seconds of low CPU. Docker scale-down pending. | Timer while count is elevated, scaling event, and final count of 2 |
| Browser Network, routes, and logs | Local HTTP route checks passed with a Redis stand-in. Compose log and browser checks pending. | Browser 200 and cache headers, health status, and service logs |

Docker and Redis were unavailable in the generation workspace. The local checks use a stand-in for Redis, so they validate HTTP behavior and the requested expiration argument. The live run is where you record the actual Redis TTL, container behavior, and performance measurements.

## AI disclosure and prompt appendix

**AI tool used:** ChatGPT through Codex. ChatGPT drafted and revised the supplied implementation. The included draft excerpt shows the initial design choices used for the audit.

**Exact chat prompt submitted:** “Complete this assignment and follow the instructions.”

The attached assignment supplied the implementation requirements. Its example prompt below was part of that attachment.

> Act as a senior cloud infrastructure and scalability architect. I need to build a high-performance, auto-scaling web application with an external distributed caching layer.
>
> The project must include:
>
> Web Service (Node.js, Python FastAPI, or Go):
>    - An endpoint (/api/data/:id or /api/compute) that simulates an expensive operation (e.g., a complex DB query with a 500ms delay or mathematical computation).
>
>    - Implements the Cache-Aside pattern using an external Redis instance:
>
>      * Check Redis for the key.
>
>      * On Cache Hit: Return data immediately with an HTTP header 'X-Cache: HIT'.
>
>      * On Cache Miss: Run the slow operation, store the result in Redis with a 60-second TTL, and return with 'X-Cache: MISS'.
>
> Distributed Caching Layer:
>    - An external Redis service (configured in Docker Compose or Kubernetes).
>
> Dynamic Auto-Scaling (Choose Option A or Option B):
>    - Option A (Kubernetes / Minikube): A Deployment with resource requests/limits (CPU/RAM), a metrics-server setup, and a HorizontalPodAutoscaler (HPA) targeting 50% CPU utilization (min 2, max 6 replicas).
>
>    - Option B (Docker Compose / Cloud): Multi-container service with an automated scaling script or target-tracking policy based on CPU/request load.
>
> Load Generation Tool:
>    - A lightweight script (e.g., using Autocannon, k6, Apache Bench 'ab', or Python Locust) to generate synthetic traffic spikes and trigger auto-scaling.
>
> Provide the application source code, Redis integration, orchestration/HPA YAML manifests, load-testing script, and step-by-step commands to run and test it.

### Audit of the draft

See [the initial draft excerpt](audit/initial-draft.txt) for the lines discussed below.

| Check | Initial draft | Revision |
| --- | --- | --- |
| Shared cache | Pointed every worker at the same Redis service and checked Redis before doing slow work. | Kept the shared endpoint and exposed the worker ID for cross-replica verification. |
| Expiration | Wrote values without an expiration. | Added `ex=60` to the Redis write and a TTL check to the run guide. |
| Resource configuration | Omitted app CPU and memory caps. | Added one vCPU and 128 MiB per replica. Kubernetes resource requests are specific to the HPA option. |
| Flapping | Reversed direction whenever a sample dipped below the 50% trigger. | Added a separate 15% scale-down threshold and a 25-second cooldown. |
| Replica discovery | Resolved the app service when Nginx started. | Enabled upstream DNS refresh so Nginx can discover changes while it runs. |
| Load choice | Repeated warm cached reads, which would mostly exercise Redis. | Added uncached CPU work for the stress test and kept cached reads for the latency comparison. |

References: [Docker CPU metrics](https://docs.docker.com/reference/cli/docker/container/stats/) and [Nginx upstream DNS resolution](https://nginx.org/en/docs/http/ngx_http_upstream_module.html#resolve).
