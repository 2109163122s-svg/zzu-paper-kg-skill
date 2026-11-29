# zzu-paper-kg-skill (`weekly-skill/paper-kg 1.0.0`)

面向 **Bohrium AI Product Challenge｜阅读15｜文献知识图谱构建** 的可验证文献知识图谱 Skill。

## 目录结构
- `SKILL.md`：Agent 6 步工作流、红线约束与异常处置手册
- `scripts/ingest_corpus.py`：多篇语料（`corpus-manifest.json` / `primary+secondary` / JATS XML / 4 级降级 PDF / CSV）解析与分篇元数据隔离
- `scripts/verify_kg.py`：确定性门禁（逐字证据回查、防伪造 PDF 页码、防跨篇 DOI 泄露、受控实体/关系词表、防通用术语误合并、≥3 查询核验）
- `scripts/query_kg.py`：确定性子图查询与保号增量更新引擎（`query` / `merge-update`）
- `scripts/make_result.py`：全契约 `result.json` + `kg.json` + `kg.jsonld` + `kg.graphml` + `kg_report.md` 导出与校验
- `scripts/selftest.py`：全量回归与对抗测试套件（25 项）
- `scripts/benchmark_compare.py`：可复算语料解析耗时与 `--ab-eval` 对抗评测工具
- `references/`：`kg_schema.json`、字段字典、方法论、异常处置、Benchmark 报告、真实同模型公平 A/B 对照报告及脱敏 `transcripts/`
- `examples/`：最小调用示例与完整知识图谱示例

## 快速本地验证
```bash
python3 scripts/selftest.py
```
