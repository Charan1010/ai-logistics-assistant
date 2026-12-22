# Chapter 1 — One Server: How Much Can It Handle?

⬅ [Course map](../README.md) · [Failure Ledger](../FAILURE_LEDGER.md)

## The story

A few teammates start using the app. Some say it's fine, some say it's slow. One says *“when Priya uploads a big PDF, my chat stops responding.”*

Before we touch any code, we need answers to four questions:

1. **How fast is it?** (in numbers, not feelings)
2. **How many people can it handle?**
3. **What is the slowest part, and why?**
4. **Does one person's heavy work freeze everyone else?**

This chapter stays on **one server**. We don't add copies yet, because if we don't understand one server, adding five only multiplies the confusion.

```text
Lesson 1.1  Learn to measure            → the ruler
Lesson 1.2  Understand waiting          → why it gets slow
Lesson 1.3  Find the slowest part       → where it gets slow
Lesson 1.4  Freezing + the fix          → who gets hurt by whom, and how to stop it
Lesson 1.5  Bigger machine?             → CPU, memory, cold start, capacity
```

Each lesson builds on the one before it. Each one takes a single sitting.

---

## Lesson 1.1 — What “fast” means ✅ written
📄 [1.1-what-fast-means.md](1.1-what-fast-means.md)

**Problem:** “The app feels slow” is not something we can fix.

**You'll learn:**
- **Latency:** how long one request takes
- **Throughput:** how many requests are finished per second
- **Concurrency:** how many are happening at the same time
- **Error rate:** how many fail
- **p50 / p95 / p99:** the typical, the 1-in-20 worst and the 1-in-100 worst. Why averages lie.
- **Two stopwatches:** what the user feels vs what server logs show

**Test:** we built `scripts/load_test.py` and measured `/api/health` with 1, 10 and 50 requests at the same time.

**What we found:**
- Throughput stayed flat (about 440/s) while latency grew 10× → requests were waiting in line.
- The slowest request: 850 ms for the user, 0.48 ms in the server log → the server logs hide waiting.
- At 50 at once, throughput dropped → logged as **F-001** (cause not yet proven).

**Upgrade:** none. We only added a measuring tool.

---

## Lesson 1.2 — Why requests wait ✅ written
📄 [1.2-why-requests-wait.md](1.2-why-requests-wait.md)

**Result:** one core caps at ~580 requests/sec (1.7 ms CPU each) and is saturated with only 2 requests at once. F-001 closed: the single-process load tester was the bottleneck, not the app.

**Problem:** going from 10 to 50 users made latency jump 13×, not 5×. Why does it get so much worse so fast?

**You'll learn:**
- **The queue:** every server has a line, even if you can't see it
- **Little's Law:** `people in line = arrival rate × time each one spends`. One formula that predicts waiting.
- **Utilization:** how busy the server is. Why 50% busy feels fine and 95% busy feels broken (the “hockey stick” curve).
- **Saturation:** the point where adding users only adds waiting

**Test:**
- Raise concurrency step by step (1, 2, 5, 10, 20, 50, 100) and draw the latency curve
- Re-test F-001 with the load generator **not** on the same CPU (or against Azure), to find out if the slowdown was real

**Watch out (testing on Azure):** our Azure app requires Microsoft sign-in on **every** path (`RedirectToLoginPage`, no excluded paths in `infra/modules/app.bicep`). A load test without signing in would only measure the redirect to the login page, not our app. Before testing on Azure, we'll choose one option and explain the trade-off:
- send a signed-in token with each request, or
- run the load test from a second local machine against the local app (no sign-in needed)

In this lesson we'll also **check that every response is a real 200 from our app**, not a 302 redirect.

**Possible failure → upgrade:** only if F-001 is confirmed as real overload. Otherwise we close it as a test-setup issue.

---

## Lesson 1.3 — Finding the bottleneck ✅ written
📄 [1.3-finding-the-bottleneck.md](1.3-finding-the-bottleneck.md)

**Result:** upload is CPU-bound (97% CPU; embedding is 97% of the time, ~53 ms per chunk). Chat is 93% waiting on the LLM. Logged **F-002**: a 150-page upload keeps the only core busy for 33 s, which might freeze other users (tested in 1.4).

