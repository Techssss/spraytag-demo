"""Run the deterministic benchmark and write results.json."""
from __future__ import annotations

import json
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from detector_v2 import SprayDetectorV2
from lab_v2 import run_cases


def complexity_bomb(samples: int = 30) -> list[float]:
    detector = SprayDetectorV2(fp_key=b"benchmark-key" * 2, max_fingerprints=100_000)
    timings = []
    for i in range(samples):
        start = time.perf_counter()
        for j in range(120):
            detector.record_failure(f"10.90.{i}.{j}", f"user{j % 7:02d}", "api",
                                    password=f"Complexity#{i}-{j}")
        detector.signals()
        timings.append((time.perf_counter() - start) * 1000)
    return timings


def main() -> int:
    results = run_cases()
    timings = complexity_bomb()
    payload = {
        "cases": [r.__dict__ for r in results],
        "summary": {
            "total": len(results),
            "passed": sum(r.passed for r in results),
            "failed": sum(not r.passed for r in results),
            "v1_total": sum(r.mode == "v1" for r in results),
            "v2_total": sum(r.mode == "v2" for r in results),
        },
        "complexity_bomb_ms": {
            "samples": len(timings),
            "median": round(statistics.median(timings), 3),
            "p95": round(statistics.quantiles(timings, n=20)[18], 3),
            "min": round(min(timings), 3),
            "max": round(max(timings), 3),
        },
    }
    output = Path(__file__).with_name("results.json")
    output.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(payload["summary"], ensure_ascii=False))
    print(json.dumps(payload["complexity_bomb_ms"], ensure_ascii=False))
    return 0 if payload["summary"]["failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())

