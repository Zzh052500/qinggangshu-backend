"""并发压测：按 N 并发混合打 /api/stats、/api/tickets、/api/sku，检查有无 5xx / database is locked。

用法（先起服务）：
    uv run python scripts/stress_test.py --base-url http://127.0.0.1:8000 --workers 50
"""
import argparse
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from statistics import mean

import requests


def percentile(values, p):
    if not values:
        return 0.0
    values = sorted(values)
    k = min(len(values) - 1, int(round((p / 100) * (len(values) - 1))))
    return values[k]


def run_batch(kind, items, fn, workers):
    results = []

    def one(item):
        t0 = time.perf_counter()
        status, err = fn(item)
        return kind, status, err, (time.perf_counter() - t0) * 1000

    with ThreadPoolExecutor(max_workers=workers) as ex:
        results = list(ex.map(one, items))
    return results


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", default="http://127.0.0.1:8000")
    ap.add_argument("--workers", type=int, default=50)
    ap.add_argument("--stats", type=int, default=50, help="并发 POST /api/stats 数量")
    ap.add_argument("--tickets", type=int, default=10, help="并发 POST /api/tickets 数量")
    ap.add_argument("--gets", type=int, default=50, help="并发 GET /api/sku 数量（可带 --sku-id）")
    ap.add_argument("--sku-id", default="HZXT-INC-001")
    args = ap.parse_args()
    base = args.base_url.rstrip("/")

    def post_stats(i):
        r = requests.post(
            f"{base}/api/stats",
            json={
                "session_id": f"stress-{i % 10}",
                "event_type": "turn",
                "modality": "voice",
                "intent": "price_query",
                "sku_id": args.sku_id,
                "latency_ms": 800,
                "user_text_masked": f"压测文本 {i}",
                "response_summary": "压测回复",
            },
            timeout=15,
        )
        bad = r.status_code >= 400 or "locked" in r.text.lower()
        return r.status_code, (None if not bad else r.text[:200])

    def post_ticket(i):
        r = requests.post(
            f"{base}/api/tickets",
            json={
                "session_id": f"stress-{i % 10}",
                "category": "service",
                "sub_category": "stress_test",
                "summary": f"压测工单 {i}",
            },
            timeout=15,
        )
        bad = r.status_code >= 400 or "locked" in r.text.lower()
        return r.status_code, (None if not bad else r.text[:200])

    def get_sku(_):
        r = requests.get(f"{base}/api/sku/{args.sku_id}", timeout=15)
        bad = r.status_code != 200 or "locked" in r.text.lower()
        return r.status_code, (None if not bad else r.text[:200])

    batches = [
        ("POST /api/stats", [run_batch("stats", range(args.stats), post_stats, args.workers)]),
        ("POST /api/tickets", [run_batch("tickets", range(args.tickets), post_ticket, args.workers)]),
        ("GET /api/sku/{id}", [run_batch("gets", range(args.gets), get_sku, args.workers)]),
    ]

    failed = 0
    print(f"并发数 {args.workers}  base={base}")
    for name, (results,) in batches:
        statuses = {}
        lat = []
        errs = []
        for _, status, err, ms in results:
            statuses[status] = statuses.get(status, 0) + 1
            lat.append(ms)
            if err:
                errs.append(err)
        failed += len(errs)
        print(
            f"{name:<18} n={len(results):<3} 状态={statuses} "
            f"耗时 ms: mean={mean(lat):.1f} p50={percentile(lat,50):.1f} "
            f"p95={percentile(lat,95):.1f} max={max(lat):.1f}"
        )
        for e in errs[:3]:
            print(f"  失败样本: {e}")
    if failed:
        print(f"FAIL: {failed} 个请求失败")
        return 1
    print("PASS: 全部成功，无 5xx / database is locked")
    return 0


if __name__ == "__main__":
    sys.exit(main())
