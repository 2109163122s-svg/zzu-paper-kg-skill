# 字段字典（Field Dictionary）

## 1. 节点（`nodes[]`）
| 字段 | 类型 | 说明 |
|-|-|-|
| `node_id` | string | 稳定节点编号（`ENT0001..`，增量更新时保留既有编号） |
| `canonical_name` | string | 实体标准名称（须真实出现于原文） |
| `aliases` | list[string] | 原文出现的缩写、大小写或全称别名 |
| `type` | string | 受控实体类型：`researcher` / `material` / `method` / `task` / `metric` / `dataset` / `finding` / `organism` / `gene_or_protein` / `disease_or_condition` |
| `evidence` | list[object] | 证据列表，每条含 `source_id`、`paragraph_id`、`page`（无物理 PDF 时必须为 `null`）、`quote`（原文逐字短引） |

## 2. 边（`edges[]`）
| 字段 | 类型 | 说明 |
|-|-|-|
| `edge_id` | string | 稳定边编号（`REL0001..`） |
| `source_node` / `target_node` | string | 指向 `nodes[].node_id` |
| `relation` | string | 受控关系类型（见 `references/kg_schema.json`） |
| `conditions` | string | 适用条件（数据集、样本量、实验模型等） |
| `evidence_strength` | string | `direct` / `indirect` / `comparative` |
| `evidence` | list[object] | 原文证据列表（含 `source_id`、`paragraph_id`、`page`、`quote`） |

## 3. 对齐、拒绝合并与查询（`merge_log` / `non_merge_decisions` / `queries`）
- `merge_log[]`：`{kept_node_id, merged_label, basis}`
- `non_merge_decisions[]`：`{candidate_label, sources, reason}`
- `queries[]`：`{query_id, question, status, matched_node_ids, matched_edge_ids, answer_summary, evidence}`
