# 异常处置手册（Failure Modes）

| 异常类型 | 触发条件 | 处置方式 | 状态输出 |
|-|-|-|-|
| 加密 PDF | `ingest_corpus.py parse` 退出码 `2` | 不尝试破解，直接调用 `make_result.py finalize --answers '{"status":"refused","status_reason":"..."}'` | `status: "refused"`, `case_status: "blocked"` |
| 纯图无文字层 | `ingest_corpus.py parse` 退出码 `4`（或部分页 `unreadable_page`） | 全篇无字直接返回 `undeterminable`；部分页缺字则跳过纯图页并写入 `uncertainty[]` | `status: "undeterminable"` 或 `partial` |
| 伪造 PDF 页码 | `has_pdf_pages=false` 时出现非空 `page` | `verify_kg.py` 硬拦截 `fabricated_pdf_page`，改为 `page: null` + `paragraph_id` | 修正后重跑 `verify_kg.py` |
| 通用词跨篇误合并 | 通用词跨 `source_id` 合并 | `verify_kg.py` 硬拦截 `generic_term_overmerge`，拆分为分篇独立节点并写入 `non_merge_decisions[]` | 修正后重跑 `verify_kg.py` |
| 查询无结果 | 图谱无对应实体或关系 | `query_kg.py` 返回 `status: "undeterminable"`，诚实声明无法确定 | 如实保留在 `queries[]` |
