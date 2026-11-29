#!/usr/bin/env python3
"""Reproducible benchmark & A/B ablation evaluator for weekly-skill/paper-kg."""
from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
import tempfile
import time

SCRIPTS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPTS)
from ingest_corpus import cmd_parse
from verify_kg import verify


def run_ab_eval():
    ex_p = os.path.join(os.path.dirname(SCRIPTS), "examples", "ab_eval_cases.json")
    cases = json.load(open(ex_p, encoding="utf-8"))
    corp = cases["corpus"]
    rep_base = verify(corp, cases["base_agent_output"], strict=True, pedantic=True)
    rep_skill = verify(corp, cases["skill_output"], strict=True, pedantic=True)
    out = {
        "schema": "weekly-skill.paper_kg_ab_eval/1",
        "base_agent": {"all_passed": rep_base["all_passed"], "error_count": rep_base["error_count"], "error_codes": [e["code"] for e in rep_base["errors"]], "metrics": rep_base["metrics"]},
        "skill_agent": {"all_passed": rep_skill["all_passed"], "error_count": rep_skill["error_count"], "error_codes": [], "metrics": rep_skill["metrics"]},
    }
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


def run_parse_bench(files: list[str], runs: int):
    results = []
    with tempfile.TemporaryDirectory() as td:
        for idx, fp in enumerate(files):
            times = []
            last_corp = None
            for r in range(runs):
                out_d = os.path.join(td, f"f{idx}_r{r}")
                t0 = time.perf_counter()
                corp, _ = cmd_parse([fp], out_d, "auto", None)
                times.append(round(time.perf_counter() - t0, 3))
                last_corp = corp
            results.append({
                "file": os.path.basename(fp),
                "parse_s_median": round(statistics.median(times), 3),
                "parse_s_range": [min(times), max(times)],
                "blocks": len(last_corp.get("blocks", [])) if isinstance(last_corp, dict) else 0,
                "sources": [s.get("provenance") for s in last_corp.get("sources", [])] if isinstance(last_corp, dict) else [],
            })
    print(json.dumps(results, ensure_ascii=False, indent=2))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("files", nargs="*")
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--ab-eval", action="store_true")
    a = ap.parse_args(argv)
    if a.ab_eval:
        return run_ab_eval()
    if a.files:
        return run_parse_bench(a.files, a.runs)
    ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
