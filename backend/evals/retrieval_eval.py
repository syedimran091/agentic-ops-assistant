"""Retrieval quality without an LLM: hit@1, hit@3 and MRR on a labelled set.
Runs in CI and fails the build if hit@3 drops below the threshold.

    python -m evals.retrieval_eval [--min-hit3 0.9]
"""

import argparse
import json
import sys
from pathlib import Path

from app.rag import retrieve

SET = Path(__file__).with_name("eval_set.json")


def run() -> dict:
    rows = json.loads(SET.read_text())
    hit1 = hit3 = rr = 0.0
    misses = []
    for r in rows:
        files = [h.file for h in retrieve(r["question"], k=3)]
        rank = files.index(r["doc"]) + 1 if r["doc"] in files else None
        hit1 += rank == 1
        hit3 += rank is not None
        rr += 1 / rank if rank else 0
        if rank != 1:
            misses.append({"q": r["question"], "want": r["doc"], "got": files})
    n = len(rows)
    return {"n": n, "hit@1": round(hit1 / n, 3), "hit@3": round(hit3 / n, 3), "mrr": round(rr / n, 3), "misses": misses}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--min-hit3", type=float, default=0.9)
    args = ap.parse_args()
    res = run()
    print(json.dumps(res, indent=2, ensure_ascii=False))
    sys.exit(0 if res["hit@3"] >= args.min_hit3 else 1)
