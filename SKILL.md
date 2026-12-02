---
name: literature-knowledge-graph
description: Build an evidence-bound knowledge graph from two independent papers — extract researcher/material/method/task/metric/conclusion entities, relations from a controlled vocabulary, alias merges with recorded basis, do-not-merge conflicts, cross-paper comparison verdicts, per-node/per-edge source binding (source_id + JATS paragraph_id + verbatim quote), at least 3 executed queries, a targeted second-pass content review (full re-read of query-answering and high-risk edges, spot-check of the rest), and a metrics summary, plus incremental-update rules. Use when asked to turn literature into a queryable, verifiable graph, or to answer questions about papers with traceable evidence.
---

# Literature Knowledge Graph — 文献知识图谱构建

Turn two independent papers into one queryable graph in which every node and
every edge can be traced back to a specific paper, paragraph, and verbatim
quote — and in which nothing from one paper is silently merged into the other.

## When to use this Skill

Use it when the task is to build a knowledge graph from literature, answer
questions about papers with evidence, align entities across papers, or update
a graph with a new paper. Do **not** use it to summarise a single paper
without a graph, or to answer from general knowledge — every claim here must
come from the supplied papers.

## Inputs (read them in this order)

1. `/input/case.json` — `case_id` and the input-file list for this case.
2. `corpus-manifest.json` — the authority for which paper is which
   (`source_id`, DOI, title, authors, source hash, licence). **The root
   DOI/title/authors belong to paper 1 only; never copy them onto paper 2.**
3. `primary-material.json` (paper 1) and `secondary-material.json`
   (paper 2) — the full paragraph texts. `material.json` is only a
   paragraph index of the two, not a third paper and not evidence on its own.
   `secondary-publisher.xml` is paper 2's JATS source for checking a
   paragraph id or a linearised formula.
4. If a PDF is supplied instead of JSON/XML text, extract it with
   `pdftotext -layout` (poppler; present on this VM — verify with
   `which pdftotext`). If `pdftotext` is absent at evaluation time, fall back
   to the supplied JSON/XML text and record the fallback in `result.json`.

## Workflow (6 steps)

### Step 1 — Inventory and save a partial deliverable first

Read the manifest and both papers. Write `/app/work/inventory.json` now:
`case_id`, both `source_id`s with DOI/title/authors copied from the manifest,
the input files actually read, and any file that is missing. A missing file
is recorded as missing — never reconstructed. **Also start the paragraph
coverage record** (`inventory.json` → `coverage`): the counts of paragraphs
visited / that yielded entities / that yielded nothing, plus a
missed-extraction suspect list — paragraphs that yielded nothing **and**
name a method, material, metric, or result (one line each, with the
paragraph id and why it looks suspicious). Paragraphs that genuinely name
no entity are counted, not listed one by one — see review checklist R1.
This file is the first honest partial deliverable; everything later builds
on it.

### Step 2 — Extract entities and relations (see resources/extraction-guide.md)

- Entity types (only these six): `researcher`, `material`, `method`, `task`,
  `metric`, `conclusion`. A node exists only if the object is named in a
  paper paragraph — no commonsense concepts, no background the model knows.
- Relations (only the vocabulary in `resources/relation-vocabulary.md`):
  `uses`, `compares`, `outperforms`, `underperforms`, `supports`,
  `contradicts`, `measures`, `reports`, `applies_to`, `is_a`,
  `authored_by`, `cites`, `defines`, `produces`, `requires`. Direction is
  part of the claim. An edge exists only if one paragraph states or directly
  entails the relation — co-occurrence, review paraphrase, and speculation
  are never direct evidence.
- Every node and every edge carries `source_id` + `paragraph_id` + a short
  verbatim quote (≤400 chars). **Positions are organiser JATS paragraph
  ids, never PDF page numbers** — this package has no PDF page numbers, so
  never write "p. 1" / "page 1" or any invented page.
- **The quote must contain the node.** A node's quote is the evidence that
  the entity is named in that paragraph, so the label (or one of its
  listed aliases) must appear in the quote — the validator flags a
  mismatch as W6 and `summarize_graph.py` lists it in
  `nodes_quote_label_mismatch`. If the quote does not contain the label,
  either the quote is from the wrong paragraph (fix it) or the label is
  misworded (fix the label) — never keep a borrowed quote. `voice` is
  required on every node (`authors_own` / `cited_other` / `unknown`; use
  `unknown` only when the text gives no clue, never leave it blank) —
  the validator rejects a missing `voice` (E2) or an invalid value (E3).
