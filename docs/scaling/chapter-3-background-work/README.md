# Chapter 3 — Heavy Work Off the Front Door

⬅ [Course map](../README.md) · [Failure Ledger](../FAILURE_LEDGER.md)

## The story

We have many copies now. But when someone uploads a 150-page PDF, **one copy is busy for a long time**, and the user stares at a spinner until it's done. If the connection drops, the work is lost.

Restaurant analogy:

```text
Today:   Waiter takes your order → goes into the kitchen → cooks it himself → comes back
         (nobody else gets served meanwhile)

Better:  Waiter takes your order → pins the ticket on the kitchen rail → serves the next table
         Cooks pick up tickets when they're free
```

The ticket rail is a **queue**. The cooks are **workers**.

```text
3.1  The ticket rail       → queues and workers
3.2  When a cook drops it  → failures, retries, duplicates
3.3  A million tickets     → large-scale ingestion
```

---

## Lesson 3.1 — Queues and workers

**Problem:** upload requests hold a server for the whole parse → chunk → embed → index pipeline.

**You'll learn:**
- **Producer / consumer:** the API puts a job on the queue; a worker takes it
- **“202 Accepted”:** “got it, working on it”, plus a job ID to check progress
- **Acknowledgment:** a worker says “done” only after finishing, so a crash doesn't lose the job
- **Competing consumers:** many workers sharing one queue
- **Scaling workers on queue length** instead of on HTTP traffic
- **Queue vs pub/sub; Service Bus vs Kafka vs RabbitMQ vs SQS**, compared, not all built

**Test:** upload 20 files at once; check API latency stays low while workers drain the queue.

**Upgrade (only if Chapter 1–2 tests showed uploads hurting other users):** move ingestion behind Azure Service Bus with a separate worker container.

---

## Lesson 3.2 — When things fail

**Problem:** workers crash, messages arrive twice, some files are broken.

**You'll learn:**
- **Retries with backoff:** wait 1 s, 2 s, 4 s… instead of hammering
- **Idempotency:** doing the same job twice gives the same result, with no duplicate chunks
- **Dead-letter queue:** where broken jobs go after N failed tries, so they don't block everything
- **Poison messages, lock timeouts, at-least-once delivery**

**Test:** kill a worker mid-job; send the same upload twice; upload a corrupted file.

**Expected failures → ledger:** duplicates, stuck jobs, or lost jobs, each fixed one at a time.

---

## Lesson 3.3 — Ingesting a million documents

**Problem:** what if a customer wants to load 1,000,000 documents?

**You'll learn:**
- **Batching:** embedding 64 chunks at once is much faster than 64 times one
- **CPU vs GPU** for embeddings
- **Pipeline stages:** parsing, embedding and indexing at different speeds
- **Bulk writes** to the vector store
- **When Ray Data or Spark beats “just more queue workers”**, and when it doesn't

**Test:** measure batch size vs throughput; do capacity math for 1M documents (time and cost).

---

## End of Chapter 3 checkpoint

> “Uploads no longer block users. A worker processes ___ documents/min. Failures are retried; duplicates are prevented by ___. One million documents would take ___ hours with ___ workers.”
