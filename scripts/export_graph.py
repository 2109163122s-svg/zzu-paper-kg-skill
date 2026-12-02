#!/usr/bin/env python3
"""Export a literature knowledge graph to human-readable files.

Usage:
    python3 export_graph.py --graph graph.json --out-dir out/
Produces in out-dir: graph.md (readable tables + merge/conflict logs),
graph.dot (Graphviz DOT, render with `dot -Tpng graph.dot -o graph.png`
if Graphviz is installed; if not, graph.md is the readable export),
edges.csv (one row per edge with evidence).
Only Python standard library is used. Deterministic output (sorted ids).
"""
import argparse
import csv
import json
import sys


def main():
    ap = argparse.ArgumentParser(description="Export a knowledge graph to readable files.")
    ap.add_argument("--graph", required=True)
    ap.add_argument("--out-dir", required=True)
    args = ap.parse_args()
    try:
        with open(args.graph, encoding="utf-8") as f:
            g = json.load(f)
    except (OSError, json.JSONDecodeError) as e:
        print(f"ERROR: cannot read graph JSON: {e}", file=sys.stderr)
        return 2
    import os
    os.makedirs(args.out_dir, exist_ok=True)
    nodes = sorted(g.get("nodes", []), key=lambda n: n.get("id", ""))
    edges = sorted(g.get("edges", []), key=lambda e: e.get("id", ""))
    by_id = {n["id"]: n for n in nodes if n.get("id")}
    lines = ["# Literature Knowledge Graph (readable export)", "",
             f"Nodes: {len(nodes)} | Edges: {len(edges)} | "
             f"Merge-log entries: {len(g.get('merge_log', []))} | "
             f"Do-not-merge entries: {len(g.get('do_not_merge', []))}", "",
             "Source papers: " + ", ".join(sorted({n.get('source_id', '') for n in nodes})),
             "", "## Nodes", "",
             "| id | type | label | source | paragraph | quote |",
             "|---|---|---|---|---|---|"]
    for n in nodes:
        lines.append(f"| {n.get('id','')} | {n.get('type','')} | {n.get('label','')} | "
                     f"{n.get('source_id','')} | {n.get('paragraph_id','')} | "
                     f"{str(n.get('quote','')).replace('|','/')} |")
    lines += ["", "## Edges", "",
              "| id | source | relation | target | condition | evidence (source / paragraph) | quote |",
              "|---|---|---|---|---|---|---|"]
    for e in edges:
        ev = e.get("evidence", {}) if isinstance(e.get("evidence"), dict) else {}
        lines.append(f"| {e.get('id','')} | {by_id.get(e.get('source'),{}).get('label', e.get('source',''))} | "
                     f"{e.get('relation','')} | {by_id.get(e.get('target'),{}).get('label', e.get('target',''))} | "
                     f"{e.get('condition','')} | {ev.get('source_id','')} / {ev.get('paragraph_id','')} | "
                     f"{str(ev.get('quote','')).replace('|','/')} |")
    lines += ["", "## Merge log (aliases judged the SAME object)", ""]
    for m in g.get("merge_log", []):
        lines.append(f"- {m.get('canonical_label','')} <- {', '.join(m.get('aliases',[]))} "
                     f"| basis: {m.get('basis','')} | evidence: "
                     f"{m.get('source_id','')}/{m.get('paragraph_id','')}")
    if not g.get("merge_log"):
        lines.append("- (none)")
    lines += ["", "## Do-not-merge / conflicts (same name, DIFFERENT objects, or conflicting claims)", ""]
    for d in g.get("do_not_merge", []):
        lines.append(f"- {d.get('label_a','')} vs {d.get('label_b','')} | reason: {d.get('reason','')}")
    if not g.get("do_not_merge"):
        lines.append("- (none)")
    lines += ["", "## Unreported / unanswerable (recorded, not invented)", ""]
    for u in g.get("unreported", []):
        lines.append(f"- {u}")
    if not g.get("unreported"):
        lines.append("- (none recorded)")
    lines += ["", "## Cross-paper comparisons (same metric, both values, explicit verdict)", ""]
    for c in g.get("comparisons", []):
        lines.append(f"- {c.get('metric','')} | A: {c.get('value_a','')} "
                     f"({c.get('source_a','')}) | B: {c.get('value_b','')} "
                     f"({c.get('source_b','')}) | verdict: {c.get('verdict','')} | "
                     f"reason: {c.get('reason','')}")
    if not g.get("comparisons"):
        lines.append("- (none recorded)")
    lines += ["", "_Positions are organiser JATS paragraph ids, not PDF page numbers. "
              "No PDF page numbers exist in this package._", ""]
    with open(f"{args.out_dir}/graph.md", "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    dot = ["digraph knowledge_graph {", '  rankdir=LR; node [shape=box, fontsize=10];']
    for n in nodes:
        label = f"{n.get('label','')} ({n.get('type','')})".replace('"', "'")
        dot.append(f'  "{n.get("id","")}" [label="{label}"];')
    for e in edges:
        dot.append(f'  "{e.get("source","")}" -> "{e.get("target","")}" '
                   f'[label="{e.get("relation","")}"];')
    dot.append("}")
    with open(f"{args.out_dir}/graph.dot", "w", encoding="utf-8") as f:
        f.write("\n".join(dot) + "\n")
    with open(f"{args.out_dir}/edges.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["edge_id", "source_label", "relation", "target_label", "condition",
                    "evidence_source_id", "evidence_paragraph_id", "evidence_quote"])
        for e in edges:
            ev = e.get("evidence", {}) if isinstance(e.get("evidence"), dict) else {}
            w.writerow([e.get("id", ""), by_id.get(e.get("source"), {}).get("label", ""),
                        e.get("relation", ""), by_id.get(e.get("target"), {}).get("label", ""),
                        e.get("condition", ""), ev.get("source_id", ""),
                        ev.get("paragraph_id", ""), ev.get("quote", "")])
    print(f"Exported {len(nodes)} nodes, {len(edges)} edges to {args.out_dir}/ "
          "(graph.md, graph.dot, edges.csv)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
