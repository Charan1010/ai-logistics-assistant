# Chapter 2 — Many Copies: The Shared-State Problem

⬅ [Course map](../README.md) · [Failure Ledger](../FAILURE_LEDGER.md)

## The story

Chapter 1 showed one server has a limit. The obvious idea: **run several copies and split the traffic.**

We try it. Then strange bugs appear:
- A user's chat “forgets” what they said a minute ago.
- A document they just uploaded “isn't found”.
- After a restart, everything is gone.

```text
              ┌──► Copy A  (has your chat history, has your PDF)
User ──► LB ──┤
              └──► Copy B  (has NOTHING about you)
```

This chapter explains **why**: our app keeps important things **inside itself**. Then we move them out, one by one, until any copy can serve any user.

```text
2.1  See the bug           → why copies break our app
2.2  Move chat memory out  → shared sessions
2.3  Move files/data out   → storage that survives crashes
2.4  Move vectors out      → one shared search index
2.5  Now add copies        → load balancing + autoscaling
```

> **Why this order?** If we add copies (2.5) before moving state out (2.2–2.4), the app gives wrong answers. Correctness comes before speed.

---

## Lesson 2.1 — Why copies break our app

**Problem:** we run 2 copies and users see missing chats and missing documents.

**You'll learn:**
- **State:** anything the app remembers between requests
- **Stateful vs stateless:** a stateless copy can be killed or replaced without anyone noticing
- **Where our app hides state:** chat sessions in memory, Planner jobs in-process, Chroma on local disk, uploaded files on local disk
- **Why “sticky sessions”** (always send a user to the same copy) is a trap: it breaks on restarts and uneven load

**Test:** run 2 copies locally behind a simple load balancer; chat and upload; watch requests land on different copies.

**Expected failure → ledger:** lost chat context and missing documents across copies.

---

## Lesson 2.2 — Shared session memory

**Problem:** chat history and Planner jobs live in one process's memory.

**You'll learn:** in-memory vs shared store; Redis vs database for sessions; TTL (auto-expiry); what happens on restart.

**Test:** restart the app mid-conversation; switch copies mid-conversation.

**Upgrade (only if 2.1 failed):** move sessions and job state to a shared store; re-run the test to prove it's fixed.

---

## Lesson 2.3 — Files and data that survive

**Problem:** uploaded files and document info live on the container's disk, which disappears when the container is replaced.

**You'll learn:** Blob storage for files; SQL vs NoSQL for metadata; indexes (why lookups stay fast); transactions (all-or-nothing); connection pools (why opening a DB connection per request is slow).

**Test:** upload, then restart or replace the container; what survived?

**Upgrade (only if data was lost):** files → Blob Storage, document info → database. Links to the app's planned Feature 16 (durable storage).

---

## Lesson 2.4 — One shared search index

**Problem:** each copy has its own Chroma on local disk, so copies see different documents.

**You'll learn:** what a vector database does; how approximate search (HNSW) stays fast with millions of vectors; options (Azure AI Search, pgvector, Chroma server) and their trade-offs; filtering by user or tenant.

**Test:** upload via copy A, search via copy B.

**Upgrade (only if search misses documents):** move to a shared vector store, and check answer quality hasn't dropped (links to Feature 15, RAG evaluation).

---

## Lesson 2.5 — Load balancer and autoscaling

**Problem:** now that copies are interchangeable, do more copies really give more capacity?

**You'll learn:** load balancer (traffic splitter); replicas; health and readiness checks; autoscaling rules in Azure Container Apps; scale-out delay; graceful shutdown.

**Test:** load test with 1, 2 and 4 copies on Azure; watch throughput, p95 and replica count.

**Expected finding:** more copies help health and retrieval, but **not** chat if the LLM provider is the limit. That's the setup for Chapter 4.

---

## End of Chapter 2 checkpoint

> “Any copy can serve any user. With N copies we handle ___ requests/sec. Scaling stopped helping at ___ because ___.”
