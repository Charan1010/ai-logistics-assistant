# Scaling the AI Logistics Assistant — A Step-by-Step Tutorial

## What this course is

We take **our own app**, which today is **one small server**, and grow it step by step into a system that can serve thousands of users.

We don't read about scaling in the abstract. We **push our app until it breaks**, understand **why** it broke, and fix it with the **smallest change that works**.

### How every lesson works (fast format)

One lesson = **one sitting (~15 min)**, delivered in one go:

```text
 1. THE IDEA        One analogy + the core concept, no detours
 2. OUR APP         One test, real numbers, what they prove
 3. FAILURE?        If it broke → Failure Ledger → smallest fix → re-test
 4. INTERVIEW       60-second answer + the trade-off interviewers probe
 5. CHECK           2 quick questions; answer them, then go straight to the next lesson
```

Theory you can derive yourself is cut, but **speed never replaces understanding**: every idea still starts with a simple everyday picture and builds up one step at a time, with every term explained in plain words the first time it appears. Every test runs locally in under a minute (`scripts/run_experiment.ps1`, app pinned to 1 core like Azure).

### Four rules

1. **Measure before changing.** “I think it's slow” is not a reason. A number is.
2. **No failure → no upgrade.** Every change points to an entry in the [Failure Ledger](FAILURE_LEDGER.md).
3. **One technology deeply, the rest by comparison.** For example, we build with Azure Service Bus, then compare it with Kafka, RabbitMQ and SQS. Redis, Ray, Spark, etc. appear only when we've *seen* the problem they solve.
4. **The app always works.** Every lesson ends with the app running and tested, never half-broken.

---

## Where we start

```text
You (browser)
   │
   ▼
Azure Container Apps ── 1 copy of the app (1 CPU, 2 GB RAM, sleeps when idle)
   │
   └── FastAPI app, 1 Python process
         ├── Chat / Agent / Planner  → calls an LLM over the internet
         ├── Upload a document       → read → split into chunks → embed → store in Chroma
         ├── Chat history            → kept in this process's memory
         └── Document vectors        → kept on this container's local disk
```

This works fine for **one person**. The course follows what breaks as more people arrive.

## Where we end up

We don't build all of this blindly. Each box appears only after a lesson shows we need it.

```text
Users ──► Sign-in ──► Load balancer ──► FastAPI copies (stateless, autoscaled)      Ch 1–2
                                              │
              ┌───────────────────────────────┼──────────────────────────────┐
              ▼                               ▼                              ▼
     INGESTION PATH (Ch 3)            QUERY PATH (Ch 2, 4)           SHARED STATE (Ch 2)
     Queue                            Access checks per user/tenant   Session store
     Workers: parse → chunk           Vector + keyword (BM25) search  Document database
              → embed → index         LLM + agent tools               File storage
                                      Caching, rate limits            Shared vector index
              └──────── Logs • Metrics • Traces • Security • Recovery (Ch 5) ────────┘
```

---

## The story in one picture

```text
Chapter 1  ONE SERVER          "Is it fast? How many people can it handle? Why does it freeze?"
               │  one server hits its limit
               ▼
Chapter 2  MANY COPIES         "We added copies… and chats and documents went missing"
               │  uploads and Planner jobs still make users wait for minutes,
               │  and the work dies if the container restarts mid-way
               ▼
Chapter 3  BACKGROUND WORK     "Move heavy work off the front door, and survive crashes"
               │  many people chatting at once
               ▼
Chapter 4  SCALING THE AI      "LLM limits, cost, caching, agents running away"
               │  real users, real outages, real attackers
               ▼
Chapter 5  PRODUCTION          "See problems first, keep users isolated, break it on purpose, defend the design"
```

---

## Chapter 1 — One server: how much can it handle?
📁 [chapter-1-one-server/](chapter-1-one-server/README.md)

*Story: a few teammates start using the app. Before changing anything, we learn to measure it, find what limits it, and see whether one slow user hurts everyone else.*

