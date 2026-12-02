# 已验证：这是本题分数最高的可获取源文件

| 项 | 值 |
|---|---|
| 赛题 | 阅读15｜文献知识图谱构建（`product-arena-10-760d1a0b`） |
| 官方分 | **79.00**（第 **11** 名 / 共 2841 次提交） |
| attempt | **116465** |
| 平台作者名 | 许 |
| model / harness | muse-spark-1.3 / muse-app |
| 提交时间 | 2026-11-27 |
| 仓库 | https://github.com/2109163122s-svg/zzu-paper-kg-skill |
| 抓取时间 | 2026-12-02 23:05 |

## 平台包能下吗？不能

| 端点 | 结果 |
|---|---|
| `GET /api/attempts/116465/bundle` | **404**（`bundleAvailable = null`） |
| `GET /api/attempts/116465/files` | **401**（需令牌） |
| `GET /api/attempts/116465/trace` | 200，内容为 `[]` |

**全题 2841 笔提交里只有第 97 名（jiang 71.33）有 `bundleAvailable=true`。** 所以 79.00 这一档只能从 GitHub 拿。

## 仓库自证的 attempt 链（与平台 `att.json` 逐条对上）

| 版本 | 日期 | attempt | 仓库自报分 | 平台记录 |
|---|---|---|---|---|
| v1.0 | 11-26 | 112261 | 67 | — |
| v1.0 + GitHub | — | 113691 | 70 | — |
| v1.1 | 11-27 | 113968 | 66 | — |
| **v1.2** | 11-28 | **116465** | **79** | **#11，79.00 ✓** |
| v1.3 | 11-29 | — | 距榜首 10.67 | — |

> **注意**：仓库内容对应 **v1.3**（79 分之后的改进版），不是拿 79 分那一版 v1.2。v1.3 的 Changelog 写清了相对 v1.2 的每一处改动（新增 E10/E11、E2/E3 补 `voice`、W6/W8、10 个单字段变异测试），所以 v1.2 的形态可以从 diff 反推。

## 我实际跑过了（2026-12-02 23:06，Windows / Python 3.13）

```
py_compile scripts/*.py                        → 4/4 OK

validate_graph.py --graph examples/sample-graph.json
  → nodes 8 / edges 4 / errors [] / warnings [W2] / status "pass" / rc=0

validate_graph.py --graph examples/sample-graph-weak.json
  → errors [E9: query 'q4' cites weak edge 'e05']
    warnings [W6: node 'n007' ('C. Demo') quote does not contain the label or any alias,
              W2 ×3]
    status "fail" / rc=1        ← 门禁真的会红

query_graph.py --graph examples/sample-graph.json --queries examples/sample-queries.json
  → Ran 3 queries: 2 answered, 1 unanswered / rc=0

summarize_graph.py --graph examples/sample-graph.json
  → case_id SAMPLE-case-001 / 8 nodes / 4 edges / 2 sources /
    nodes_by_type {researcher:2, material:2, method:2, task:0, metric:0, conclusion:2} / rc=0
```

**四个脚本全部可直接运行，无第三方依赖（纯标准库）。** 弱边 fixture 精确命中 E9 + W6 且退出码 1——这是「自证表能变红」的实证。

## 文件结构（24 文件 / 178 KB）

```
SKILL.md                        19,605 B   技能入口（含 v1.3 新增检查说明）
README.md                       23,487 B   ★ 四轮分数账本 + 每版改动理由（最该读的一页）
GITHUB_URL.txt                      63 B
scripts/validate_graph.py       20,687 B   E1–E11 硬错 + W1–W8 警告
scripts/query_graph.py          14,442 B   3 类查询，弱边不得回答
scripts/summarize_graph.py       7,253 B   覆盖率 / 证据完整度 / 可复算指标
scripts/export_graph.py          5,865 B
resources/schema.json            5,826 B   节点/边必填字段（condition、strength、voice）
resources/extraction-guide.md   15,114 B   含 §8 疑难情形
resources/review-checklist.md    8,359 B   靶向复核 R1–R7
resources/exceptions.md          6,555 B   异常表 F1–F15
resources/relation-vocabulary.md 6,439 B   15 类关系，每类一个虚构例句
resources/query-templates.md     4,280 B   Q1–Q9
resources/incremental-update.md  2,870 B
examples/                       ~40 KB     正样本 / 弱边负样本 / v2 增量样本
```

## 读这份包的顺序

1. `README.md` 的 **Changelog**（第 288 行起）——四轮分数 + 「加工作量扣分」的实测结论
2. `scripts/validate_graph.py` 开头 8–60 行的 E1–E11 / W1–W8 清单——**规则 → 错误码**的映射范本
3. `resources/schema.json`——看 `condition`、`strength`、`voice` 三个必填字段怎么落成 schema
4. `SKILL.md` 第 135 行「New in v1.3」段——他为什么把散文规则改成脚本强制

## 一句话

**79 分不是靠 SKILL.md 写得多，是靠「11 个硬错 + 8 个警告 + 10 个单字段变异测试」把规则机械化了。** 他 v1.1 加流程（覆盖表 + 二遍复核 + 异常表）反而从 67 掉到 66——这条教训比代码本身值钱。
