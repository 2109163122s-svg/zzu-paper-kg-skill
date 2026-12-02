# Usage & method — literature-knowledge-graph Skill

## What this Skill does

Builds an evidence-bound knowledge graph from **two independent papers** and
answers real queries against it. Workflow in 6 steps (full detail in
`SKILL.md`):

1. **Inventory** — read `/input/case.json`, then `corpus-manifest.json`
   (paper identities), then both papers (`primary-material.json`,
   `secondary-material.json`). Save `/app/work/inventory.json` first, with
   a coverage record: paragraph counts (visited / yielded entities /
   yielded nothing) plus a missed-extraction suspect list (paragraphs
   that yielded nothing and name a method, material, metric, or result).
2. **Extract** — entities (6 types) + relations (15-term controlled
   vocabulary, one invented SAMPLE example per relation in
   `resources/relation-vocabulary.md`), each bound to `source_id` + JATS
   `paragraph_id` + verbatim quote, into `/app/work/graph.json` per
   `resources/schema.json`; check per-paper type coverage.
3. **Align** — every alias candidate gets a recorded MERGE (with basis) or
   DO-NOT-MERGE (with reason). Shared generic terms across papers are
   usually *different* objects, not merges. Same-metric values across
   papers get an explicit `comparisons` verdict (`comparable` /
   `incomparable` / `conflicting`) decided by the object → metric →
   conditions test — `incomparable` only for a named mismatch, never a
   default; a paper's own explicit comparison against the other paper's
   stated result is itself the evidence for the edge.
4. **Validate → review → summarise** — run the validator, then the
   **targeted** second-pass content review (`resources/review-checklist.md`
   R1–R7: full re-read of query-answering and high-risk edges plus all
   alignment decisions, spot-check of the rest, in priority order), then
   `summarize_graph.py` for verifiable metrics. `query_graph.py` excludes
   `inferred_weak` edges from every answer (validator E9 enforces it).
5. **Query → export** — run the four stdlib scripts; ≥3 real queries
   including one cross-paper comparison; export readable `graph.md`.
6. **Report** — `/app/output/result.json` with `case_id`, honest `status`,
   sources, queries, `unreported`, uncertainty, change log, validation,
   **review outcome**, and **metrics**.

## Running it on a case (exact steps for a stranger/agent)

```bash
# 0. Locate the Skill (installed by the platform under /skills/weekly-skill)
#    and the case input:
ls /input/case.json
cat /input/case.json          # note case_id and input files
mkdir -p /app/work /app/output

# 1. Inventory (read corpus-manifest.json + both material files; record what was read)
#    -> /app/work/inventory.json

# 2-3. Extract + align following resources/extraction-guide.md
#    -> /app/work/graph.json, /app/work/queries.json  (templates: resources/query-templates.md)

# 4. Validate, review, summarise (scripts live in the Skill's scripts/ dir):
python3 scripts/validate_graph.py --graph /app/work/graph.json --manifest corpus-manifest.json --out /app/work/validation.json
#    exit 0 = pass; exit 1 = errors listed in validation.json — fix them, do not proceed
#    Then run the targeted second-pass content review (resources/review-checklist.md R1–R7)
#    with the papers open — full re-read of query-answering and high-risk edges plus all
#    alignment decisions, spot-check of the rest, in priority order; record the outcome
#    in result.json ("review", incl. "coverage": what was fully re-read vs spot-checked)
#    and fixes in change_log.
python3 scripts/summarize_graph.py --graph /app/work/graph.json --out /app/work/metrics.json
#    verifiable metrics: per-paper coverage, evidence completeness, counts

# 5. Query and export:
python3 scripts/query_graph.py --graph /app/work/graph.json --queries /app/work/queries.json --out /app/work/query-results.json
python3 scripts/export_graph.py --graph /app/work/graph.json --out-dir /app/work/export
#    produces export/graph.md, export/graph.dot, export/edges.csv

# 6. Write /app/output/result.json (all output_contract fields + case_id, status,
#    sources, queries, unreported, uncertainty, change_log, validation, review, metrics, limits)
#    and copy graph.json, query-results.json, metrics.json, export/graph.md into /app/output/
```

