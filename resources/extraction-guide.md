# Extraction guide — how the agent builds the graph (read before extracting)

## 0. Input discovery (do this first, every case)

1. Read `/input/case.json`. Note `case_id` and the input-file list.
2. Read `corpus-manifest.json` first. It is the only authority for which paper
   is which: each entry gives `source_id`, DOI, title, authors, source hash,
   licence. **The root DOI/title/authors belong to paper 1 only — never copy
   them onto paper 2.**
3. Read `primary-material.json` (paper 1) and `secondary-material.json`
   (paper 2) in full. `material.json` is only a paragraph index of the two —
   it is not a third paper and not evidence on its own. If a PDF is supplied
   instead, extract text with `pdftotext -layout` (poppler, preinstalled on
   this VM; if absent at evaluation time, fall back to the JSON/XML text and
   say so in `result.json`). `secondary-publisher.xml` is the JATS source for
   paper 2 — use it to check a paragraph id or a linearised formula, never to
   invent a page number.
4. Record in `result.json`: `case_id`, both `source_id`s, DOIs, and the input
   files actually read. If a file is missing, record it as missing and
   continue with what exists — do not reconstruct it.
5. **Paragraph coverage (exception-only).** Visit every paragraph of
   both papers in order and keep a coverage record in
   `/app/work/inventory.json`: counts (paragraphs visited / that yielded
   entities / that yielded nothing) plus a missed-extraction suspect list
   — paragraphs that yielded nothing **and** name a method, material,
   metric, or result, one line each with the paragraph id and why it looks
   suspicious. Paragraphs that genuinely name no entity are counted, not
   listed one by one. No paragraph is skipped silently — review checklist
   R1 re-checks the suspect list, and a suspect paragraph is re-read once
   before it is cleared.

## 1. Entity extraction — 抽得准

- Entity types (only these six): `researcher`, `material`, `method`, `task`,
  `metric`, `conclusion`.
- A node exists **only if the exact object is named in a paper paragraph**.
  Do not add commonsense concepts, textbook background, or entities the
  model "knows" about the topic. If in doubt, leave it out and list it in
  `unreported` as "candidate not evidenced".
- For every node record: `type`, `label` (surface form as written),
  `source_id` (its own paper), `paragraph_id` (JATS id, e.g. `s2-p4`),
  `quote` (≤400 chars, verbatim, containing the entity), `voice`
  (`authors_own` / `cited_other` / `unknown`). A cited-other claim is never
  presented as the paper's own result. `voice` is required — use
  `unknown` when the text gives no clue, never leave it blank (the
  validator rejects a missing or invalid `voice`, E2/E3).
- **The quote must contain the label.** The quote is the evidence that
  this paragraph names this entity: the label (or one of the node's
  listed aliases) must appear in the quote. A node whose quote does not
  contain its label is flagged by the validator (W6) — usually a quote
  borrowed from another paragraph. Fix the quote (use the paragraph that
  actually names the entity) or fix the label; if neither is possible
  the node goes, recorded in `change_log`.
- Researchers: only people named as authors or explicitly named in the text.
  Do not infer co-authors from a citation string. A researcher named only
  in the manifest author list gets a node **only if some paragraph of that
  paper names them** (title/author paragraph) — cite that paragraph and its
  quote. If no paragraph names them, create no researcher node and record
  it in `unreported` ("authors named in the manifest only, not in the
  paper text"); never borrow an unrelated paragraph's quote as evidence
  for a researcher node.
- Conclusions: a conclusion node states a claim **as the paper states it**,
  with its condition attached on the edge (`condition` field), never as a
  context-free fact.

**Worked extraction (SAMPLE — invented paragraph, not a real paper).**
Paragraph `x-p1`: "We applied high-performance liquid chromatography
(HPLC) to river water sample R1; HPLC separated the target compound with
94% recovery." Nodes: `method` "high-performance liquid chromatography
(HPLC)" (quote = the sentence, `paragraph_id` x-p1); `material` "river
water sample R1"; `metric` "recovery" (94% is a value, not a node — the
value lives on the edge's `condition`/evidence, not as its own node);
`conclusion` "HPLC separated the target compound with 94% recovery on
sample R1". Edges: `method —uses→ material` is **wrong** here (the method
was applied *to* the sample, not *using* the sample) — correct edges are
`method —applies_to→ material` and `method —produces→ conclusion`
(condition "sample R1, river water; metric recovery 94%"). Note what is
*not* a node: "94%" alone, "the target compound" without a name (too
vague to be an entity — record it in `unreported` as unnamed), and the
abbreviation "HPLC" on its own (it is an alias of the method node, listed
in `merge_log` with basis "paper defines abbreviation in this paragraph").
- **Type coverage.** After extraction, check per paper that every one of
  the six types that the paper actually uses is represented (see
  `summarize_graph.py` `coverage_by_source`). A type that is absent must
  have a reason recorded in `unreported` ("paper 1 names no metric" is a
  finding; a missing type with no reason is an incomplete extraction).
  Re-read the paper once for each absent type before concluding it is
  really absent.

