# Second-pass review checklist — run after extraction, before reporting

Extraction is one careful pass; this review is a second, adversarial pass
over the finished graph against the papers. It is the Skill's answer to
"more complete and rigorous": structure is checked by
`scripts/validate_graph.py`, but only this checklist checks **content**
(whether each edge's quote really states the relation, whether each
direction is right, whether anything was missed). Do it with the papers
open, not from memory. It is **targeted, not exhaustive**: the checks that
decide the reported answers (query-answering edges, high-risk relations,
alignment decisions) are re-read in full; the rest is spot-checked. Review
in priority order (R3's query-answering edges first). Record the outcome in
`result.json` (`"review": {"status": "pass", "checks": [...], "coverage":
"…what was fully re-read vs spot-checked…", "fixes": [...]}`) — a check
that was spot-checked is reported as spot-checked, never claimed as fully
re-read.

## R1 — Paragraph coverage (completeness)

- [ ] Every paragraph of `primary-material.json` and
      `secondary-material.json` was visited in order. The coverage record
      in `/app/work/inventory.json` has the counts (visited / yielded
      entities / yielded nothing) and the missed-extraction suspect list.
- [ ] Every suspect paragraph (yielded nothing **and** names a method,
      material, metric, or result) was re-read once: either it produced a
      node/edge, or it is cleared with a one-line reason.
- [ ] FAIL → a suspect paragraph that names a method, material, metric, or
      result and yielded nothing is a missed extraction, not an empty
      paragraph.
- [ ] Rollback: if a whole section was skipped, re-run Step 2 for that
      section only and re-validate; do not rebuild the graph from scratch.

## R2 — Node truth (correctness)

- [ ] Re-read in full the quote of every node that answers a query, plus a
      spot-check of ≥5 nodes per paper (all nodes if the graph has ≤20).
      The quote contains the entity in the form labelled, and the
      `paragraph_id` is the paragraph the quote comes from. The validator's
      W6 check flags the same mismatch mechanically — a W6 warning means
      the quote or the label is wrong, not that the check is noisy.
- [ ] No node is a commonsense concept, a textbook term, or background the
      model knows — every label is traceable to a quoted sentence.
- [ ] `voice` is right: a claim reported from a citation is `cited_other`,
      never presented as the paper's own result.
- [ ] FAIL → delete the node and every edge touching it; record the
      removal in `change_log`. Never "fix" a bad node by rewriting its
      quote — a quote that does not support the node means the node goes.

## R3 — Edge truth (correctness, direction)

- [ ] Re-read in full the evidence quote of every edge that answers a
      query, every `outperforms` / `underperforms` / `supports` /
      `contradicts` edge, and every `inferred_weak` edge — ask: does this
      one paragraph state or directly entail this relation **in this
      direction**? Check `outperforms` / `underperforms` / `supports` /
      `contradicts` first — they are the most misused.
- [ ] Spot-check the remaining edges: ≥3, or 25% if the graph has more
      than 12 edges. A spot-check failure expands the check: re-read all
      edges of that relation type.
- [ ] `outperforms` / `underperforms` edges carry a `condition` with
      metric + dataset/sample/setting as stated. A bare "better" with no
      metric is downgraded to `compares` or deleted.
- [ ] `contradicts` edges: either the paper says so, or the same metric on
      the same defined object under the same stated conditions gives
      different values — with both values quoted. Otherwise delete the edge
      and record the numbers in `comparisons` (verdict `incomparable`) and
      `unreported`.
- [ ] `inferred_weak` edges are listed in the metrics output and are never
      used to answer a query — `query_graph.py` excludes them from answers
      and records them as `weak_edges_excluded`; the validator rejects a
      query that cites one (E9).
- [ ] FAIL → delete or downgrade the edge; record in `change_log`.

## R4 — Alignment truth (merge / do-not-merge / comparisons)

- [ ] Every same-label candidate across papers has a decision recorded:
      `merge_log` (with basis) or `do_not_merge` (with reason). No silent
      default. The validator's E4 duplicate check catches unrecorded
      duplicates; this check catches unrecorded *candidates* (same label,
      different node, no log entry). The validator's W8 check warns when
      either log is empty in a two-paper graph — an empty log usually means
      this check was skipped.
- [ ] Every merge basis is checkable: paper-defined abbreviation, same
      DOI/sample/dataset id, or same paragraph using both forms. "They look
      the same" is not a basis.
- [ ] Every cross-paper same-metric value pair has a `comparisons` entry
      with verdict `comparable` / `incomparable` / `conflicting` (see
      `extraction-guide.md` §7). A `conflicting` verdict must name the same
      defined object, same metric, same stated conditions, and both values
      with both source ids.
- [ ] FAIL → keep the nodes separate and record the candidate in
      `unreported` as "possible alias, undecided — kept separate". Never
      merge to make a log look complete.

## R5 — Query truth (verifiability)

- [ ] ≥3 queries executed; at least one is a cross-paper `compare` query.
- [ ] Every query answer is supported by the subgraph it cites: node/edge
      ids in the answer exist in `graph.json`, and no answer cites a weak
      edge or a node from the wrong paper.
- [ ] Every `unanswerable` is genuine: the graph really has no such
      relation/node — not a misspelled label (re-run the query with the
      exact label from `graph.json` before declaring it unanswerable).
- [ ] FAIL → fix the label and re-run; never fill an unanswerable query
      from general knowledge.

## R6 — Source hygiene (the two-paper traps)

- [ ] Paper 1's DOI/title/authors appear on no paper 2 node or edge
      (search `graph.json` for paper 1's DOI string).
- [ ] No `paragraph_id` looks like a page number (the validator rejects
      these, but check the *intent* too: no "p. 1", no invented page).
- [ ] No edge merges the two papers' conditions, samples, or numbers into
      one conclusion; no combined number anywhere in `result.json`.
- [ ] `material.json` is cited nowhere as evidence (it is an index, not a
      paper).

## R7 — Reproducibility (run it twice)

- [ ] Run `validate_graph.py`, `summarize_graph.py`, `query_graph.py`,
      and `export_graph.py` a second time on the final `graph.json`; the
      outputs are byte-identical to the first run (scripts sort all output
      by id — a difference means the graph changed between runs, find out
      why before reporting).
- [ ] `result.json` carries the final metrics, the review outcome, and an
      honest `status` (`partial` if any required part is missing, with the
      missing part named).

## Review outcome format (in result.json)

```json
{"review": {"status": "pass",
  "checks": ["R1 paragraph coverage: 4/4 paragraphs visited, 0 suspects",
             "R2 node truth: query-answering nodes fully re-read, 5/paper spot-checked",
             "R3 edge truth: query-answering + high-risk edges fully re-read, 3 spot-checked",
             "R4 alignment: 3 merges, 4 do-not-merge, 2 comparisons",
             "R5 query truth: 4 queries, 3 answered, 1 unanswerable",
             "R6 source hygiene: paper 1 DOI absent from paper 2 nodes",
             "R7 reproducibility: second run byte-identical"],
  "coverage": "R2/R3 fully re-read: edges e001–e004 (query-answering) + e005 (contradicts); spot-checked: e006–e008 (3/3 remaining). No check claimed beyond what ran.",
  "fixes": ["removed node n0xx (…)", "downgraded edge e0x …"]}}
```

If any check fails and cannot be fixed inside the budget, `status` is
`partial`, the failing check is named in `limits`, and the graph is still
delivered — a partial graph with a named gap is a valid deliverable; a
graph that claims `complete` with an unreviewed edge is not.
