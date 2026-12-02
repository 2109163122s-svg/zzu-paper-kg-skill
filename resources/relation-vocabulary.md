# Relation vocabulary (controlled — use only these)

| relation | meaning | direction | typical evidence |
|---|---|---|---|
| `uses` | subject employs object (method/material) in its work | method/task → method/material | "we used X to …", "X was applied" |
| `compares` | subject is compared with object in the paper | method/material → method/material | a comparison table / sentence naming both |
| `outperforms` | subject beats object **on a stated metric under stated conditions** | winner → loser | numeric comparison + metric + condition |
| `underperforms` | subject is worse than object on a stated metric/condition | loser → winner | as above, reversed |
| `supports` | subject evidence backs object claim | evidence/conclusion → conclusion | "these results support …" |
| `contradicts` | subject evidence conflicts with object claim **on the same defined object/conditions** | evidence → claim | explicit conflict; see note below |
| `measures` | subject quantifies object | method → metric (what it quantifies) | "X was measured by …" |
| `reports` | subject (paper/researcher) states object | researcher/paper → conclusion/metric | authors' own statement |
| `applies_to` | subject method/task applies to object domain/material | method/task → material/task | "X was applied to …" |
| `is_a` | subject is an instance/kind of object | entity → entity | definition in the paper |
| `authored_by` | paper/conclusion is authored by researcher | paper/conclusion → researcher | author list / manifest |
| `cites` | subject cites object (a paper or a claim) | paper → paper/claim | citation in text |
| `defines` | subject defines object (abbreviation, term) | paper/paragraph → entity | "X (hereafter Y)" |
| `produces` | subject yields object | method/material → material/metric | "X produced Y" |
| `requires` | subject needs object as a precondition | task/method → material/method | "X requires …" |

## Rules

- `outperforms` / `underperforms` **must** carry `condition` = metric +
  dataset/sample/setting as stated. A bare "better" with no metric is not
  an `outperforms` edge — use `compares` with the quoted wording, or record
  it in `unreported`. The validator rejects an `outperforms` /
  `underperforms` edge with an empty `condition` (E10) — see
  `extraction-guide.md` §8 Case A.
- `contradicts` is the most misused relation. Two different numbers in two
  different papers are **not** a contradiction: different samples, models,
  datasets, or conditions make them incomparable. Use `contradicts` only
  when a paper says so, or when the same metric on the same defined object
  under the same stated conditions gives different values — and then quote
  both values with both source ids in `do_not_merge` / `unreported`.
- `supports` needs a stated link, not co-occurrence. A conclusion and a
  result in the same paragraph do not automatically support each other.
- Never invent a relation to "complete" the graph. A sparse graph with
  honest gaps scores better than a dense graph with invented edges.
- `strength`: `direct_quote` (the quote states the relation) or
  `paraphrase_supported` (the quote directly entails it). `inferred_weak`
  edges are flagged in validation output and must never answer a query.

## One example per relation (SAMPLE — invented sentences, not from any real paper)

Each line shows the relation, the direction, and the minimum evidence the
quote must carry. Use these as pattern checks when labelling an edge, not
as quotations to copy into a graph.

- `uses` — "We used column chromatography (CC) to separate the target
  compound." Subject = the work/method doing the using; object = the method
  or material used.
- `compares` — "Recovery by CC (92%) and by HPLC (94%) is shown in Table 2."
  Both objects named in one comparison; no winner stated.
- `outperforms` — "HPLC gave 94% recovery on sample R1, higher than the 92%
  by CC on the same sample." Winner → loser; condition must carry metric
  (recovery) + sample (R1) — without them this is `compares`, not
  `outperforms`.
- `underperforms` — "CC gave 92% recovery on sample R1, lower than the 94%
  by HPLC on the same sample." Loser → winner; same condition rule.
- `supports` — "These results support the conclusion that CC is suitable
  for river water samples." The quote must state the link; a result merely
  sitting next to a conclusion does not support it.
- `contradicts` — "Our 85% recovery on sample R1 contradicts the 92%
  reported by Sample et al. for the same sample." Either the paper says so,
  or the same object/metric/conditions test (extraction-guide §7) is met
  with both values quoted.
- `measures` — "Recovery was measured by peak-area ratio against a standard."
  Subject = the method/metric doing the measuring; object = what is measured.
- `reports` — "We report a 92% recovery for the target compound on sample
  R1." Subject = researcher/paper; object = the conclusion or metric stated.
- `applies_to` — "CC was applied to river water samples from Site R1."
  Subject = method/task; object = the material or domain it was applied to.
- `is_a` — "Column chromatography is a separation method." A definition in
  the paper, not a textbook fact supplied by the model.
- `authored_by` — author list in the manifest: paper → researcher. Evidence
  is the paragraph of the paper that names the author (e.g. the author
  paragraph `a-p0`), quoted verbatim — the manifest entry is the
  cross-check that the name is spelled right, not the evidence itself.
  A researcher named only in the manifest, in no paragraph, gets no node
  (see `extraction-guide.md` §1).
- `cites` — "Sample et al. (2024) first reported CC separation of this
  compound." Subject = the citing paper; object = the cited paper or claim.
- `defines` — "Column chromatography (hereafter CC) was used throughout."
  The paragraph that introduces the abbreviation is the merge basis.
- `produces` — "CC separated the target compound with 92% recovery."
  Subject = method/material; object = the material, metric value, or
  conclusion it yields. The value belongs on the edge (`condition`), not
  as a node.
- `requires` — "The method requires a filtered sample before injection."
  Subject = the task/method; object = the precondition. "Requires" must be
  stated, not inferred from a method merely using something (that is `uses`).