## 2. Relation extraction — 连得对

- Relations (only the vocabulary in `relation-vocabulary.md`). Direction is
  part of the claim: `A outperforms B` ≠ `B outperforms A`.
- An edge exists **only if one paragraph states or directly entails the
  relation**. Co-occurrence in the same paragraph, a review paraphrase, and
  speculation ("may", "could", "suggests further work") are **never** direct
  evidence. Mark genuinely weak links `strength: inferred_weak` and never use
  them to answer a query.
- Every edge carries `condition` (dataset / sample / metric / setting the
  source states; empty string only if the source states none) and `evidence`
  (`source_id` + `paragraph_id` + short verbatim quote). The evidence
  `source_id` must be a paper that contains the claim.
- `supports` / `contradicts` are for claims about claims. A number in paper 2
  does not "contradict" a number in paper 1 unless a paper says so, or the
  two numbers are the same metric on the same defined object under the same
  stated conditions — record the comparison in `do_not_merge` / `unreported`
  instead of forcing a `contradicts` edge.

## 3. Alias normalisation — 对得齐

- Normalise case/whitespace/punctuation first (`"X-ray"` vs `"x-ray"`).
  Then, for each candidate alias pair, decide MERGE or DO-NOT-MERGE and
  record it — there is no third option, and no silent default:
  - **MERGE** only with a stated basis: the paper defines the abbreviation,
    the same DOI/sample/dataset id is given, or the same paragraph uses both
    forms for one object. Record in `merge_log` with `basis`, `source_id`,
    `paragraph_id`. One canonical node, aliases listed on it.
  - **DO-NOT-MERGE** when: same term, different paper, different sample /
    model instance / dataset / experimental conditions; same abbreviation for
    different expansions; same material name but different stated
    composition. Record in `do_not_merge` with `reason` and both source ids.
- **Never force every alias to merge, and never merge across papers on a
  shared generic term.** "Both papers use method X" does **not** mean they
  used the same physical sample, model instance, dataset, or conditions.
  A shared generic method/material term is a same-label candidate that
  usually ends in `do_not_merge` (different instances), not a merge.
- Same-file multiple formats (JSON + Markdown + XML of the **same** paper)
  are **not** cross-paper evidence.

## 4. Source binding — 回得去

- Every node and every edge: independent `source_id` + `paragraph_id` +
  short verbatim quote. A node from paper 1 never carries paper 2's
  paragraph id, and vice versa.
- Positions are organiser JATS paragraph ids. **This package has no PDF page
  numbers — never write "p. 1" / "page 1" / any invented page.** The
  validator rejects page-like paragraph ids.
- Inline formulae / sub- and superscripts were linearised in the text; quote
  them as they appear and do not "restore" a formula you cannot verify.
  Do not infer numbers from figures, supplementary files, or underlying
  clinical/experimental data — none are provided.

## 5. Queries — 查得到

- Write ≥3 real queries against the finished graph (templates in
  `query-templates.md`), run them with `scripts/query_graph.py`, and store
  the results in the graph's `queries` array and in `query-results.json`.
- Each query result lists the subgraph, the evidence, and — explicitly —
  what the graph **cannot** answer (`unanswerable`). A query with no result
  is reported as unanswered, never filled in from general knowledge.
- At least one query must be a cross-paper comparison (`compare` kind) that
  exercises the merge / do-not-merge decisions.

## 6. What is never done

- Never merge the two papers' conditions, samples, or numerical results
  into one conclusion. Never present a combined number.
- Never invent a DOI, author, paragraph id, page number, score, or datum.
- Never treat a label as a fact: "the task says X is about Y" is not evidence
  that paper 1 or paper 2 says so.
- Unreported items and source-internal conflicts stay in `unreported`
  verbatim — they are part of the deliverable, not a failure to hide.

## 7. Cross-paper comparisons — same metric, different papers

When both papers report a value for what looks like the same metric,
decide explicitly — never silently compare, never silently combine.
Decide in this order, and write the test down in the `reason`:

