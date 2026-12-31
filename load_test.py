"""Small async smoke/load probe; safe for a local development instance only."""
import argparse
import asyncio
import time
from uuid import uuid4

import httpx


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://localhost:8000")
    parser.add_argument("--requests", type=int, default=100)
    parser.add_argument("--concurrency", type=int, default=10)
    args = parser.parse_args()
    semaphore = asyncio.Semaphore(args.concurrency)
    latencies: list[float] = []
    failures = 0

    async with httpx.AsyncClient(base_url=args.url, timeout=10) as client:
        async def hit(index: int) -> None:
            nonlocal failures
            async with semaphore:
                start = time.perf_counter()
                try:
                    response = await client.get("/api/summary?period=hourly")
                    if response.status_code != 200:
                        failures += 1
                    else:
                        latencies.append((time.perf_counter() - start) * 1000)
                except httpx.HTTPError:
                    failures += 1
        started = time.perf_counter()
        await asyncio.gather(*(hit(index) for index in range(args.requests)))
        elapsed = time.perf_counter() - started

    ordered = sorted(latencies)
    p95 = ordered[min(len(ordered) - 1, int(len(ordered) * .95))] if ordered else 0
    print(f"requests={args.requests} concurrency={args.concurrency} failures={failures} elapsed={elapsed:.2f}s throughput={len(latencies) / elapsed:.1f} req/s p95={p95:.1f}ms")


if __name__ == "__main__":
    asyncio.run(main())
