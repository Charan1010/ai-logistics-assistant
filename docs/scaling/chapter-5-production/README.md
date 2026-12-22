# Chapter 5 — Running It Like Production

⬅ [Course map](../README.md) · [Failure Ledger](../FAILURE_LEDGER.md)

## The story

The system now scales. But in production, things fail at 3 a.m., and the first person to notice shouldn't be a customer.

This chapter is about **seeing**, **proving** and **defending**:

```text
5.1  See inside      → where did this slow request spend its time?
5.2  Break it        → does it survive real load and real failures?
5.3  Defend it       → can you explain every box in the design?
```

---

## Lesson 5.1 — Seeing inside the system

**Problem:** a user says “my question took 20 seconds”. Where did the time go: API, search, LLM, or a tool?

**You'll learn:**
- **Logs vs metrics vs traces:** a diary vs a dashboard vs a GPS track of one request
- **Distributed tracing (OpenTelemetry):** follow one request across services
- **SLOs:** “99% of chats answer in under 5 s”; error budgets
- **Alerts** that fire on symptoms users feel, not on noise

**Test:** trace one slow chat end to end in Azure; set one SLO and one alert.

---

## Lesson 5.2 — Breaking it on purpose

**Problem:** we've tested parts. Does the whole system hold up?

**You'll learn:** realistic load tests (mixed chat and uploads); fault injection (kill containers, slow the database, cut the LLM); capacity planning; cost per user.

**Test:** full load and failure run on Azure. Every failure goes into the ledger.

---

## Lesson 5.3 — Final design

**Problem:** could you design this for a much bigger company, and explain why?

**Exercise:** design for **100,000 uploads/day and 10,000 users at the same time**:
- Write down your assumptions
- Do the capacity math
- Estimate the cost
- List the failure modes and how each one is handled
- List the alternatives you rejected, and why

**Outcome:** an architecture you can draw on a whiteboard and defend in an interview, backed by real numbers and real failures from this course.

---

## End of course checkpoint

> “I can explain how this system behaves with 10 vs 10,000 users, where it breaks first, how it recovers, and why I chose each component, with numbers from my own tests.”