| Lesson | The question | What you'll understand | What we test on our app |
|---|---|---|---|
| [1.1 What “fast” means](chapter-1-one-server/1.1-what-fast-means.md) | How do we even measure “slow”? | Latency, throughput, concurrency, error rate; p50/p95/p99; why averages lie; client vs server time | Build a load tester; measure the health endpoint at 1/10/50 users |
| [1.2 Why requests wait](chapter-1-one-server/1.2-why-requests-wait.md) | Why does latency explode when traffic rises only a little? | Queues, Little's Law, utilization, saturation, why 90% busy feels terrible; why the load tester must not share a CPU with the app | Raise load gradually and draw the latency curve; re-check F-001 from a separate machine or Azure |
| [1.3 Finding the bottleneck](chapter-1-one-server/1.3-finding-the-bottleneck.md) | Which part of the app is the slow part? | CPU-bound vs I/O-bound vs waiting on another service | Time upload stages and chat; find the slowest step |
| [1.4 The freezing problem, and the fix](chapter-1-one-server/1.4-freezing-and-the-fix.md) | Does one big upload freeze everyone else, and how do we stop it? | Concurrency vs parallelism, event loop, what `async def` really does, blocking calls, `to_thread`, thread vs process pools, the GIL, Uvicorn workers | Health checks *during* an upload; if it freezes, apply the smallest fix and re-test |
| 1.5 Bigger server, containers & cold start | Does a bigger machine help? Why is the first request so slow? | Vertical scaling, containers, CPU/memory limits, out-of-memory crashes, scale-to-zero, capacity estimate | 1 vs 2 cores; memory per worker; first request after sleeping |

**You finish Chapter 1 able to say:** *“One copy handles __ requests/sec, __ uploads/min, __ chats/min. The bottleneck is __. A cold start costs __ seconds.”*

---

## Chapter 2 — Many copies: the shared-state problem
📁 [chapter-2-many-copies/](chapter-2-many-copies/README.md)

*Story: one server isn't enough, so we run several copies. Suddenly chats vanish and documents go missing. Then the database becomes the new bottleneck.*

| Lesson | The question | What you'll understand | What we test on our app |
|---|---|---|---|
| 2.1 Why copies break our app | Why does a second copy cause bugs? | Stateful vs stateless; where our app hides state; why sticky sessions are a trap | Run 2 copies; show a chat “forgetting” and a document “missing” |
| 2.2 Shared session memory | Where should chat history live? | Shared state; the simplest shared store that fits (Redis vs database, compared simply); TTL | Move chat history and Planner job *status* out of the process; restart test. (Making a job *continue* after a crash comes in 3.3.) |
| 2.3 Files and data that survive | What happens to uploads when a container dies? | Blob storage, SQL vs NoSQL, indexes, transactions/ACID, connection pools | Kill the container; check what is lost; move files and metadata out |
| 2.4 One shared search index | How do all copies see the same documents? | Why local Chroma can't scale out; vector DB options; HNSW in simple terms; vector + keyword (BM25) hybrid search; filtering per user/tenant | Move vectors to a shared store; check answer quality stays the same |
| 2.5 Load balancer + autoscaling | Do more copies actually give more speed? | Replicas, traffic splitting, health checks, KEDA scale rules, scale-out delay, graceful shutdown, deploying a new version without downtime | 1 → N copies on Azure under load; where it helped and where it didn't |
| 2.6 When one database isn't enough *(new)* | Many copies now hammer one database. What next? | Read replicas, partitioning/sharding, consistent hashing, consistency trade-offs (fresh vs fast) | Measure database load as copies increase. At our size it probably won't fail, so this is mainly a **design exercise**. We only build it if the test shows real pressure. |

---

## Chapter 3 — Heavy work off the front door
📁 [chapter-3-background-work/](chapter-3-background-work/README.md)

*Story: the app no longer freezes (Chapter 1) and has many copies (Chapter 2). But a big upload still keeps the user waiting until every chunk is indexed. If the container restarts mid-way, the work is lost. And web copies scale on web traffic, not on how much heavy work is waiting.*