1. **Same defined object?** Same sample / model instance / dataset id, or
   the papers state it is the same object. If not — `incomparable`.
2. **Same metric definition?** Same quantity, same unit, same way of
   measuring. If not — `incomparable`.
3. **Same stated conditions?** Same setting the papers state (matrix,
   concentration, instrument, …). If not — `incomparable`.
4. All three match and the values differ — `conflicting`. All three match
   and the values agree — `comparable`.

`incomparable` is a verdict for a **named** mismatch at step 1, 2, or 3 —
never a default for "not sure". If the three tests cannot be run because
the papers do not state the object, metric, or conditions, say so in the
reason and keep the pair in `unreported` as undecided — do not call it
`incomparable` to close the question.

- **Stated comparison beats derived comparison.** When one paper
  explicitly compares its result against the other paper's stated result
  ("unlike the 92% reported by … for the same sample"), that statement is
  itself the evidence for a `compares` / `outperforms` / `contradicts`
  edge between the two papers — quote the stating paper; no `comparisons`
  verdict is needed first. A comparison the agent derives on its own from
  two values needs a `comparable` verdict first (steps 1–3 above).
- Record one entry in the graph's `comparisons` array (optional field in
  `resources/schema.json`):
  `{"metric": "...", "value_a": "...", "source_a": "<source_id>/<paragraph_id>",
  "value_b": "...", "source_b": "<source_id>/<paragraph_id>",
  "verdict": "comparable | incomparable | conflicting", "reason": "..."}`.
- **comparable** — same defined object, same metric, same stated
  conditions; the two values may then be compared in a query answer, with
  both values and both sources quoted.
- **incomparable** — different sample / model instance / dataset /
  conditions / metric definition. The values are recorded side by side and
  **not** compared, **not** combined, and **not** a contradiction. Also
  record the pair in `do_not_merge` and `unreported`.
- **conflicting** — same defined object, same metric, same stated
  conditions, different values. Only then add a `contradicts` edge between
  the two conclusion nodes, with both quotes as evidence, and record the
  conflict in `do_not_merge` as well. "Different numbers" alone is never
  enough — the object, metric, and conditions must all match.
- A paper that explicitly states its result differs from the other paper's
  is a `conflicting` verdict with the stating paper as the evidence source
  for the `contradicts` edge.
- Worked example (SAMPLE, invented): `examples/cross-paper-example.md` —
  a third paper re-measures the same sample and reports a different
  recovery, showing a merge, a do-not-merge, and a justified `contradicts`
  edge in one incremental update.

## 8. Hard cases — worked decisions (SAMPLE, invented paragraphs)

These are the decisions that most often lose points: a comparison with
no metric, a borrowed result reported as the paper's own, and an alias
the text does not settle. Each shows the wrong move and the right one.

**Case A — "better" with no metric is not `outperforms`.**
Paragraph `y-p3` (paper Y): "Method M2 performed better than M1 on our
samples." Wrong: an `outperforms` edge M2 → M1 with an empty `condition`
(the validator now rejects this, E10). Right: a `compares` edge M2 →
M1, `condition` "samples as stated, no metric named", `strength`
`direct_quote` — and record in `unreported` that no metric or numeric
comparison is stated. Only if another paragraph of the same paper names
the metric, the samples, and the values does the edge become
`outperforms` with that `condition` filled in.

**Case B — another paper's result is `cited_other`, never the paper's own.**
Paragraph `y-p4` (paper Y): "Sample et al. reported 92% recovery for
this compound." The conclusion node "92% recovery (Sample et al.)" gets
`voice: cited_other` and its evidence is `y-p4` — paper Y's paragraph,
not paper A's. Wrong: `voice: authors_own`, or an edge claiming paper Y
*produces* that 92%. Right: no `produces` edge from paper Y's method to
this conclusion; if paper Y later measures the same compound itself,
that is a separate conclusion node with `voice: authors_own` and its own
paragraph, and the two values get a `comparisons` entry (§7).

**Case C — an alias the text does not settle stays separate (F7).**
Paper Y writes "CC" in one paragraph and "column chromatography" in
another, but never defines the abbreviation and never uses both forms
for one object in the same paragraph. Wrong: merging them because "they
must be the same method" — that is guessing. Right: two nodes (or one
node only if the paragraphs clearly describe one object — they do not
here), no `merge_log` entry, and an `unreported` entry: "possible alias,
undecided — 'CC' vs 'column chromatography' in paper Y, kept separate;
the text defines no abbreviation". A human reviewer decides later; the
graph does not guess.
