# 最小调用示例（Minimal Example — 仅作接口演示，非正式案例结果）

```bash
# 1. 探测输入目录并初始化结果骨架
python3 scripts/ingest_corpus.py inspect --input-dir /input --out /app/work/case_brief.json
python3 scripts/make_result.py init --case /input/case.json --out /app/output/result.json

# 2. 解析多篇语料（例如 corpus-manifest.json + primary-material.json + secondary-material.json）
python3 scripts/ingest_corpus.py parse /input/primary-material.json /input/secondary-material.json --out /app/work/corpus

# 3. 执行至少 3 个真实子图查询
python3 scripts/query_kg.py query /app/work/kg_raw.json --entity "circKcnt2" --hops 1 --query-id Q1

# 4. 确定性门禁校验
python3 scripts/verify_kg.py /app/work/corpus/corpus.json /app/work/kg_raw.json --out /app/work/qa_report.json --strict

# 5. 装配全契约 result.json 及 kg.json / kg.jsonld / kg.graphml / kg_report.md
python3 scripts/make_result.py finalize --case /input/case.json --corpus /app/work/corpus/corpus.json --kg /app/work/kg_raw.json --qa /app/work/qa_report.json --out /app/output/result.json
python3 scripts/make_result.py validate --case /input/case.json --result /app/output/result.json
```
