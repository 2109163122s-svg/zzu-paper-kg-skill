# Incremental update — adding a new paper to an existing graph

The graph is append-only in identity: existing node ids are never reused
for a different object and never renumbered.

## Procedure (new paper = paper N, with its own source_id)

1. **Register the source.** Add one entry to the graph's `sources` (from the
   new paper's manifest entry: source_id, DOI, title, authors, licence).
   Never copy an earlier paper's DOI/title/authors onto the new paper.
2. **Extract as a fresh pass.** Run the extraction guide (steps 1–2) on the
   new paper alone, with new node ids continuing the sequence
   (`n017`, `n018`, … — never restart at `n001`).
3. **Align, do not assume.** For each new node, compare against existing
   nodes with the same normalised label:
   - Same object (basis in `extraction-guide.md` §3: paper-defined
     abbreviation, same DOI/sample/dataset id)? Merge: keep the existing
     node id, add the new surface form to its `aliases`, add a `merge_log`
     entry with the new paper's `source_id` + `paragraph_id`.
   - Different object (different sample / model instance / dataset /
     conditions, or same abbreviation, different expansion)? Keep a separate
     node with a new id and add a `do_not_merge` entry with the reason.
   - Undecidable from the text? Keep separate nodes and record the
     candidate in `unreported` as "possible alias, undecided — kept separate".
4. **Edges are per-paper.** A new edge's evidence `source_id` is the new
   paper. Never add an edge whose only support is "paper A says X and paper B
   says Y" — cross-paper synthesis is recorded in `do_not_merge` /
   `unreported`, not as an edge.
5. **Re-validate and re-run queries.**
   `python3 scripts/validate_graph.py --graph graph.json` must pass, then
   re-run `scripts/query_graph.py` with the same `queries.json` and note any
   answer that changed in a `change_log` entry in `result.json` (what
   changed, why, which source). Then re-export with `scripts/export_graph.py`.
6. **Conflicts.** If the new paper contradicts an existing conclusion on the
   same defined object under the same stated conditions, add a `contradicts`
   edge **only** with both quotes as evidence, and record the conflict in
   `do_not_merge` as well. Otherwise record the differing numbers in
   `unreported` as incomparable (different conditions), not as a conflict.

## Change log format (in result.json)

```json
{"change_log": [{"date": "2026-11-26", "change": "Added paper 3 (source_id …): 6 nodes, 5 edges, 1 merge (…), 1 do-not-merge (…)", "query_effect": "q3 answer unchanged; q1 gained 2 edges"}]}
```

Worked example of a full incremental update — including a merge, a
do-not-merge, and a justified `contradicts` edge — is
`examples/cross-paper-example.md` (fixtures
`examples/sample-graph-v2.json`, `examples/sample-queries-v2.json`).
