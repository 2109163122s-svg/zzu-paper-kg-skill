# Cross-paper example — incremental update + a justified `contradicts` edge

EXAMPLE ONLY, not an official case result. This continues the invented
chromatography sample world from `minimal-example.md` (`sample-input.json`,
`sample-graph.json`) and shows two things the first example does not:

1. an **incremental update** — a third paper joins the graph
   (`resources/incremental-update.md` procedure, step by step);
2. a **justified `contradicts` edge** — the only situation in which two
   papers' different numbers become a contradiction rather than an
   incomparable pair (see `extraction-guide.md` §7).

## Input (SAMPLE — invented by the builder; see `sample-input-v2.json`)

Paper C (`sample-paper-c`, DOI `10.0000/sample-c`):
"c-p1: We re-measured river water sample R1 from Site R1. The method used
is column chromatography (CC)." / "c-p2: Column chromatography (CC)
separated the target compound with 85% recovery on sample R1, unlike the
92% reported by Sample et al. for the same sample."

## The update, decision by decision

| Candidate | Decision | Basis / reason |
|---|---|---|
| "river water sample R1" (paper C) vs node n004 (paper A) | **MERGE** — reuse n004, no new node | Same sample id R1 from the same Site R1, stated by paper C ("re-measured … sample R1"); `merge_log` entry with source `sample-paper-c/c-p1` |
| "column chromatography (CC)" (paper C) vs n002 (paper A) | **DO-NOT-MERGE** — new node n010 | Different method instance: a different run in a different paper, even though it acts on the same sample |
| "85% recovery on sample R1" vs "92% recovery on sample R1" | **CONFLICTING** — `comparisons` verdict `conflicting`, `contradicts` edge e07 (n011 → n005) | Same defined object (sample R1), same metric (recovery), same stated conditions, different values — and paper C explicitly notes the difference. Both values quoted with both source ids |
| "92% vs 71% recovery" (papers A vs B, from the first example) | stays **INCOMPARABLE** | Different samples (R1 river water vs S2 soil) under different conditions — no `contradicts` edge, no combined number |

Paper C's unexplained discrepancy ("why 85% and not 92%?") is recorded in
`unreported` — no cause is inferred.

## Output (EXAMPLE — actual output of the builder's local test run, 2026-11-27)

```bash
python3 scripts/validate_graph.py --graph examples/sample-graph-v2.json
# -> exit 0, status pass, 11 nodes / 7 edges, 2 merge-log / 5 do-not-merge /
#    1 comparisons entries, 0 errors, 1 warning (W2: identical quotes in the
#    tiny sample — the same sentence legitimately evidences several nodes)
python3 scripts/summarize_graph.py --graph examples/sample-graph-v2.json
# -> 11 nodes / 7 edges; nodes by source A 4 / B 4 / C 3; edges by relation
#    uses 3, reports 3, contradicts 1; evidence bound 11/11 nodes, 7/7 edges;
#    conditions 7/7; comparisons: 1 conflicting; orphan nodes: none
python3 scripts/query_graph.py --graph examples/sample-graph-v2.json \
    --queries examples/sample-queries-v2.json
# -> 7 queries run: 6 answered, 1 unanswered
python3 scripts/export_graph.py --graph examples/sample-graph-v2.json --out-dir /tmp/kg-test-v2/export-v2
# -> graph.md + graph.dot + edges.csv written (graph.md now includes a
#    "Cross-paper comparisons" section)
```

Queries (all 7 results copied into `sample-graph-v2.json`'s `queries` array):

- q1 (neighbors, "river water sample R1"): 2 edges — the sample node now
  has incident edges from both paper A (e01) and paper C (e05), because the
  merge reused n004.
- q2 (by_relation "outperforms"): 0 edges — **unanswerable**: "No
  'outperforms' relation in the graph; do not infer one from co-occurrence."
- q3 (compare, river water sample R1 vs soil sample S2): "Different
  objects: kept as separate nodes." (unchanged from v1.)
- q4 (by_relation "contradicts"): 1 edge — e07, `85% recovery on sample R1
  -contradicts-> 92% recovery on sample R1`, evidence `sample-paper-c /
  c-p2`, condition "sample R1, river water, recovery metric".
- q5 (compare, river water sample R1 vs river water sample R1): "'river
  water sample R1' is a single merged node (see merge_log for the basis);
  the two papers' mentions were judged the same object." — the merge
  working as intended.
- q6 (by_type "conclusion", source `sample-paper-c`): 1 node (n011) — the
  new `source_id` filter on `by_type`.
- q7 (by_relation "uses", source `sample-paper-c`): 1 edge (e05) — the new
  `source_id` filter on `by_relation`.

## What this example proves (and does not prove)

It proves the scripts handle a merge, a do-not-merge, a `comparisons`
verdict, a `contradicts` edge, and per-paper query filters without errors,
and that the v1 graph survives an incremental update with ids continuing
(n009–n011, e05–e07) and no renumbering. It does not prove anything about
real papers: every number here (92%, 71%, 85%) was invented by the builder
for the test fixture.