- Every edge carries a `condition` (dataset / sample / metric / setting as
  stated; empty string only if the source states none) and a `strength`
  (`direct_quote` / `paraphrase_supported` / `inferred_weak`; weak edges
  never answer a query). Both fields are required — the validator rejects
  a missing `condition` / `strength` or an invalid `strength` (E10), and
  rejects an `outperforms` / `underperforms` edge with an empty
  `condition` (a bare "better" with no metric/sample/setting is not an
  `outperforms` claim: downgrade it to `compares`).
- Keep the graph in `/app/work/graph.json` following
  `resources/schema.json`. Save it after extraction, before querying — a
  partial graph is a valid intermediate deliverable.
- **Type coverage:** after extraction, check per paper that every one of
  the six types the paper actually uses is represented (the metrics script
  in Step 4 reports `coverage_by_source`). A type that is absent must have
  a reason in `unreported`; re-read the paper once for each absent type
  before concluding it is really absent.

### Step 3 — Align aliases, record merges AND non-merges

For each candidate alias pair decide MERGE or DO-NOT-MERGE and record it —
there is no silent default (rules in `resources/extraction-guide.md` §3):

- **MERGE** only with a stated basis (paper-defined abbreviation, same
  DOI/sample/dataset id). Record in `merge_log` with basis + source +
  paragraph. One canonical node, aliases listed on it.
- **DO-NOT-MERGE** when the same term names different objects: different
  sample / model instance / dataset / conditions across papers, or the same
  abbreviation with different expansions. Record in `do_not_merge` with the
  reason and both source ids.
- **Never force every alias to merge.** A shared generic method/material
  term does **not** mean two papers used the same physical sample, model
  instance, dataset, or conditions. Never merge the two papers' conditions,
  samples, or numbers into one conclusion, and never present a combined
  number. Same-file multiple formats of one paper are not cross-paper
  evidence.
- **Cross-paper comparisons** (rules in `resources/extraction-guide.md`
  §7): when both papers report a value for what looks like the same metric,
  record one `comparisons` entry with verdict `comparable` /
  `incomparable` / `conflicting` and the reason — decide in this order:
  same defined object? same metric definition? same stated conditions?
  `incomparable` only when one of those three mismatches and is named;
  never default to `incomparable` to avoid deciding. A `contradicts` edge
  is added **only** for a `conflicting` verdict (same defined object, same
  metric, same stated conditions, different values, both quoted) — a
  different number alone is never a contradiction. **Exception:** when one
  paper explicitly compares its result against the other paper's stated
  result, that statement is itself the evidence for a `compares` /
  `outperforms` / `contradicts` edge between the two papers — quote it; no
  `comparisons` verdict is needed first. A comparison the agent derives
  from two values on its own needs a `comparable` verdict first.

### Step 4 — Validate, second-pass review, summarise (run the scripts)

```bash
python3 scripts/validate_graph.py --graph /app/work/graph.json --manifest corpus-manifest.json --out /app/work/validation.json
# fix every error (exit code 1) before proceeding; warnings are reviewed, not ignored.
# New in v1.3: E10 (edge missing condition/strength, invalid strength, or
# outperforms/underperforms with empty condition), E11 (a stored query cites
# a node/edge id that does not exist), E2/E3 (node voice missing or invalid),
# W6 (a node quote that does not contain its label/alias — fix the quote or
# the label, or record why in change_log), W8 (empty merge_log or
# do_not_merge in a two-paper graph — re-check the alias candidates).
python3 scripts/summarize_graph.py --graph /app/work/graph.json --out /app/work/metrics.json
# metrics are the verifiable evidence for the graph: per-paper coverage,
# evidence completeness, strength distribution, merge/do-not-merge counts,
# plus nodes_quote_label_mismatch (W6) and edges missing condition/strength
```

Then run the **targeted second-pass content review** in
`resources/review-checklist.md` (R1–R7) with the papers open — targeted,
not exhaustive: re-read in full every edge that answers a query, every
`outperforms` / `underperforms` / `supports` / `contradicts` edge, every
`inferred_weak` edge, and every merge / do-not-merge / comparison decision;
spot-check the remaining edges (≥3, or 25% if the graph is large) and
≥5 nodes per paper. The validator checks structure; only this review
checks content. Review in priority order (query-answering edges first):
if the budget runs out, record honestly which checks were fully re-read
and which were spot-checked — a check that was spot-checked is reported
as spot-checked, never claimed as fully re-read. `status: partial` only
when a defect the review **found** cannot be fixed inside the budget, not
merely because a spot-check did not run. Record the outcome in
`result.json` (`review` object, see Step 6) and every fix in `change_log`.
If a check fails and cannot be fixed inside the budget, the graph is still
delivered with `status: partial` and the failing check named in `limits` —
a partial graph with a named gap is valid; a graph claiming `complete`
with an unreviewed edge is not.

