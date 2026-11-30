---
name: weekly-skill
description: Multi-paper Literature Knowledge Graph construction, cross-paper entity disambiguation, verbatim evidence binding (JATS paragraph_id and PDF bbox), deterministic verification, subgraph querying, incremental updates, and GraphML/JSON-LD export skill. Use whenever a task requires building, aligning, querying, or updating a verifiable literature knowledge graph from one or more scientific papers.
---

# 阅读15｜文献知识图谱构建：跨篇对齐、证据绑定与可查询图谱导出

本 Skill 将单篇或多篇科研材料（`corpus-manifest.json` / `primary-material.json` + `secondary-material.json` / JATS XML / PDF / Markdown / TXT / CSV）转化为**节点有实体、边有方向、证据逐字可回查、跨篇来源严格隔离、支持至少 3 个真实查询与增量更新**的知识图谱产物集（`result.json`、`kg.json`、`kg.jsonld`、`kg.graphml`、`kg_report.md`）。

核心工程护栏（全部为可判定硬约束，不得违背）：
1. **逐字引文与词边界铁律**：每个节点与每条边必须绑定 `{source_id, paragraph_id, page, quote}`；**严禁截断词首尾或数字前缀**（例如不得从 `"15 mg"` 或 `"0.5 mg"` 截取 `"5 mg"`，不得把 `p < 0.05` 改写为 `p > 0.05`）。
2. **分篇来源绝对隔离**：每篇论文保留独立 `source_id`、`title`、`authors`、`doi`、`source_sha256_16`；**绝不把第一篇（primary）的 DOI/作者套用到第二篇（secondary）**；
3. **防伪造 PDF 页码**：对 JATS XML / JSON / Markdown 等无物理页码材料（`has_pdf_pages: false`），位置严格使用组织方 `source_id` + `paragraph_id`（`page: null`），**严禁把自建页面 1 冒充原 PDF 页码**；
4. **跨篇同名实体显式决策 & 防通用术语误合并**：多篇语料中的任何同名/别名实体必须显式写入 `merge_log[]`（且合并节点须具备 `>= 2` 篇来源证据）或 `non_merge_decisions[]`，**禁止隐式合并**；`method`、`model`、`mice`、`dataset`、`accuracy` 等通用术语跨篇严禁合并；
5. **跨篇查询覆盖 & 独立落盘**：通过 `query_kg.py` 实跑 `>= 3` 个查询（多篇语料须至少 1 个查询跨越多个 `source_id`），并由 `make_result.py` 独立落盘 `query_results.json` 与 `artifacts[]` 声明。

---

## 执行前路径约定（每段命令自洽定位 `SKILL_DIR`）

```bash
SKILL_DIR="/skills/weekly-skill"
[ -f "$SKILL_DIR/scripts/ingest_corpus.py" ] || SKILL_DIR="$(cd "$(dirname "$(find /skills /app -maxdepth 4 -name 'ingest_corpus.py' 2>/dev/null | head -n 1)")/.." && pwd)"
```

---

## 6 步工作流（64 次请求 / 900 秒预算）

### Step 1：探测 `/input` 语料结构并落盘初始骨架（预算 ≤ 3 次请求）
```bash
SKILL_DIR="/skills/weekly-skill"
[ -f "$SKILL_DIR/scripts/ingest_corpus.py" ] || SKILL_DIR="$(cd "$(dirname "$(find /skills /app -maxdepth 4 -name 'ingest_corpus.py' 2>/dev/null | head -n 1)")/.." && pwd)"
mkdir -p /app/work /app/output
python3 "$SKILL_DIR/scripts/ingest_corpus.py" inspect --input-dir /input --out /app/work/case_brief.json
python3 "$SKILL_DIR/scripts/make_result.py" init --case /input/case.json --out /app/output/result.json
```

### Step 2：解析全部语料与分篇元数据（预算 ≤ 3 次请求）
将 `case_brief.json` 中的 `recommended_materials`（或全部材料路径）一次性传入 `parse`：
```bash
SKILL_DIR="/skills/weekly-skill"
[ -f "$SKILL_DIR/scripts/ingest_corpus.py" ] || SKILL_DIR="$(cd "$(dirname "$(find /skills /app -maxdepth 4 -name 'ingest_corpus.py' 2>/dev/null | head -n 1)")/.." && pwd)"
python3 "$SKILL_DIR/scripts/ingest_corpus.py" parse <MATERIAL_PATHS...> --out /app/work/corpus
```
- 先读 `/app/work/corpus/reading_digest.md` 核对每篇 `source_id` 各自的 `title / authors / doi / has_pdf_pages`；
- 再读 `/app/work/corpus/candidates.md` 获取预绑 `source_id:paragraph_id` 的关系候选句。

### Step 3：按节分页精读原文（预算 ≤ 8 次请求）
```bash
SKILL_DIR="/skills/weekly-skill"
[ -f "$SKILL_DIR/scripts/ingest_corpus.py" ] || SKILL_DIR="$(cd "$(dirname "$(find /skills /app -maxdepth 4 -name 'ingest_corpus.py' 2>/dev/null | head -n 1)")/.." && pwd)"
python3 "$SKILL_DIR/scripts/ingest_corpus.py" section /app/work/corpus/corpus.json --name "Results" --max-chars 6000
python3 "$SKILL_DIR/scripts/ingest_corpus.py" search /app/work/corpus/corpus.json --q "<keyword>"
python3 "$SKILL_DIR/scripts/ingest_corpus.py" get /app/work/corpus/corpus.json <anchor_or_paragraph_id> --window 1
```
若返回 `"truncated": true`，必须传 `--start-anchor <next_anchor>` 续读。

