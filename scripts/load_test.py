"""
Minimal load tester for scaling step S0/S1.

Sends N requests at a fixed concurrency and reports latency percentiles,
throughput and error rate. Also prints the X-Request-ID of the slowest
request so you can find it in the JSON logs / Log Analytics.

Examples:
    python scripts/load_test.py --path /api/health --requests 200 --concurrency 1,10,50
    python scripts/load_test.py --path /api/upload --method POST --file data/sample.pdf \
        --requests 5 --concurrency 1,5
"""
import argparse
import asyncio
import json
import math
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

import httpx


@dataclass
class Result:
    latency_ms: float
    status: int | None
    request_id: str = ""
    error: str = ""


@dataclass
class Summary:
    concurrency: int
    requests: int
    errors: int
    wall_s: float
    p50: float
    p95: float
    p99: float
    max: float
    slowest_request_id: str = ""
    status_counts: dict[int | str, int] = field(default_factory=dict)

    @property
    def rps(self) -> float:
        return self.requests / self.wall_s if self.wall_s > 0 else 0.0

    @property
    def error_pct(self) -> float:
        return 100.0 * self.errors / self.requests if self.requests else 0.0


def percentile(values: list[float], pct: float) -> float:
    """Nearest-rank percentile: the smallest value with at least pct% of samples <= it."""
    if not values:
        return 0.0
    ordered = sorted(values)
    rank = max(1, math.ceil(pct / 100.0 * len(ordered)))
    return ordered[rank - 1]


def summarize(results: list[Result], concurrency: int, wall_s: float) -> Summary:
    latencies = [r.latency_ms for r in results]
    # Anything other than 2xx counts as an error, so a sign-in redirect (302) can't pass as a fast success.
    errors = sum(1 for r in results if r.error or r.status is None or not 200 <= r.status < 300)
    counts: dict[int | str, int] = {}
    for r in results:
        key = r.status if r.status is not None else "error"
        counts[key] = counts.get(key, 0) + 1
    slowest = max(results, key=lambda r: r.latency_ms) if results else None
    return Summary(
        concurrency=concurrency,
        requests=len(results),
        errors=errors,
        wall_s=wall_s,
        p50=percentile(latencies, 50),
        p95=percentile(latencies, 95),
        p99=percentile(latencies, 99),
        max=max(latencies, default=0.0),
        slowest_request_id=slowest.request_id if slowest else "",
        status_counts=counts,
    )


async def _one_request(client: httpx.AsyncClient, args: argparse.Namespace) -> Result:
    kwargs: dict = {}
    if args.json:
        kwargs["json"] = json.loads(args.json)
    if args.file:
        path = Path(args.file)
        kwargs["files"] = {"file": (path.name, path.read_bytes())}
    started = time.perf_counter()
    try:
        response = await client.request(args.method, args.path, **kwargs)
        return Result(
            latency_ms=(time.perf_counter() - started) * 1000,
            status=response.status_code,
            request_id=response.headers.get("X-Request-ID", ""),
        )
    except httpx.HTTPError as exc:
        return Result(latency_ms=(time.perf_counter() - started) * 1000, status=None, error=type(exc).__name__)


async def _collect(
    args: argparse.Namespace,
    concurrency: int,
    requests: int,
    transport: httpx.AsyncBaseTransport | None = None,
) -> tuple[list[Result], float, float]:
    """Send `requests` requests with at most `concurrency` in flight; return results and wall-clock start/end."""
    semaphore = asyncio.Semaphore(concurrency)
    headers = dict(h.split(":", 1) for h in args.header)
    headers = {k.strip(): v.strip() for k, v in headers.items()}
    limits = httpx.Limits(max_connections=concurrency, max_keepalive_connections=concurrency)

    async with httpx.AsyncClient(
        base_url=args.url, headers=headers, timeout=args.timeout, limits=limits, transport=transport
    ) as client:
        async def guarded() -> Result:
            async with semaphore:
                return await _one_request(client, args)

        started = time.time()
        results = await asyncio.gather(*(guarded() for _ in range(requests)))
        ended = time.time()
    return list(results), started, ended


