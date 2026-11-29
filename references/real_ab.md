# 真实同模型公平 A/B 对照实测报告（跨学科双篇文献知识图谱）

> **声明**：本报告记录在本地对两篇公开论文——`S1: paper.pdf`（*Nat Commun* 2020 `circKcnt2`，生物医学，14 页）与 `S2: attn.pdf`（AI/CS，15 页，含第 1 页纯图扫描页）——进行的**同模型（`flash`）、同输入、双独立子 Agent** 公平对照实测结果，**不是平台隐藏案例成绩**。

## 1. 实验设置与统一口径

> **统一口径说明**：工具调用数统一记为 `总调用数（含结束汇报 send_message）`；耗时同时列明 `transcript 首末时间戳墙钟耗时` 与 `脚本执行耗时`，全部记录可由 `references/transcripts/*.json` 逐行复核。

| 对照组 | 模型 | 会话 ID（本地 transcript） | Skill 与 Schema 条件 | 工具调用数 | 耗时（transcript 墙钟 / 脚本耗时） |
|-|-|-|-|-|-|
| **Arm A-fair（公平控制组）** | `flash` | `93ee9f93` (`arm_a_fair_kg.json`) | **无 Skill**（禁用 `SKILL.md` 与脚本）；**给定 `kg_schema.json` 与目标输出 Schema** | **17 次** | **115 s**（`16:20:06Z → 16:22:01Z`）/ PyMuPDF 0.615 s |
| **Arm B（Skill 实验组）** | `flash` | `99ee6e0e` (`arm_b_kg.json`) | **加载 `weekly-skill/paper-kg 1.0.0`**（完整工作流与确定性脚本） | **24 次** | **124 s**（`16:20:07Z → 16:22:11Z`）/ 脚本总计 2.44 s |

## 2. 确定性复核对照结果（同一 `ref_corpus/corpus.json` 下 `verify_kg.py --strict --pedantic`）

| 评估指标 | 指标性质 | Arm A-fair（同词表+同 Schema） | Arm B（加载本 Skill） | 实测增益与原因 |
|-|-|-|-|-|
| 图谱规模（节点 / 边 / 查询） | 对照基准 | 17 节点 / 14 边 / 4 查询 | 16 节点 / 14 边 / 3 查询 | 同规模双篇抽取 |
| **同页原文逐字子串命中率** | **核心能力实测** | 40 / 42 (**95.2%**) | **30 / 30 (100.0%)** | **+4.8 pp**（杜绝跨行/格式失配） |
| **跨篇对齐日志（`merge_log`）** | **核心能力实测** | 0 条 | **2 条** | Skill 显式记录跨篇合并依据 |
| 受控关系映射率（`relation_vocab_rate`） | 契约遵从度（词表给定） | **100.0%** | **100.0%** | 给定 `kg_schema.json` 后双方均达标 |
| 通用词拒绝合并（`non_merge_decisions`） | 契约遵从度 | 3 条 | 3 条（含 `model`, `accuracy`, `circKcnt2 vs Kcnt2`） | 均避免通用词误合并 |
| 物理块锚点与可回查通过率（`evidence_pass_rate`） | 契约遵从度（需 `corpus.json` 锚点体系） | 6 / 42 (14.29%)（36 处编号错位） | **30 / 30 (100.0%)**（0 错误） | 差异主要来自 A-fair 裸 PyMuPDF 自建 `pN-bM` 与标准清洗块编号体系不同 |
| `verify_kg --strict --pedantic` 通过率 | 综合确定性门禁 | `rc=1`（36 处锚点错位） | **`rc=0` (`all_passed: true`, 0 错 0 警)** | 确定性门禁一次通过 |
| 机器可读导出与契约收口 | 契约遵从度 | 1 个自定义 JSON | `result.json`（`status: success`, 9 checks）+ `kg.json` + `kg.jsonld` + `kg.graphml` + `kg_report.md` | 多格式图谱交付与自证 |

## 3. 成本与效率权衡

- **公平对照发现**：仅多花 `9 s` 墙钟耗时（`124 s` vs `115 s`）与 `7` 次工具调用，Skill 即将同页原文逐字子串命中率从 `95.2%` 提升至 **`100.0%`**、`merge_log` 从 `0` 条提升至 **`2` 条**，并一次性通过全套 9 项自证检查与 `kg.jsonld`/`kg.graphml` 标准图谱导出。
- **异常诚实性**：`S2: attn.pdf` 第 1 页纯图无文字层，`Arm B` 自动检出 `unreadable_page` 并在 `result.json` 保留 `not_reported` 与 `uncertainty[]`，未编造 `title`/`doi`/`authors`。

---

## 4. 如何复核（Audit Guide）

全部会话记录已脱敏并打包于 `references/transcripts/`：
- `references/transcripts/arm_a_fair_kg.json`（31 步 / JSON 缩进 329 行，17 次工具调用，`16:20:06Z → 16:22:01Z`）
- `references/transcripts/arm_b_kg.json`（39 步 / JSON 缩进 422 行，24 次工具调用，`16:20:07Z → 16:22:11Z`）
