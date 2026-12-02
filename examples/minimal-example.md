# Minimal call example — EXAMPLE ONLY, not an official case result

## Input (SAMPLE — invented by the builder; see `sample-input.json`)

Two tiny fake papers. Paper A (`sample-paper-a`, DOI `10.0000/sample-a`):
"a-p0: Authors: A. Sample and B. Test." / "a-p1: We study river water
samples from Site R1. The method used is column chromatography (CC)." /
"a-p2: Column chromatography (CC) separated the target compound with 92%
recovery on sample R1." Paper B (`sample-paper-b`, DOI `10.0000/sample-b`):
"b-p0: Author: C. Demo." / soil samples from Site S2, same method term,
71% recovery on sample S2.

## Call

```bash
python3 scripts/validate_graph.py --graph examples/sample-graph.json --out /tmp/kg-test/validation.json
python3 scripts/query_graph.py --graph examples/sample-graph.json --queries examples/sample-queries.json --out /tmp/kg-test/query-results.json
python3 scripts/export_graph.py --graph examples/sample-graph.json --out-dir /tmp/kg-test/export
```

## Output (EXAMPLE — actual output of the builder's local test run, 2026-11-26)

Validation: `{"nodes": 8, "edges": 4, "merge_log_entries": 1,
"do_not_merge_entries": 3, "errors": [], "warnings": ["W2: identical quote
used by 2 nodes … (x1)"], "status": "pass"}` — exit 0. (v1.2 fix:
researcher nodes now cite the author paragraph — "a-p0: Authors: A. Sample
and B. Test." — instead of borrowing an unrelated paragraph's quote; see
extraction-guide §1.)

Queries: 3 run, 2 answered, 1 unanswered.

- q1 (neighbors, "river water sample R1"): 1 edge —
  `river water sample R1 -uses-> column chromatography (CC)`,
  condition "sample R1, river water", evidence `sample-paper-a / a-p2 /
  "Column chromatography (CC) separated the target compound with 92%
  recovery on sample R1."`
- q2 (by_relation "outperforms"): 0 edges — **unanswerable**: "No
  'outperforms' relation in the graph; do not infer one from co-occurrence."
- q3 (compare, river water sample R1 vs soil sample S2): "Different
  objects: kept as separate nodes. Reason: Different physical samples from
  different sites (R1 river water vs S2 soil) in different papers; the
  shared method term 'column chromatography (CC)' does not make them the
  same sample." The two recovery numbers (92% vs 71%) are recorded as
  incomparable in `do_not_merge`, **not** combined and **not** a contradiction.

Export: `graph.md` (node/edge tables + merge and do-not-merge logs),
`graph.dot`, `edges.csv`.
