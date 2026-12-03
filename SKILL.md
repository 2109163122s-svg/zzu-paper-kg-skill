---
name: literature-knowledge-graph
description: Build an evidence-bound knowledge graph from the actual papers supplied in /input, answer at least three task queries, and preserve verbatim source evidence and uncertainty. Use for literature entity-relation extraction, cross-paper alignment, and traceable graph queries.
---

# Evidence-bound literature knowledge graph

Work from the supplied case, not from labels, memory, or prepared answers.

1. Read `/input/task.md` and `/input/case.json` completely. Record `case_id` and every original `output_contract` field. If `environment/resources.yaml` exists, resolve bundled scientific materials relative to its `environment/` directory; do not ingest interface or execution documents as papers.
2. Read the actual primary and secondary paper text. Keep their `source_id`, provider paragraph ids, metadata, samples, conditions, and numerical results separate. Missing or unreadable material must be reported, never invented.
3. Extract only substantiated entities and directed relations. Every substantive node and edge must cite `source_id`, `paragraph_id`, and a short verbatim quote from that paragraph. Co-occurrence alone is not a relation.
4. Merge aliases only when the text and type support identity. Keep different samples, models, conditions, and same-name objects separate; record merge and non-merge bases and source conflicts. Never average or combine cross-paper numerical results.
5. Execute at least three real queries derived from the task. Return each result subgraph with evidence. If a relation or value is not reported, return `undetermined` with a reason.
6. Create `/app/work` and `/app/output` as needed. Save a valid partial result early, then improve it within the run budget. Write `/app/output/result.json` with the original `case_id`, every original `output_contract` field, honest `status`, `sources`, graph content, evidence, executed queries, merge/change records, and `uncertainty`. Also write readable graph/evidence exports when feasible.
7. Before finishing, verify that every contract field exists, every cited quote occurs in the cited source paragraph, and no unresolved endpoint or fabricated value is presented as established. State material absence, undetermined information, truncation, and runtime failure separately.

The **submitted Skill package** is text-only and contains no official answers; case **runtime artifacts** are generated afresh under `/app/output`. If an editable diagram is explicitly requested, pair `/app/output/graph.svg` with a real `/app/output/graph.png` or PDF preview.
