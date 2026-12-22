# Failure Ledger

**The rule of this course:** we only upgrade the app when we have *seen it fail*.

```text
Test ──► something breaks or gets slow ──► log it (F-xxx, 🔎 Observed)
                                                 │
         prove WHY with a test ◄─────────────────┘  (🧪 Confirmed)
                 │
         smallest fix (U-xxx) ──► same test again ──► before/after numbers (✅ Verified)
```

**No failure = no upgrade.** Measurement tools are not upgrades; they're listed separately.

**Status key:** 🔎 Observed (seen, cause unproven) · 🧪 Confirmed (cause proven) · 🔧 Fixed (change made) · ✅ Verified (re-tested after fix) · ⚪ Closed, no app change

---

## Summary

| ID | Lesson found → resolved | Failure | Root cause | Fix | Status |
|---|---|---|---|---|---|
| [F-001](#f-001--throughput-collapse-at-50-concurrent-requests) | 1.1 → 1.2 | Throughput "dropped" at 50 concurrent requests | Load tester was the bottleneck, not the app | Better test tool (`--processes`) | ⚪ Closed, no app change |
| [F-002](#f-002--uploads-freeze-every-other-request) | 1.3 → 1.4 | A big upload freezes every other user | Blocking calls inside `async def` with no `await` | [U-001](#upgrade-log): `asyncio.to_thread` | ✅ Verified |

---

## Failure details

### F-001 — Throughput collapse at 50 concurrent requests
| | |
|---|---|
| **Found in** | Lesson 1.1 |
| **Test** | `GET /api/health`, 200 requests each at 1, 10 and 50 concurrent, one load-tester process, same laptop |
| **Expected** | Latency rises with concurrency; throughput stays flat around 440 req/s |
| **What happened** | At 50 concurrent: p95 **715 ms** and throughput **dropped to 167 req/s** |
| **Investigation (1.2)** | Measured CPU of both processes. The app was only **19–34% busy**, while the single load-tester process used a full core (its CPU per request grew 3 → 12 ms as connections increased). |
| **Proof** | With load split over **4 tester processes** on separate cores: **400–433 req/s**, app ~93% busy |
| **Root cause** | 🧪 The measuring tool couldn't generate enough load. **Not an app problem.** |
| **Action** | No app change. Tool upgraded: `load_test.py --processes N`; `run_experiment.ps1` pins the app to 1 core and the tester to other cores. |
| **Status** | ⚪ Closed, no app change |
| **Lesson learned** | Before blaming the system, check that the load generator isn't the bottleneck. |

### F-002 — Uploads freeze every other request
| | |
|---|---|
| **Found in** | Lesson 1.3 (observed) |
| **Test (1.3)** | Uploaded a 150-page synthetic PDF (600 chunks) to the app pinned to 1 core |
| **What we saw** | App CPU **97% busy for 33 s**; embedding = 97% of the time (~53 ms per chunk). Suspected that nothing else could be served meanwhile. |
| **Confirming test (1.4)** | `run_freeze_test.ps1`: health check every 100 ms, before and during a 50-page upload (~11 s) |
| **Result before fix** | During the upload: only **2 of ~108** health checks answered; worst wait **10,718 ms** (normal: 7.5 ms p50) |
| **Root cause** | 🧪 `upload_document` is `async def`, but parse, chunk, embed and index were plain blocking calls with **no `await`**. The event loop's own thread was stuck inside them, so it couldn't serve anyone. (Not the GIL: PyTorch releases it, but no other thread was available to run requests.) |
| **Fix** | [U-001](#upgrade-log) |
| **Result after fix** | **97 of ~110** answered; p95 **31 ms**, worst 140 ms. Upload time unchanged (10.8 → 11.0 s). |
| **Regression test** | `tests/test_api.py::test_upload_does_not_block_other_requests`: embedding takes 0.5 s; a health check mid-upload must answer within 0.25 s |
| **Status** | ✅ Verified |
| **Lesson learned** | `async def` only *allows* switching at an `await`. Unblocking is not the same as speeding up. |

---

## Upgrade Log

Every upgrade points to a failure and records before/after numbers from the **same test**.

| ID | Fixes | Lesson | Change | Before | After | Trade-off |
|---|---|---|---|---|---|---|
| U-001 | F-002 | 1.4 | In `upload_document`, the 7 blocking steps (save, parse, chunk, model load, embed, store open, index) run in a worker thread via `asyncio.to_thread` | Health during upload: 2 of ~108 answered, p95 **10,718 ms** | 97 of ~110 answered, p95 **31 ms**, max 140 ms | Upload **not faster** (same CPU work). On 1 core, the worker thread and event loop still share the CPU, so health checks during an upload are slightly slower (p95 31 ms vs 11 ms idle). |

---

## Open risks (seen or suspected, not yet tested)

Logged so we don't forget them. They become failures only when a test shows real harm.

| Risk | Why we suspect it | Where we'll test it |
|---|---|---|
| Two large uploads at once share one core, so each takes about twice as long | 1.3 measured ~32 s of CPU per 150-page upload; U-001 doesn't add CPU | Lesson 1.5 (more cores and workers), Chapter 3 (background workers) |
| Other routes may also call blocking code inside `async def` | U-001 only fixed the upload route | Freeze-test other heavy routes when a lesson needs them |
| No latency targets (SLOs) defined, so "slow" can't be judged pass/fail | Discussed after 1.2 | Before the Chapter 1 checkpoint |

---

## Test-environment issues (not app failures)

Problems with our *test setup*, recorded so the next test doesn't repeat them.

| Lesson | Issue | Workaround |
|---|---|---|
| 1.2 | Leftover server from an earlier test was still holding the test port, so results hit the wrong process | Scripts now check the port is free before starting |
| 1.2 | PowerShell blocks running `.ps1` scripts (execution policy) | Run with `powershell -ExecutionPolicy Bypass -File ...` |
| 1.3 | Uploads returned 400: local `.env` has multi-tenant mode on, so the `X-Tenant-ID` header is required | Test scripts send `X-Tenant-ID: scaling-test` |
| 1.3 | Corporate proxy (Zscaler) blocks Groq from this laptop | Chat tests run against local Ollama; same "waiting on another service" pattern |
| 1.3 | OpenAI key has no credits left (429 insufficient_quota) | Same as above. Top up the key or test on Azure for provider-specific numbers. |

---

## Tools added (not upgrades)

| Tool | Why we needed it | Lesson |
|---|---|---|
| `scripts/load_test.py` | Measure what users feel: client-side p50/p95/p99, throughput, errors | 1.1 |
| `load_test.py --processes N`; non-2xx counted as errors | F-001: one tester process couldn't generate enough load. A sign-in redirect (302) must not count as success. | 1.2 |
| `scripts/run_experiment.ps1` | App pinned to 1 core (like Azure's 1 CPU), run the load test, stop the app, in one command (~35 s) | 1.2 |
| `scripts/make_test_pdf.py` | Synthetic logistics PDFs of any page count; no personal data, no extra libraries | 1.3 |
| `scripts/freeze_test.py` + `scripts/run_freeze_test.ps1` | Health checks every 100 ms before and during an upload, in one command; shows whether the app freezes | 1.4 |