## Input discovery

| File | What it is | Where it is read from |
|---|---|---|
| `case.json` | case id + input-file list | `/input/case.json` |
| `corpus-manifest.json` | per-paper source_id, DOI, title, authors, hash, licence | case input dir |
| `primary-material.json` | paper 1 full paragraph text | case input dir |
| `secondary-material.json` | paper 2 full paragraph text | case input dir |
| `material.json` | paragraph index of the two papers (not a paper, not evidence) | case input dir |
| `secondary-publisher.xml` | paper 2 JATS source (check paragraph ids / linearised formulae) | case input dir |
| PDF (if supplied) | extract with `pdftotext -layout` | case input dir |

**Root DOI/title/authors belong to paper 1 only.** Never copy them onto
paper 2. Positions are organiser JATS paragraph ids, never PDF page numbers
(this package has no PDF page numbers).

## Dependencies and fallbacks (verified on this VM, 2026-11-26)

| Capability | This VM | Evaluation image | Fallback |
|---|---|---|---|
| Python 3 (scripts) | 3.12.3, stdlib only | pinned image, Python 3 expected | scripts use no third-party packages |
| Node | 24.22.1 | not required | not used by this Skill |
| `pdftotext` (PDF input) | poppler 24.02.0 present | `pdf-text-tool` declared | use supplied JSON/XML text; record fallback |
| LibreOffice / LaTeX / pandoc / tesseract / Graphviz | LibreOffice present; LaTeX, pandoc, tesseract absent | not required | none needed; skip PNG render if Graphviz absent, ship `graph.md` |
| Network / API keys | none needed | none needed | — |

## Local test (builder's own run, 2026-11-29 — v1.3 verification)

The v1.3 validator was checked against all three fixtures first
(regression: no valid fixture breaks), then against 10 mutated copies,
then in a fresh end-to-end run of the v1.3 Skill (below).

```bash
python3 scripts/validate_graph.py --graph examples/sample-graph.json
# -> exit 0, status pass, 8 nodes / 4 edges, 0 errors, 1 warning (W2 only;
#    new checks E10/E11/W6/W8 fire on nothing in the valid fixture)
python3 scripts/validate_graph.py --graph examples/sample-graph-v2.json
# -> exit 0, status pass, 11 nodes / 7 edges, 0 errors, 1 warning (W2 only)
python3 scripts/validate_graph.py --graph examples/sample-graph-weak.json
# -> exit 1, exactly 1 error (E9, stored query q4 cites weak edge e05),
#    warnings now include W6 on node n007 ('C. Demo' — its quote is the
#    soil-sample sentence, borrowed from another paragraph; a genuinely
#    broken node the old validator could not see)
python3 scripts/summarize_graph.py --graph examples/sample-graph.json
# -> nodes_quote_label_mismatch [], edges_missing_condition [],
#    edges_missing_strength []; weak fixture: mismatch ['n007']
```

Negative tests (each a one-field mutation of `sample-graph.json`,
run 2026-11-29, each fails with exactly the intended check): edge
missing `strength` → E10; edge missing `condition` → E10; invalid
`strength` 'probably' → E10; `outperforms` edge with empty `condition`
→ E10; node missing `voice` → E2; invalid `voice` 'maybe' → E3; stored
query citing node `n999` / edge `e999` → E11 (two errors); node quote
swapped to another paragraph's sentence → W6; empty `merge_log` → W8;
empty `do_not_merge` → W8 (plus the E4 the empty log re-exposes).