| Lesson | The question | What you'll understand | What we test on our app |
|---|---|---|---|
| 3.1 Queues and workers | Why make users wait while we process their file? | Producer/consumer, “202 Accepted”, acknowledgments, competing workers, queue vs pub/sub, backpressure, queue-based scaling, passing the request ID through the queue so logs still connect | Upload returns at once; a worker processes in the background |
| 3.2 When things fail | What if a worker crashes halfway through? | Timeouts and retries with backoff (for workers), idempotency, dead-letter queues, poison messages | Kill a worker mid-job; send duplicates; nothing lost or doubled |
| 3.3 Multi-step jobs that survive crashes *(new)* | How does a 5-step Planner job continue after a crash? | Workflow state, race conditions, atomicity, transactional outbox, Durable Functions/Temporal vs simple workers | Restart mid-Planner job; two workers grab the same job |
| 3.4 Ingesting a million documents | What changes at huge volume? | Batching, CPU vs GPU, pipeline stages, bulk index writes, Ray Data/Spark, managed Azure alternatives | Batch embeddings; capacity math for 1M documents |

---

## Chapter 4 — Scaling the AI part
📁 [chapter-4-scaling-the-ai/](chapter-4-scaling-the-ai/README.md)

*Story: many people chat at the same time. We hit the LLM provider's limits and the bill grows.*