### Step 5 — Query and export (run the scripts)

```bash
python3 scripts/query_graph.py --graph /app/work/graph.json --queries /app/work/queries.json --out /app/work/query-results.json
python3 scripts/export_graph.py --graph /app/work/graph.json --out-dir /app/work/export
```

- Write ≥3 real queries first (`/app/work/queries.json`; templates in
  `resources/query-templates.md`). At least one must be a cross-paper
  `compare` query exercising the merge / do-not-merge decisions. The
  `by_type` / `by_relation` kinds accept an optional `source_id` to ask a
  question of one paper only.
- Copy each executed query result into the graph's `queries` array.
- A query with no result is reported as `unanswerable` — never filled in
  from general knowledge. "No outperforms relation in the graph" and
  "different objects — kept as separate nodes" are successful answers.
- `export_graph.py` produces `graph.md` (readable tables + merge/conflict
  logs + cross-paper comparisons), `graph.dot` (Graphviz; render with
  `dot -Tpng` only if Graphviz is installed — `graph.md` is the readable
  export otherwise), and `edges.csv`.

### Step 6 — Write result.json and finish

Write `/app/output/result.json` with **all** original `output_contract`
fields from the case plus `case_id`, and at minimum:

```json
{
  "case_id": "<from /input/case.json>",
  "status": "complete | partial | unanswerable",
  "sources": [{"source_id": "...", "doi": "...", "title": "...", "authors": ["..."]}],
  "graph": { "nodes": 0, "edges": 0, "merge_log_entries": 0, "do_not_merge_entries": 0 },
  "queries": [{"id": "q1", "question": "...", "answer": "...", "node_ids": [], "edge_ids": [], "unanswerable": ""}],
  "unreported": ["...things the papers do not report, source-internal conflicts..."],
  "uncertainty": ["...judgements that remain uncertain and why..."],
  "change_log": [{"date": "...", "change": "..."}],
  "validation": {"status": "pass", "errors": [], "warnings": []},
  "review": {"status": "pass", "checks": ["R1 ...", "R2 ..."], "coverage": "R2/R3: query-answering + high-risk edges fully re-read; other edges spot-checked (3/…)", "fixes": ["..."]},
  "metrics": {"<the full output of summarize_graph.py — coverage, evidence completeness, counts>"},
  "limits": ["...what this graph does not cover..."]
}
```

Also copy `graph.json`, `query-results.json`, `metrics.json`, and
`export/graph.md` into `/app/output/`. `status` is `partial` if any required
part is missing (say which), `unanswerable` if the inputs cannot support a
graph at all (say why). Never claim `complete` with validation errors
outstanding or with the targeted review not run (at least its priority
checks — query-answering and high-risk edges).

## Step outputs, verification, and fallback

| Step | Output | How it is verified | If it fails |
|---|---|---|---|
| 1 Inventory | `/app/work/inventory.json` (+ coverage record) | Both source ids / DOIs copied from the manifest; every input file listed as read or missing; coverage counts + suspect list | Missing file → record as missing, continue (exceptions F1); malformed JSON → F2 |
| 2 Extract | `/app/work/graph.json` (saved before querying) | Every node/edge has source + paragraph + quote; coverage counts complete; type coverage checked | Unreadable paper → F3/F4, graph covers the other paper only, `status: partial` |
| 3 Align | `merge_log`, `do_not_merge`, `comparisons` in graph.json | Every same-label candidate has a recorded decision; every `comparisons` verdict has both values + reason + a named object/metric/conditions test | Undecidable alias → keep separate, record in `unreported` (F7); suspected conflict that fails the same-object/metric/conditions test → `incomparable`, no edge (F8) |
| 4 Validate + review + summarise | `/app/work/validation.json`, `review` outcome, `/app/work/metrics.json` | Validator exit 0; targeted review priority checks run (query-answering + high-risk edges fully re-read); metrics recomputed from graph.json alone | Validation errors → fix and re-run (F10); review failure that cannot be fixed in budget → `status: partial`, failing check named in `limits` |
| 5 Query + export | `/app/work/query-results.json`, `/app/work/export/graph.md` (+ `.dot`, `edges.csv`) | ≥3 queries, ≥1 cross-paper compare; every answer cites ids that exist in graph.json; no weak edge answers a query | No result → `unanswerable` (F9); label misspelled → fix the label, re-run |
| 6 Report | `/app/output/result.json` + copies | All `output_contract` fields present; `case_id` matches; honest `status` | Any required part missing → `status: partial`, missing part named in `limits` |