### Step 4：起草 `/app/work/kg_raw.json` 并执行 ≥ 3 个图谱查询（预算 ≤ 12 次请求）
```json
{
  "nodes": [
    {
      "node_id": "ENT0001",
      "canonical_name": "实体标准名",
      "aliases": ["别名或缩写"],
      "type": "method",
      "evidence": [
        {"source_id": "primary", "paragraph_id": "sec2-p1", "page": null, "quote": "原文逐字短引"}
      ]
    }
  ],
  "edges": [
    {
      "edge_id": "REL0001",
      "source_node": "ENT0001",
      "target_node": "ENT0002",
      "relation": "outperforms",
      "conditions": "数据集/样本量/对照基线（未说明写 not stated in source）",
      "evidence_strength": "direct",
      "evidence": [
        {"source_id": "primary", "paragraph_id": "sec2-p3", "page": null, "quote": "原文逐字短引"}
      ]
    }
  ],
  "merge_log": [
    {"kept_node_id": "ENT0001", "merged_label": "缩写", "basis": "跨篇实体对齐依据"}
  ],
  "non_merge_decisions": [
    {"candidate_label": "通用术语或同名异物", "sources": ["primary", "secondary"], "reason": "实验条件/物理样品不同，不得合并"}
  ],
  "conflicts": [],
  "queries": []
}
```
用 `query_kg.py` 至少执行 **3 个**真实查询并写入 `queries[]`（若某查询无证据支持，诚实保留 `status: "undeterminable"`）：
```bash
python3 "$SKILL_DIR/scripts/query_kg.py" query /app/work/kg_raw.json --entity "<实体>" --hops 1 --query-id Q1 --question "..."
```
- **实体与关系覆盖要求**：覆盖题面关注的核心实体类型（`researcher`、`material`、`method`、`task`、`metric`、`dataset`、`finding`）；当论文存在明确作者时建立 `researcher` 节点与 `authored_by` 边，核心科学结论建立 `finding` 节点；**禁止将宽泛共现关系 `related_to` 标为 `evidence_strength: "direct"`**（必须使用 `evaluated_on`、`uses`、`outperforms` 等具体关系，或标为 `indirect`）。
- **若任务为增量更新**：运行 `python3 "$SKILL_DIR/scripts/query_kg.py" merge-update --base <base.json> --incoming <new.json> --out /app/work/kg_raw.json`。

### Step 5：确定性门禁校验（预算 ≤ 5 次请求）
```bash
SKILL_DIR="/skills/weekly-skill"
[ -f "$SKILL_DIR/scripts/verify_kg.py" ] || SKILL_DIR="$(cd "$(dirname "$(find /skills /app -maxdepth 4 -name 'verify_kg.py' 2>/dev/null | head -n 1)")/.." && pwd)"
python3 "$SKILL_DIR/scripts/verify_kg.py" /app/work/corpus/corpus.json /app/work/kg_raw.json --out /app/work/qa_report.json --strict
```
若 `all_passed: false`，按 `errors[]` 修正锚点、页码（`page: null`）、逐字引文、比较符方向、通用词误合并或补充查询后重跑至 `all_passed: true`。

`verification.checks[].status` 五态取值图例：
- `pass`：核验通过；
- `warn`：存在疑点但不阻断（须在 `uncertainty[]` 留痕）；
- `fail`：硬错误阻断，必须修正后重跑；
- `skipped`：前置条件缺失（如语料未解析），非本项失败；
- `n/a`：当前 case 不适用（如非增量更新任务无 `incremental_update_log`）。

### Step 6：装配全契约 `result.json` 与多格式图谱并终检（预算 ≤ 4 次请求）
```bash
SKILL_DIR="/skills/weekly-skill"
[ -f "$SKILL_DIR/scripts/make_result.py" ] || SKILL_DIR="$(cd "$(dirname "$(find /skills /app -maxdepth 4 -name 'make_result.py' 2>/dev/null | head -n 1)")/.." && pwd)"
python3 "$SKILL_DIR/scripts/make_result.py" finalize \
  --case /input/case.json \
  --corpus /app/work/corpus/corpus.json \
  --kg /app/work/kg_raw.json \
  --qa /app/work/qa_report.json \
  --out /app/output/result.json
python3 "$SKILL_DIR/scripts/make_result.py" validate --case /input/case.json --result /app/output/result.json
```

---

## 异常处置手册（Failure Modes）
- **加密 PDF（`rc=2`, `fatal: "encrypted"`）**：直接调用 `make_result.py finalize --case /input/case.json --answers '{"status":"refused","status_reason":"encrypted PDF requires password"}' --out /app/output/result.json`。
- **纯图无文字层（`rc=4`, `fatal: "no_text"`）**：直接调用 `make_result.py finalize --answers '{"status":"undeterminable","status_reason":"scanned PDF without text layer"}' --out /app/output/result.json`。
- **跨篇冲突或条件不一致**：保留双方边与各自 `source_id:paragraph_id` 证据，写入 `conflicts[]` 与 `non_merge_decisions[]`，严禁将不同论文的数值混为一个结论。
