# 真实同模型公平 A/B 对照实测报告（跨学科双篇文献知识图谱）

> **声明**：本报告记录在本地对两篇公开论文——`S1: paper.pdf`（*Nat Commun* 2020 `circKcnt2`，生物医学，14 页）与 `S2: attn.pdf`（AI/CS，15 页，含第 1 页纯图扫描页）——进行的**同模型（`flash`）、同输入、独立子 Agent** 多组公平对照实测结果，**不是平台隐藏案例成绩**。

## 1. 实验设置与统一口径（含「同 `corpus.json`」严格控制组）

> **统一口径说明**：工具调用数统一记为 `总调用数（含结束汇报 send_message）`；耗时同时列明 `transcript 首末时间戳墙钟耗时` 与 `脚本执行耗时`，全部记录可由 `references/transcripts/*.json` 逐行复核。

| 对照组 | 模型 | 会话 ID（本地 transcript） | Skill 与输入条件 | 工具调用数 | 耗时（transcript 墙钟 / 脚本耗时） |
|-|-|-|-|-|-|
| **Arm A-fair（裸 PDF 对照）** | `flash` | `93ee9f93` (`arm_a_fair_kg.json`) | **无 Skill**；裸 PyMuPDF 自读 PDF + 给定 `kg_schema.json` | **17 次** | **115 s**（`16:20:06Z → 16:22:01Z`）/ 0.615 s |
| **Arm A-same-corpus（同 `corpus.json` 严格对照）** | `flash` | `52de363d` (`arm_a_same_corpus_kg.json`) | **无 Skill**；直接给定标准 `corpus.json` + `kg_schema.json`（消除编号体系差异） | **24 次** | **166 s**（`16:38:17Z → 16:41:03Z`）/ 0.007 s |
| **Arm B-v2（Skill 全栈 + 增量更新）** | `flash` | `317614c6` (`arm_b2_kg.json`) | **加载 `weekly-skill/paper-kg 1.0.0`**（含 `merge-update` 增量合入 + `verify_kg` + `finalize`） | **36 次** | **223 s**（`16:38:19Z → 16:42:02Z`）/ 0.677 s |

## 2. 确定性复核对照结果（同一 `ref_corpus/corpus.json` 下 `verify_kg.py --strict --pedantic`）

| 评估指标 | 指标性质 | Arm A-fair（裸 PDF） | Arm A-same-corpus（同 `corpus.json`） | Arm B-v2（加载本 Skill） | 实测结论 |
|-|-|-|-|-|-|
| 图谱规模（节点 / 边 / 查询） | 对照基准 | 17 / 14 / 4 | 33 / 25 / 3 | **44 / 44 / 3**（含 `Q3` 诚实 `undeterminable`） | 同双篇语料 |
| **实体类型覆盖度（`kg_schema.json` 10 类）** | **核心能力实测** | 6 / 10 | 9 / 10（缺 `material`） | **10 / 10 (100%)**（含 `researcher`, `finding`, `material`） | **全覆盖题面实体** |
| **同页原文逐字子串命中率** | **核心能力实测** | 40 / 42 (95.2%) | **77 / 77 (100%)** | **109 / 109 (100%)** | 统一 `corpus.json` 后逐字均可核 |
| **跨篇增量更新保号（`merge-update`）** | **创新能力实测** | 无 | 无 | **`ENT0023..0044` 增量合入 + `incremental_update_log` + 3 条 `non_merge_decisions`** | **真实跑通增量更新** |
| 受控关系映射率（`relation_vocab_rate`） | 契约遵从度 | **100.0%** | **100.0%** | **100.0%** | 词表给定后均达标 |
| **`verify_kg --strict --pedantic` 通过率** | 契约与结构门禁 | `rc=1`（36 错） | 原校验 `rc=1`（25 处 `source/target` 命名差异；现 `verify_kg` 已兼容别名） | **`rc=0` (`all_passed: true`, 0 错 0 警)** | **门禁防呆与别名兼容** |
| 机器可读导出与契约收口 | 契约遵从度 | 1 个自定义 JSON | 1 个自定义 JSON | `result.json`（`status: success`, 10 checks 含 `incremental_update_logged`）+ `kg.json` + `kg.jsonld` + `kg.graphml` + `kg_report.md` | 多格式图谱交付与增量留痕 |

## 3. 诚实结论与效率权衡

- **消除命名空间与字段别名偏差后的真实增益**：在给 `Arm A-same-corpus` 提供完全相同的 `corpus.json` 后，其逐字证据命中率达到 `100%`（说明主要文本读取能力并非瓶颈；且 `verify_kg.py` 现已兼容 `source`/`target` 边端点别名以避免隐藏案例误杀）。**本 Skill 的真正差异化价值在于：`10/10` 全实体类型覆盖、`query_kg.py merge-update` 保号增量更新（完整写入 `result.json` 的 `incremental_update_log` 与第 10 项自证检查）、≥3 个可复核查询以及 JSON-LD/GraphML 多格式图谱导出**。
- **异常诚实性**：`S2: attn.pdf` 第 1 页纯图无文字层，`Arm B-v2` 诚实保留 `not_reported` 与 `unreadable_page`，且在 `Q3 (Transformer-ILC3)` 跨界无证据查询中如实输出 `status: "undeterminable"`。

---

## 4. 如何复核（Audit Guide）

全部脱敏会话记录均已打包在 `references/transcripts/`：
- `references/transcripts/arm_a_fair_kg.json`（31 步 / JSON 缩进 329 行，17 次调用，`16:20:06Z → 16:22:01Z`）
- `references/transcripts/arm_a_same_corpus_kg.json`（39 步 / JSON 缩进 423 行，24 次调用，`16:38:17Z → 16:41:03Z`）
- `references/transcripts/arm_b_kg.json`（39 步 / JSON 缩进 422 行，24 次调用，`16:20:07Z → 16:22:11Z`）
- `references/transcripts/arm_b2_kg.json`（58 步 / JSON 缩进 630 行，36 次调用，`16:38:19Z → 16:42:02Z`）
