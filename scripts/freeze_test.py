"""
Freeze test: does one upload block every other request?

Sends a health check every 100 ms (baseline), then starts an upload and keeps
checking health until the upload finishes. If the event loop is blocked, health
checks sent during the upload stall until it completes.

Example:
    python scripts/freeze_test.py --url http://127.0.0.1:8012 --file test_50.pdf --tenant scaling-test
"""
import argparse
import asyncio
import time
from pathlib import Path

import httpx

from load_test import percentile


async def ping_loop(client: httpx.AsyncClient, stop: asyncio.Event, out: list[float], interval: float) -> None:
    while not stop.is_set():
        started = time.perf_counter()
        await client.get("/api/health")
        out.append((time.perf_counter() - started) * 1000)
        await asyncio.sleep(interval)


async def run(args: argparse.Namespace) -> None:
    path = Path(args.file)
    headers = {"X-Tenant-ID": args.tenant} if args.tenant else {}
    async with httpx.AsyncClient(base_url=args.url, timeout=300) as client:
        baseline: list[float] = []
        stop = asyncio.Event()
        pinger = asyncio.create_task(ping_loop(client, stop, baseline, args.interval))
        await asyncio.sleep(args.baseline_seconds)
        stop.set()
        await pinger

        during: list[float] = []
        stop = asyncio.Event()
        pinger = asyncio.create_task(ping_loop(client, stop, during, args.interval))
        started = time.perf_counter()
        response = await client.post(
            "/api/documents/upload",
            files={"file": (path.name, path.read_bytes(), "application/pdf")},
            headers=headers,
        )
        upload_s = time.perf_counter() - started
        stop.set()
        await pinger

    expected = upload_s / args.interval
    print(f"Upload: HTTP {response.status_code} in {upload_s:.1f} s")
    print(f"{'':22}{'checks':>7}{'p50 ms':>10}{'p95 ms':>10}{'max ms':>10}")
    for label, values in (("Health, before upload", baseline), ("Health, during upload", during)):
        print(f"{label:22}{len(values):>7}{percentile(values, 50):>10.1f}"
              f"{percentile(values, 95):>10.1f}{max(values, default=0):>10.1f}")
    print(f"Health checks answered during upload: {len(during)} (about {expected:.0f} if nothing was blocked)")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--file", required=True)
    parser.add_argument("--tenant", default="")
    parser.add_argument("--interval", type=float, default=0.1, help="Seconds between health checks")
    parser.add_argument("--baseline-seconds", type=float, default=3.0)
    asyncio.run(run(parser.parse_args()))


if __name__ == "__main__":
    main()