async def run_level(
    args: argparse.Namespace, concurrency: int, transport: httpx.AsyncBaseTransport | None = None
) -> Summary:
    """Send args.requests requests with at most `concurrency` in flight at once."""
    results, started, ended = await _collect(args, concurrency, args.requests, transport)
    return summarize(results, concurrency, ended - started)


def split_evenly(total: int, parts: int) -> list[int]:
    """Split `total` into `parts` near-equal positive shares (fewer parts if total is small)."""
    parts = max(1, min(parts, total))
    return [total // parts + (1 if i < total % parts else 0) for i in range(parts)]


def _collect_in_process(args: argparse.Namespace, concurrency: int, requests: int) -> tuple[list[Result], float, float]:
    return asyncio.run(_collect(args, concurrency, requests))


def run_level_multi(args: argparse.Namespace, concurrency: int) -> Summary:
    """Spread one concurrency level over several processes, so the load tester itself isn't the bottleneck.

    One Python process runs its event loop on one CPU core; at high concurrency it can saturate
    before the server does (see Failure Ledger F-001).
    """
    conc_shares = split_evenly(concurrency, args.processes)
    req_shares = split_evenly(args.requests, len(conc_shares))
    with ProcessPoolExecutor(max_workers=len(conc_shares)) as pool:
        parts = list(pool.map(_collect_in_process, [args] * len(conc_shares), conc_shares, req_shares))
    results = [r for part in parts for r in part[0]]
    wall_s = max(p[2] for p in parts) - min(p[1] for p in parts)
    return summarize(results, concurrency, wall_s)


def print_table(summaries: list[Summary], args: argparse.Namespace) -> None:
    print(f"\n{args.method} {args.url}{args.path}  ({args.requests} requests per level)\n")
    print(f"{'conc':>5} {'p50 ms':>9} {'p95 ms':>9} {'p99 ms':>9} {'max ms':>9} {'req/s':>8} {'err %':>6}  statuses")
    for s in summaries:
        statuses = ", ".join(f"{k}:{v}" for k, v in s.status_counts.items())
        print(
            f"{s.concurrency:>5} {s.p50:>9.1f} {s.p95:>9.1f} {s.p99:>9.1f} {s.max:>9.1f} "
            f"{s.rps:>8.1f} {s.error_pct:>6.1f}  {statuses}"
        )
    print("\nSlowest request IDs (search these in logs):")
    for s in summaries:
        print(f"  concurrency {s.concurrency}: {s.slowest_request_id or '-'}")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Simple concurrent load tester.")
    parser.add_argument("--url", default="http://localhost:8000", help="Base URL")
    parser.add_argument("--path", default="/api/health")
    parser.add_argument("--method", default="GET")
    parser.add_argument("--json", help="JSON body string")
    parser.add_argument("--file", help="File to send as multipart field 'file'")
    parser.add_argument("--header", action="append", default=[], help="Extra header 'Name: value'")
    parser.add_argument("--requests", type=int, default=50, help="Requests per concurrency level")
    parser.add_argument("--concurrency", default="1,10,50", help="Comma-separated levels")
    parser.add_argument("--timeout", type=float, default=120.0, help="Per-request timeout in seconds")
    parser.add_argument(
        "--processes", type=int, default=1,
        help="Split each level across this many load-generator processes (use 4+ for concurrency >= 50)",
    )
    args = parser.parse_args(argv)
    args.method = args.method.upper()
    args.levels = [int(x) for x in args.concurrency.split(",") if x.strip()]
    if args.requests < 1 or args.processes < 1 or any(level < 1 for level in args.levels):
        parser.error("--requests, --processes and --concurrency levels must be >= 1")
    return args


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)
    if args.processes > 1:
        summaries = [run_level_multi(args, level) for level in args.levels]
    else:
        summaries = [asyncio.run(run_level(args, level)) for level in args.levels]
    print_table(summaries, args)


if __name__ == "__main__":
    main()
