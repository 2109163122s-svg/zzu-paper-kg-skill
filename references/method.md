# 方法论与设计边界（Method）

1. **分篇元数据隔离**：`ingest_corpus.py` 为每篇材料生成独立的 `source_id`、`provenance`（`title` / `authors` / `year` / `doi` / `source_sha256_16`）与 `has_pdf_pages` 标志，严禁将第一篇 DOI 套用到第二篇，也严禁把 JATS `paragraph_id` 伪造成物理 `page: 1`。
2. **两级跨篇实体消歧**：
   - 对专有方法、基因、数据集等专有名词，通过规范化别名匹配合并并写入 `merge_log[]`；
   - 对 `method`、`model`、`mice`、`dataset`、`accuracy` 等通用术语，明确禁止跨篇无条件合并，强制写入 `non_merge_decisions[]`，保留各篇独立实验条件与数值。
3. **确定性证据回查与防误杀**：`verify_kg.py` 在校验逐字引文时统一归一化 Unicode 减号/破折号（`−`/`–`/`—`）、智能引号及 `^上标^` 标记，同时严格拦截篡改数字（`number_unsupported`）、悬空边（`dangling_edge`）、伪造页码（`fabricated_pdf_page`）和通用词误合并（`generic_term_overmerge`）。
4. **可查询与保号增量更新**：`query_kg.py` 支持 1-hop/2-hop 子图查询与保号增量更新（`merge-update`），自动检测相反关系冲突（如 `increases` vs `decreases`）并双边保留。