Fresh end-to-end run of the v1.3 Skill on the sample case (2026-11-29,
work in `~/workspace/bohrium/10-v13-run/`, trace
`~/workspace/bohrium/10-improvement-trace-v13.jsonl`, validated with
`playground trace validate`: valid=true, 8/8 usable events): `case.json`
+ manifest + both material files built from the sample input, then
inventory (6 paragraphs visited, 0 suspects), fresh extraction (not
copied from the fixture), targeted review (R1–R7 pass), validate +
summarise + query + export, and `result.json` with `status: complete`,
8 nodes / 4 edges, evidence 8/8 nodes and 4/4 edges, conditions 4/4,
`nodes_quote_label_mismatch` [], 3 queries (2 answered, 1 unanswered),
1 `comparisons` entry (recovery 92% vs 71%, verdict `incomparable`).
Re-running all four scripts a second time produces byte-identical
validation, metrics, query-results, graph.md, graph.dot, and edges.csv
outputs. Three honest differences from the v1 fixture, all recorded in
the run's `result.json` `change_log`: (1) e01/e03 are `applies_to`
(method → material) instead of the fixture's material `-uses->` method,
following the extraction-guide §1 worked example (`uses` direction is
method/task → method/material); (2) the `comparisons` entry the Skill
§7 requires for the 92%-vs-71% pair, which the fixture only recorded
in `do_not_merge`; (3) the stored q1 answer is the executed
"1 edge(s) incident to 'river water sample R1'" — the fixture's stored
"2 edge(s)" with only e01 listed was stale.

## Local test (builder's own run, 2026-11-28 — v1.2 verification)

Sample input (invented by the builder, clearly labelled SAMPLE — two tiny
fake papers about chromatography, `examples/sample-input.json`) and a
hand-built sample graph (`examples/sample-graph.json`, 8 nodes, 4 edges,
1 merge, 3 do-not-merge entries) plus 3 sample queries
(`examples/sample-queries.json`).

```bash
python3 scripts/validate_graph.py --graph examples/sample-graph.json --out /tmp/kg-test/validation.json
# -> exit 0, status pass, 8 nodes / 4 edges, 0 errors, 1 warning (W2: the sentence
#    "The method used is column chromatography (CC)." legitimately evidences two nodes
#    in the tiny sample; was 3 warnings before the v1.2 researcher-quote fix)
python3 scripts/summarize_graph.py --graph examples/sample-graph.json --out /tmp/kg-test/metrics.json
# -> exit 0, 8 nodes / 4 edges, evidence bound 8/8 nodes and 4/4 edges,
#    conditions 4/4, queries 3 total (2 answered, 1 unanswered)
python3 scripts/query_graph.py --graph examples/sample-graph.json --queries examples/sample-queries.json --out /tmp/kg-test/query-results.json
# -> exit 0, 3 queries run: 2 answered, 1 unanswered (no 'outperforms' relation — correctly reported, not invented)
python3 scripts/export_graph.py --graph examples/sample-graph.json --out-dir /tmp/kg-test/export
# -> exit 0, graph.md + graph.dot + edges.csv written
# Negative test: a graph with paragraph_id "page 3" and an unrecorded duplicate node
# -> validate_graph.py exit 1, errors E6 (page-like paragraph id) and E4 (duplicate node)
# Negative test 2: a comparisons entry with verdict "maybe"
# -> validate_graph.py exit 1, error E8 (no valid verdict)
```

Full end-to-end run of the v1.2 Skill on the sample case (2026-11-28):
`case.json` + manifest + both material files built from the sample input,
then inventory (6 paragraphs visited, 0 suspects), extraction, targeted
review (query-answering edge e01 fully re-read, remaining edges e02–e04
spot-checked, all alignment decisions re-checked, R6 paper-1-DOI check),
validate + summarise + query + export, and `result.json` with `status:
complete`, 8 nodes / 4 edges, evidence 8/8 nodes and 4/4 edges, 3 queries
(2 answered, 1 unanswered). Re-running all four scripts a second time
produces byte-identical validation, metrics, query-results, and graph.md
outputs. Weak-edge fixture (`examples/sample-graph-weak.json`):
`validate_graph.py` exit 1 with exactly one error, E9 (stored query q4
cites the `inferred_weak` edge e05); `query_graph.py` on
`examples/sample-queries-weak.json` runs 2 queries (1 answered,
1 unanswered) with e05 listed as `weak_edges_excluded` and absent from
every answer. E8 negative test (a `conflicting` verdict with empty
`source_a`) fails with E8; W5 negative test (orphan node) warns W5 and
still passes.