Full failure-mode table: `resources/exceptions.md` (F1–F15, with human
handover points).

## Incremental update (new paper joins)

Follow `resources/incremental-update.md`: register the new source from its
manifest entry, extract it as a fresh pass with continuing node ids (never
renumber, never reuse an id for a different object), align each new node
against existing ones (merge with basis / do-not-merge with reason /
undecided → keep separate + record in `unreported`), re-validate, re-run
the same queries, and record what changed in `change_log`.

## What is never done

- Never invent a DOI, author, paragraph id, page number, score, or datum.
- Never infer numbers from figures, supplementary files, or underlying
  clinical/experimental data — none are provided.
- Never treat a task label as evidence that a paper says something.
- Unreported items and source-internal conflicts stay in `unreported` —
  they are part of the deliverable, not a failure to hide.

## Dependencies and fallbacks

- Python 3 stdlib only for all four scripts (verified on Python 3.12.3;
  no third-party packages). Node is not required.
- `pdftotext` (poppler 24.02.0 on this VM) for PDF input only; JSON/XML
  text is the primary input and needs no tool. LibreOffice, LaTeX, pandoc,
  tesseract, and Graphviz are **not** required; if Graphviz is absent, skip
  the PNG render and ship `graph.md`.
- Platform-declared resources referenced by name: `pdf-text-tool`
  (pdftotext fallback above), `scientific-python` (stdlib scripts),
  `official-deepseek-harness` (the evaluation runner), `execution-contract`
  (result.json fields). No other declared resource is required by this Skill.
- Deterministic: scripts sort all output by id; extraction judgements are
  recorded (merge/do-not-merge logs), not hidden, so a re-run can be
  compared field by field.

## Self-check (before reporting done)

1. `validate_graph.py` exits 0 (no errors — including the v1.3 checks
   E10/E11 and the voice checks E2/E3), and every warning was reviewed:
   a W6 quote-label mismatch was fixed or recorded with its reason in
   `change_log`; a W8 empty-log warning sent the agent back to the alias
   candidates.
2. Targeted second-pass review (`resources/review-checklist.md` R1–R7)
   run with the papers open — priority checks (query-answering edges,
   high-risk relations, all alignment decisions) fully re-read, the rest
   spot-checked; outcome recorded in `result.json` (`review`, including
   its `coverage` line stating what was fully re-read vs spot-checked);
   every fix in `change_log`.
3. ≥3 queries executed; each has an answer or an explicit `unanswerable`;
   no answer cites a weak (`inferred_weak`) edge — enforced by
   `query_graph.py` (weak edges are excluded from answers) and by
   validator check E9 — and every node/edge id a stored query cites
   exists in `graph.json` (validator E11).
4. Every node/edge has `source_id` + `paragraph_id` + quote; no paragraph
   id looks like a page number; paper 1's DOI/title/authors appear nowhere
   on paper 2's nodes.
5. `merge_log` and `do_not_merge` are both non-empty in a two-paper case
   (if either is empty, re-check the alias candidates — an empty log usually
   means the check was skipped, not that there was nothing to decide;
   the validator warns W8 on this).
   Every cross-paper same-metric value pair has a `comparisons` entry.
6. `metrics.json` exists and was copied into `result.json` (`metrics`).
7. `result.json` exists under `/app/output/` with `case_id` and an honest
   `status` — `complete` only if checks 1–6 all passed.

## Minimal example

See `examples/minimal-example.md` (input + labelled EXAMPLE output). The
worked sample files are `examples/sample-input.json`,
`examples/sample-graph.json`, and `examples/sample-queries.json` — all
clearly marked SAMPLE, invented by the builder to test the scripts, not
official cases. A second worked example, `examples/cross-paper-example.md`
(an incremental update adding a third paper, with a merge, a do-not-merge,
and a justified `contradicts` edge), uses `examples/sample-input-v2.json`,
`examples/sample-graph-v2.json`, and `examples/sample-queries-v2.json`.
A weak-edge fixture, `examples/sample-graph-weak.json` with
`examples/sample-queries-weak.json`, shows the E9 failure (a query citing
an `inferred_weak` edge) and that `query_graph.py` excludes the weak edge
from the answer.
