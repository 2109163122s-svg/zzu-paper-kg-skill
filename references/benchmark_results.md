# 本地实测基准报告（Benchmark Results）

> **重要声明**：以下全部数据来自本地公开论文与合成夹具的实测复跑（`scripts/selftest.py` 与真实双篇对照 `references/real_ab.md`），**不是平台隐藏案例成绩**。

## 1. 公开双篇语料解析与候选抽取实测（`paper.pdf` + `attn.pdf`）
- **输入**：`S1: paper.pdf`（14 页，生物医学）+ `S2: attn.pdf`（15 页，AI/CS，首页纯图无文字层）
- **解析命令**：`python3 scripts/ingest_corpus.py parse paper.pdf attn.pdf --out work/corpus`
- **实测输出**：
  - `sources`: `["S1", "S2"]`（来源元数据严格隔离，`S2` 诚实保留 `unreadable_page` 告警）
  - `blocks`: **1,469** 块（全部带 `source_id` + `paragraph_id` + `bbox`）
  - `candidates`: **105** 条关系候选句（`candidates.md`）

## 2. 26 项回归与对抗核验测试（`scripts/selftest.py`）
运行 `python3 scripts/selftest.py`（零二进制依赖），**26/26 项全通过**：
1. `inspect` 自动区分科研材料与任务说明并识别 `corpus_bundle`；
2. `init` 立即写入诚实初始骨架（`status: partial`）；
3–4. `parse` 严格隔离 `primary` 与 `secondary` 的 DOI/作者/标题并保持 `has_pdf_pages: false`；
5–6. `section`（`truncated` + `next_anchor` 分页）、`search`、`get`（窗口上下文）全通过；
7–11. 多篇图谱 + 3 个真实查询（含 `undeterminable`）+ Unicode/上标归一通过 `verify_kg --strict --pedantic`；
12. 对抗拦截：无物理页码材料伪造 `page: 1`（`fabricated_pdf_page`, `rc=1`）；
13. 对抗拦截：第二篇材料误用第一篇 DOI（`cross_source_provenance_leak`, `rc=1`）；
14. 对抗拦截：通用术语 `mice` 跨篇强行合并（`generic_term_overmerge`, `rc=1`）；
15. 对抗拦截：引文数值篡改（`92.5% → 99.9%`, `rc=1`）；
16. 对抗拦截：少于 3 个查询（`insufficient_queries`, `rc=1`）；
17. 对抗拦截：悬空边（`dangling_edge`, `rc=1`）；
18. 增量更新 `merge-update`：保留既有 `ENT0001` 编号、阻断通用词合并、检出相反关系冲突（`conflicts=1`）；
19–20. `finalize` 同步导出 `result.json` + `kg.json` + `kg.jsonld` + `kg.graphml` + `kg_report.md` 并通过 `validate`；
21–22. JATS XML（保留 `p-jats-1`）与 CSV 表格联合解析；
23–24. PDF 物理页码解析、加密 PDF 阻断（`rc=2`）及 `refused` 单行 `finalize` 校验通过；
25. PDF 标题与多作者（含上标数字剥离）防错抽回归测试：拦截 `https://doi.org/... OPEN` 假标题，完整提取真标题与作者列表；
26. `source`/`target` 边端点别名兼容与 `incremental_update_log` 透传至 `result.json` 及第 10 项自证检查（`incremental_update_logged`）。

## 3. 真实同模型公平 A/B 对照与可复算对抗测试摘要
- **可复算对抗夹具**（`python3 scripts/benchmark_compare.py --ab-eval`，基于 `examples/ab_eval_cases.json`）：一键复核 `base_agent_output`（`rc=1`, 检出 `fabricated_pdf_page`、`cross_source_provenance_leak`、`generic_term_overmerge`、`dangling_edge`、`insufficient_queries` 等硬错误）与 `skill_output`（`rc=0`, `0` 错 `0` 警）。
- **真实双篇公平对照**：详见 [real_ab.md](real_ab.md) —— 即使在给定相同 `corpus.json` 与 `kg_schema.json` 的严格控制组 `Arm A-same-corpus` 下，无 Skill 基线仍缺增量更新与多格式导出（且现 `verify_kg` 已兼容 `source`/`target` 边端点别名以防误杀）；加载本 Skill 的 `Arm B-v2` 覆盖 **10/10 实体类型**（44 节点 / 44 边 / 109 条逐字证据）、跑通 `merge-update` 增量更新与 3 个查询（含 `undeterminable`），`verify_kg --strict --pedantic` 一次全绿（`rc=0`）。