**Original plan:**

**Problem:** health checks are tiny. Real users upload documents and chat. Which part is actually slow?

**You'll learn:**
- **CPU-bound:** the computer is busy calculating (parsing PDFs, creating embeddings). Like a chef chopping vegetables.
- **I/O-bound:** the computer is waiting for disk or network. Like a chef waiting for the oven.
- **Waiting on another service:** the LLM provider answers slowly. Like waiting for a delivery from another shop.
- **Why “just add CPUs” only fixes the first of these three**

**Test:**
- Upload small, medium and large documents; read the Feature 17 stage timings (parse, chunk, embed, index)
- Time a chat request and see how much of it is the LLM call

**Possible failure → upgrade:** none expected. This lesson is about **locating** the slow part, not fixing it. What we learn here decides which fix is right in 1.4.

---

## Lesson 1.4 — The freezing problem, and the fix ✅ written
📄 [1.4-freezing-and-the-fix.md](1.4-freezing-and-the-fix.md)

**Result:** F-002 confirmed: during a 50-page upload, a health check waited 10.7 s. Fix U-001 (`asyncio.to_thread`) brought health p95 during uploads to 31 ms. Upload time unchanged.

**Original plan:**
*Status: planned*

**Problem:** while one person uploads a big PDF, does everyone else's chat freeze?

**You'll learn:**
- **Concurrency vs parallelism:**
  - *Concurrency* = one cook juggling several dishes, switching while each one simmers
  - *Parallelism* = several cooks, each working on a dish at the same moment
- **The event loop:** our app is one waiter serving many tables. That only works if no table makes the waiter stand still.
- **What `async def` really does:** it lets the waiter *switch* while waiting. It does **not** add more waiters.
- **Blocking code:** a slow calculation inside `async def` holds the waiter hostage, and every other table waits.

**Predict:** will `/api/health` stay at about 2 ms during a big upload?

**Test:** send health checks continuously, before and *during* a large upload, and compare p50/p95.

**Failure → fix, in the same lesson:** if health latency jumps during the upload, we log it, then apply the **smallest** fix:
- **`asyncio.to_thread` / thread pool:** hand the heavy dish to an assistant so the waiter keeps serving
- **Python's GIL:** only one thread runs Python code at a time. Threads help when waiting (I/O), and help less with pure calculation.
- **Process pool / Uvicorn workers:** separate kitchens. Real parallel CPU work, but each one costs memory.
- **"Not frozen" ≠ "faster":** we re-run the same test and check both health latency *and* upload time.

Before/after numbers go into the Upgrade Log.

---

## Lesson 1.5 — Bigger server, containers and cold start
*Status: planned*

**Problem:** would a bigger machine fix things? Why does the very first request after a quiet period take so long? And can we just run more workers?

**You'll learn:**
- **Vertical scaling:** a bigger machine. Easy, but it has a ceiling and costs more.
- **Horizontal scaling:** more machines. Preview of Chapter 2.
- **Containers:** our app packaged with everything it needs, running with a **fixed CPU and memory limit** (1 CPU, 2 GB)
- **Out-of-memory (OOM):** each worker loads its own embedding model. More workers can mean the container runs out of memory and gets killed.
- **Cold start:** the app sleeps when nobody uses it (scale-to-zero). Waking up and loading the model costs time.
- **Capacity estimate:** “one copy can serve X”, the number we carry into Chapter 2

**Test:**
- Compare 1 CPU vs 2 CPUs on Azure for uploads and health
- Measure memory with 1 vs 2 workers
- Measure the first request after the app has been asleep vs a warm request

**Possible failure → upgrade:** only if cold start, memory or capacity is measurably unacceptable. Then we compare options (and their monthly cost) before changing anything.

---

## End of Chapter 1 checkpoint

You can fill in this sentence with **real numbers from our tests**:

> “One copy of the app handles ___ health requests/sec, ___ uploads/min and ___ chats/min. The slowest part is ___, because it is ___-bound. During a big upload, other users ___. A cold start costs ___ seconds, and each worker needs about ___ MB of memory.”

And you know **why one server isn't enough**, which leads into Chapter 2.
