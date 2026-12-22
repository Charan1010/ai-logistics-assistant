# Chapter 4 — Scaling the AI Part

⬅ [Course map](../README.md) · [Failure Ledger](../FAILURE_LEDGER.md)

## The story

Our servers scale. Uploads run in the background. Now **many people chat at the same time**, and new problems appear:

- Chats get slower even though our servers are mostly idle.
- The LLM provider starts returning “429 Too Many Requests”.
- The monthly bill jumps.
- One Planner task makes 15 LLM calls and runs for a minute.

```text
Our servers:  ▓░░░░░░░░░  10% busy
LLM provider: ▓▓▓▓▓▓▓▓▓▓  at its limit   ← the real bottleneck is outside our app
```

```text
4.1  Find the real limit   → the LLM
4.2  Don't repeat work     → caching
4.3  Protect the system    → limits, timeouts, circuit breakers
4.4  Tame the agents       → step limits and cost
4.5  Run our own model?    → when self-hosting makes sense
```

---

## Lesson 4.1 — The LLM is the bottleneck

**Problem:** adding servers doesn't make chat faster.

**You'll learn:** rate limits (requests/min and tokens/min); why tokens, not requests, drive cost and speed; streaming (the first word appears sooner, even if total time is the same); time-to-first-token vs total time.

**Test:** chat load test with increasing users until we see 429 errors; measure tokens and cost per chat.

**Expected failure → ledger:** rate-limit errors and slow responses under load.

---

## Lesson 4.2 — Caching

**Problem:** many users ask similar questions; we pay and wait every time.

**You'll learn:** what to cache (embeddings, search results, full answers); exact vs semantic caching; TTL and staleness (when a cached answer is wrong because documents changed); hit rate.

**Test:** replay repeated and similar questions; measure hit rate and latency saved.

**Upgrade (only if repeats are common enough to matter):** add the cache layer with the best measured payoff.

---

## Lesson 4.3 — Protecting the system

**Problem:** one heavy user, or a slow LLM, can drag everyone down.

**You'll learn:** rate limiting per user; backpressure (saying “not now” instead of drowning); timeouts; retries with jitter; circuit breakers (stop calling a broken service for a while); fallbacks.

**Test:** flood from one user; simulate the LLM being slow or down.

---

## Lesson 4.4 — Scaling agents

**Problem:** Agent and Planner requests vary wildly: 1 LLM call or 15, 2 seconds or 60.

**You'll learn:** tool-call latency; step limits; runaway loops; cost per task; running independent tool calls in parallel.

**Test:** measure steps, time and tokens per Planner task under load.

---

## Lesson 4.5 — Self-hosted models (concepts)

**Problem:** at very large scale, API costs or limits might push us to run our own model.

**You'll learn (on paper):** GPU serving; continuous batching; KV cache; vLLM and Ray Serve; cost per million tokens, API vs self-hosted.

**Outcome:** a clear rule for when self-hosting is worth it. We only build it if the numbers say so.

---

## End of Chapter 4 checkpoint

> “Chat capacity is limited by ___ at ___ chats/min. Caching saves ___%. One user can't exceed ___. A Planner task costs about ___ tokens.”