| Lesson | The question | What you'll understand | What we test on our app |
|---|---|---|---|
| 4.1 The LLM is the bottleneck | Why doesn't adding servers make chat faster? | Rate limits, tokens per minute, token throughput, cost per request, streaming, time-to-first-token | Chat under load until we hit rate limits |
| 4.2 Caching | Can we avoid repeating expensive work? | Embedding, retrieval, response and semantic caching; TTL; cache invalidation; keeping caches per user so one user never sees another's answer | Measure repeat questions; cache only where it helps |
| 4.3 Protecting the system | Can one heavy user take the app down? | Rate limiting, concurrency limits, backpressure, circuit breakers and fallbacks for the LLM and tools (builds on 3.2's timeouts and retries) | Flood from one user; simulate the LLM being slow or down |
| 4.4 Scaling agents | Why are agent requests so unpredictable? | Tool-call latency, step limits, agents repeatedly calling tools, cost per task | Measure Agent and Planner steps under load |
| 4.5 Self-hosted models (concepts) | When does running our own model make sense? | GPU serving, inference replicas, continuous batching, KV cache, vLLM, Ray Serve | Cost/latency comparison on paper |

---

## Chapter 5 — Running it like production
📁 [chapter-5-production/](chapter-5-production/README.md)

*Story: real users, real outages, real security risks. We need to see problems before users report them, keep users isolated, and prove the design holds.*

| Lesson | The question | What you'll understand | What we test on our app |
|---|---|---|---|
| 5.1 Seeing inside the system | Where exactly did this slow request spend its time? | Logs vs metrics vs traces, OpenTelemetry, SLOs, alerts. We've used logs and request IDs since 1.1; here they become proper tracing and alerting. | Trace one slow agent request across API, retrieval, LLM and tools |
| 5.2 Security and isolation at scale *(new)* | Can one customer see, or slow down, another customer's data? | RBAC, tenant isolation, noisy neighbors, resource quotas, token revocation across copies and caches. Pulls together the isolation checks from 2.4 (search) and 4.2 (caches). | Try to read another tenant's documents; revoke a user mid-session |
| 5.3 Breaking it on purpose | Will it survive real traffic and real failures? | Load testing, fault injection, recovery testing, capacity planning, cost | Full load and failure test on Azure; time how long recovery takes |
| 5.4 Final design | Can you defend every choice? | Trade-offs, alternatives, cost, failure modes | Design for 100,000 uploads/day and 10,000 users at once |

---

## What you'll be able to explain at the end

- How the app behaves with **10 vs 10,000** users at the same time, and where it breaks first
- How the ingestion workers, queues, databases, vector search and LLM calls each scale
- How to **find the bottleneck** instead of blindly adding servers
- How the app **recovers** when a container, database or external service fails
- Why you chose each technology, and which alternatives you rejected

---

## Did we miss anything? Coverage check against the original syllabus

*Reference section, not a lesson. Skip it while studying.*

Every topic from the original 10-module syllabus has a home:

| Original module | Where it is now |
|---|---|
| 1. Fundamentals of scaling | 1.1, 1.2, 1.3, 1.5, 2.5 |
| 2. Concurrency and parallelism in Python | 1.4 (batching in 3.4) |
| 3. Scaling APIs and containers | 1.5, 2.1, 2.5 |
| 4. Message queues and background processing | 3.1, 3.2 |
| 5. Databases, distributed storage, caching | 2.2, 2.3, 2.6, 4.2 |
| 6. Fault tolerance and workflow orchestration | 3.2, 3.3, 4.3, 4.4 |
| 7. Large-scale RAG ingestion | 1.3, 3.4 |
| 8. Online LLM and agentic RAG inference | 4.1 – 4.5 |
| 9. Observability, security, reliability | 5.1, 5.2, 5.3 (plus load testing from 1.1 onward) |
| 10. End-to-end design and failure engineering | 5.3, 5.4, and the Failure Ledger throughout |

**What we added or changed after the review:**

| Change | Why |
|---|---|
| Split Python concurrency into **1.4 (see the problem)** and **1.5 (fix it)** | It's the hardest idea in Chapter 1. Seeing the freeze first makes the fix make sense. |
| Added containers, **CPU/memory limits and out-of-memory crashes** to 1.5 | Our app has only 2 GB RAM and loads an embedding model; more workers means more memory |
| New **2.6** on replicas, sharding, consistent hashing and consistency trade-offs | These were in the original syllabus but missing from our plan |
| New **3.3** on multi-step jobs, race conditions and the transactional outbox | Our Planner is a multi-step job that currently disappears if the container restarts |
| New **5.2** on security and isolation | RBAC, tenant isolation, quotas and token revocation were missing |
| Added keyword (BM25) hybrid search to 2.4, managed Azure options to 3.4, recovery testing to 5.3 | Small gaps from the original syllabus |
| Kept **state before replicas** (Chapter 2 order) | The original put replicas before shared state; with our app, that order gives wrong answers |

---

## Progress

| Lesson | Status | My one-line takeaway |
|---|---|---|
| 1.1 What “fast” means | ✅ Done | Throughput has a ceiling; extra users only wait. Server logs hide the waiting, so measure from the client too. |
| 1.2 Why requests wait | ✅ Done | One core caps at ~580 req/s (1.7 ms CPU each) and saturates at just 2 in flight; after that only waiting grows. F-001 was the load tester, not the app. |
| 1.3 Finding the bottleneck | ✅ Done | Upload is CPU-bound: 97% embedding, ~53 ms/chunk. Chat is 93% waiting on the LLM. Two paths, two different bottlenecks. |
| 1.4 The freezing problem, and the fix | ✅ Done | `async def` with no `await` froze everyone for 10.7 s during an upload. `asyncio.to_thread` fixed it (p95 31 ms), but the upload isn't faster. |
| 1.5 Bigger server, containers & cold start | ⬜ | |
| Chapter 2 (2.1 – 2.6) | ⬜ | |
| Chapter 3 (3.1 – 3.4) | ⬜ | |
| Chapter 4 (4.1 – 4.5) | ⬜ | |
| Chapter 5 (5.1 – 5.4) | ⬜ | |

## Files

```text
docs/scaling/
├── README.md                      ← you are here: course map + progress
├── FAILURE_LEDGER.md              ← every failure we hit, and every upgrade it caused
├── chapter-1-one-server/
│   ├── README.md                  ← chapter guide: lessons in detail
│   └── 1.1-what-fast-means.md     ← lesson
├── chapter-2-many-copies/README.md
├── chapter-3-background-work/README.md
├── chapter-4-scaling-the-ai/README.md
└── chapter-5-production/README.md
```