Second fixture — incremental update with a third paper
(`examples/sample-input-v2.json`, `examples/sample-graph-v2.json`: 11 nodes,
7 edges, 2 merges, 5 do-not-merge entries, 1 `comparisons` entry with verdict
`conflicting`, plus 7 sample queries in `examples/sample-queries-v2.json`):

```bash
python3 scripts/validate_graph.py --graph examples/sample-graph-v2.json
# -> exit 0, status pass, 0 errors, 1 warning (W2, same tiny-sample cause;
#    was 3 warnings before the v1.2 researcher-quote fix)
python3 scripts/summarize_graph.py --graph examples/sample-graph-v2.json
# -> exit 0, 11 nodes / 7 edges, evidence bound 11/11 nodes and 7/7 edges,
#    comparisons: 1 conflicting; queries 7 total (6 answered, 1 unanswered)
python3 scripts/query_graph.py --graph examples/sample-graph-v2.json --queries examples/sample-queries-v2.json
# -> exit 0, 7 queries run: 6 answered, 1 unanswered (q2 'outperforms' — correctly unanswered)
python3 scripts/export_graph.py --graph examples/sample-graph-v2.json --out-dir /tmp/kg-test-v2/export
# -> exit 0, graph.md now includes a "Cross-paper comparisons" section
# Reproducibility: running all four scripts a second time on the v2 graph
# produces byte-identical validation, metrics, query-results, and graph.md outputs.
```

Full worked narrative for the v2 fixture: `examples/cross-paper-example.md`.

## Limits (honest)

- Extraction quality depends on the executing model reading the papers; the
  scripts validate structure and evidence completeness, they cannot verify
  that a quote really states the claimed relation — the human reviewer can,
  because every edge carries its quote and paragraph id.
- The graph covers only the two papers in the case; it says nothing about
  the wider literature.
- No figures, supplementary files, or underlying data are provided, so no
  numbers are inferred from them; anything not in the text is `unreported`.
- Abbreviation/alias decisions that the text does not settle are kept as
  separate nodes and recorded, not guessed.
- Budgets: the Skill is designed to fit the platform budget (64 model
  requests, 900 s, 16384 tokens/response) — extraction is one careful pass
  per paper plus a short alignment pass; the scripts run in under a second.

## Self-check method

Run the 7 checks in `SKILL.md` ("Self-check") before reporting done. The
fastest mechanical check is: `validate_graph.py` exit 0, `query-results.json`
shows ≥3 queries with every result carrying either an answer or an explicit
`unanswerable` and no weak edge in any answer, and `result.json` exists under
`/app/output/` with the case's `case_id` and an honest `status`. The content
check that no script can do is the targeted second-pass review
(`resources/review-checklist.md` R1–R7) — re-read the query-answering and
high-risk edge quotes against the papers.

## File map

