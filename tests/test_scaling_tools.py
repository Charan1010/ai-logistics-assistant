import asyncio
import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import load_test  # noqa: E402


def test_percentile_nearest_rank():
    values = [float(v) for v in range(1, 101)]
    assert load_test.percentile(values, 50) == 50
    assert load_test.percentile(values, 95) == 95
    assert load_test.percentile(values, 99) == 99
    assert load_test.percentile([7.0], 99) == 7.0
    assert load_test.percentile([], 95) == 0.0


def test_summarize_counts_http_and_transport_errors():
    results = [
        load_test.Result(10, 200, "a"),
        load_test.Result(30, 500, "slow"),
        load_test.Result(20, None, error="ConnectError"),
        load_test.Result(5, 302, "redirect"),
    ]
    summary = load_test.summarize(results, concurrency=2, wall_s=2.0)
    assert summary.errors == 3
    assert summary.error_pct == 75.0
    assert summary.rps == 2.0
    assert summary.slowest_request_id == "slow"
    assert summary.status_counts == {200: 1, 500: 1, "error": 1, 302: 1}


def test_run_level_never_exceeds_concurrency():
    in_flight = 0
    peak = 0

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal in_flight, peak
        in_flight += 1
        peak = max(peak, in_flight)
        await asyncio.sleep(0.01)
        in_flight -= 1
        return httpx.Response(200, headers={"X-Request-ID": "rid"})

    args = load_test.parse_args(["--requests", "20", "--concurrency", "4"])
    summary = asyncio.run(load_test.run_level(args, 4, transport=httpx.MockTransport(handler)))

    assert summary.requests == 20
    assert summary.errors == 0
    assert peak == 4


def test_split_evenly_never_creates_empty_shares():
    assert load_test.split_evenly(100, 4) == [25, 25, 25, 25]
    assert load_test.split_evenly(10, 4) == [3, 3, 2, 2]
    assert load_test.split_evenly(2, 4) == [1, 1]