- `SKILL.md` — the Skill (this file's companion; read it first at runtime)
- `README.md` — this usage/method doc
- `CHANGELOG.md` — version history (v1.0–v1.3, with scores and reasons)
- `resources/schema.json` — graph JSON schema (incl. optional `comparisons`;
  v1.3: `condition` + `strength` required on edges, `voice` required on nodes)
- `resources/extraction-guide.md` — extraction / alignment / evidence rules
  (incl. §7 cross-paper comparisons, §8 hard-case worked decisions,
  paragraph + type coverage, quote-must-contain-label rule)
- `resources/relation-vocabulary.md` — the 15 controlled relations, one
  invented SAMPLE example per relation
- `resources/query-templates.md` — ≥3 query templates (incl. cross-paper
  compare, per-paper `source_id` filters, and Q9 for a paper's own
  cross-paper statement)
- `resources/incremental-update.md` — adding a new paper without renumbering
- `resources/review-checklist.md` — targeted second-pass content review
  R1–R7 (priority order, full re-read vs spot-check recorded)
- `resources/exceptions.md` — failure modes F1–F15 + human handover points
- `scripts/validate_graph.py` — schema/evidence/duplicate/merge/comparison
  validation (E1–E11, W1–W6, W8; E9 rejects a query citing a weak edge;
  E10 rejects edges missing condition/strength or an outperforms claim
  with no condition; E11 rejects stored queries citing unknown ids;
  W6 flags a node quote that does not contain its label)
- `scripts/query_graph.py` — executes queries; `inferred_weak` edges are
  excluded from answers and listed as `weak_edges_excluded`
- `scripts/summarize_graph.py` — verifiable metrics (coverage, evidence
  completeness, counts) for `result.json`, incl. v1.3
  `nodes_quote_label_mismatch` and edges missing condition/strength
- `scripts/export_graph.py` — readable graph.md + graph.dot + edges.csv
- `examples/minimal-example.md` — minimal call example (labelled EXAMPLE)
- `examples/sample-input.json`, `examples/sample-graph.json`,
  `examples/sample-queries.json` — builder's SAMPLE test fixtures (invented)
- `examples/cross-paper-example.md` — incremental update + justified
  `contradicts` edge (labelled EXAMPLE)
- `examples/sample-input-v2.json`, `examples/sample-graph-v2.json`,
  `examples/sample-queries-v2.json` — builder's SAMPLE v2 fixtures (invented)
- `examples/sample-graph-weak.json`, `examples/sample-queries-weak.json` —
  weak-edge fixture: validator must fail with E9 (stored query cites the
  weak edge e05); query script must exclude e05 from every answer

## Changelog

- **v1.3 — 2026-11-29** (improvement round after the third score: v1.2
  scored 79, attempt 116465; leader 89.67, gap 10.67. Lean by design:
  no new workflow step, no new agent pass — the v1.1 lesson was that
  added workload inside the fixed budget costs points, so v1.3 spends
  its budget on mechanical enforcement of rules the Skill already
  stated in prose but no script checked, plus one compact hard-case
  worked example):
  - 更严的自检（脚本强制）： 校验器新增 E10（边缺 `condition`/`strength`、
    `strength` 非法、`outperforms`/`underperforms` 空 `condition`）、
    E11（已存查询引用不存在的节点/边 id）、E2/E3（节点缺 `voice` 或
    `voice` 非法——`unknown` 永远可用，故缺失无合法理由）、W6（节点
    quote 不包含其 label/别名——借来的 quote 的机械信号）、W8（两篇
    图谱中 `merge_log`/`do_not_merge` 为空）；`schema.json` 同步把
    `condition`、`strength` 列为边必填、`voice` 列为节点必填；
    `summarize_graph.py` 新增 `nodes_quote_label_mismatch`、
    `edges_missing_condition`、`edges_missing_strength` 三项可复算指标。
    10 个单字段变异负向测试各命中其对应检查；三份有效 fixture 仍
    0 错误通过（弱边 fixture 仍恰好 1 个错误 E9，另新增 W6 命中其
    本就损坏的 n007 节点）。
  - 更多实例： 抽取指南新增 §8 疑难情形（无指标的 "better" 降级为
    `compares`、引述他人结果的 `cited_other` 声音、文本未定的别名
    保持分离 F7），三例均为评审最易扣分的判断。
  - 修正两处自相矛盾： `authored_by` 的证据改为论文中点名作者的段落
    （manifest 只作拼写核对，不再作证据）；`measures` 方向由含糊的
    "method/metric → metric" 改为 "method → metric"。另修正
    `cross-paper-example.md` 中过期的 "3 warnings"（实测为 1 条 W2）。
  - 全新端到端验证： 用 v1.3 Skill 在样例任务上从头跑一次
    （`10-v13-run/`，轨迹 `10-improvement-trace-v13.jsonl`，
    `playground trace validate` valid=true，8/8 可用事件），
    `result.json` 状态 complete，二次运行六份脚本输出字节一致；
    该轮复核按指南纠正了 fixture 中 e01/e03 的关系方向（`uses`→
    `applies_to`）并补上了 §7 要求的 `comparisons` 裁决，均记入
    `change_log`。
- **v1.2 — 2026-11-28** (improvement round after the second score: v1.1
  scored 66, attempt 113968, down from v1.0+GitHub 70, attempt 113691.
  Honest note: the identical v1.0 bundle scored 67 without GitHub and
  effectively ~65 with the +5 GitHub bonus (70 total) across two runs, so
  run-to-run grading movement of a few points exists and the 4-point drop
  is suggestive, not proof of a real regression. v1.2 nevertheless removes
  the three plausible v1.1 cost drivers and keeps v1.0's lean shape):
  - 流程（对 v1.1 的修正）： 逐段覆盖表改为只记例外（计数 + 可疑段清单），
    第二遍复核改为靶向复核（问答边/高风险边/全部对齐决策全文重读，其余
    抽查 ≥3 条或 25%，按优先级执行，`review.coverage` 如实记录全文重读与
    抽查的范围）；`partial` 只在复核发现的缺陷无法在预算内修复时才用，
    不再因抽查未跑完就降级。工作流回到 v1.0 的精简形态。
  - 比较裁决去偏： 对象 → 指标定义 → 条件三步判定，`incomparable` 只
    用于指明的某一步不匹配，禁止默认；一篇论文明确比较另一篇的已报结果
    时，该陈述本身就是边的证据，无需先过 `comparisons` 裁决；自行从两
    个数值推导的比较仍需先有 `comparable` 裁决。
  - 更多实例： 15 个关系各一个虚构 SAMPLE 例句（`relation-vocabulary.md`），
    抽取指南新增一段完整的虚构段落抽取示例（节点/边的取舍与反例），查询
    模板新增 Q9（论文自身的跨篇比较陈述）。
  - 更严的自检（脚本强制）： `query_graph.py` 不再让 `inferred_weak` 边
    回答任何查询（结果中列为 `weak_edges_excluded`）；校验器新增 E9（已存
    查询引用弱边即报错）、E8 补强（`conflicting` 裁决必须有 source_a/source_b）、
    W5（孤儿节点警告）；弱边 fixture（`sample-graph-weak.json`）验证 E9 与
    弱边排除均生效。
  - 保留 v1.1 的有效改进： `summarize_graph.py` + metrics、按论文分类型
    覆盖、异常表 F1–F15、v2 增量更新示例、查询 `source_id` 过滤、E8/W4。
- **v1.1 — 2026-11-27** (improvement round after the first score: 67/100,
  leader 89.67; reviewer note: "refine for a more complete and rigorous
  solution"). Changes, mapped to the scoring dimensions:
  - 实际效果： 段落覆盖表（每段必访或注明无实体）、按论文分类型覆盖检查、
    跨论文同指标比较（`comparisons`：comparable / incomparable /
    conflicting，只有 conflicting 才可建 `contradicts` 边）。
  - 使用增益： 新增 `summarize_graph.py`，把覆盖率、证据完整度、各维度
    计数写进 `result.json`（`metrics`），增益可由图本身复算验证。
  - 创新增益： 形式化的跨论文比较裁决 + 增量更新实作示例（v2 样本：
    同一样本合并、不同方法实例不合并、真正冲突的 `contradicts` 边）。
  - 可靠体验： 新增第二遍内容复核清单（R1–R7，每步输出/验证/回退表）、
    异常处理表（F1–F15，含人工接管点）、查询的按论文 `source_id` 过滤、
    校验器新增 E8/W4 与弱边计数。
  - 生态贡献： 第二个实作示例（跨论文示例 + v2 样本）、文件地图与本地
    测试记录更新、复现性验证（四脚本二次运行字节一致）。
  - No behaviour change to the v1 sample fixtures: they still validate,
    query, and export with the same results as before.
- **v1.0 — 2026-11-26** — first submission (attempt 112261, scored 67).

- Verified with `python -m py_compile` and `scripts/validate_graph.py --graph examples/sample-graph.json`.
