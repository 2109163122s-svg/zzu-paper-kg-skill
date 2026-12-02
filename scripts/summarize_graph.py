#!/usr/bin/env python3
"""Summarise a literature knowledge graph into verifiable quality metrics.

Usage:
    python3 summarize_graph.py --graph graph.json [--out metrics.json]

Produces a deterministic metrics report that the executing agent copies
into result.json ("metrics") and that a reviewer can recompute from
graph.json alone -- this is the Skill's gain/coverage evidence: counts per
paper, per entity type and per relation, evidence-strength distribution,
evidence completeness, merge / do-not-merge / comparison verdicts, and
query outcomes. It also reports the two new v1.3 evidence checks
mechanically: nodes whose quote does not contain their label/alias
(validator W6) and edges missing condition/strength (validator E10).
It measures the graph, it never judges the papers.

Only Python standard library is used. Exit code 0 on success, 2 on
unreadable input.
"""
import argparse
import json
import re
import sys
from collections import Counter

ENTITY_TYPES = ["researcher", "material", "method", "task", "metric", "conclusion"]

# Same normaliser as validate_graph.py W6: keep the two in sync.
W6_STOPWORDS = {"a", "an", "the", "of", "on", "in", "for", "to", "and",
                "with", "by", "from", "at", "as", "is", "are", "was", "were"}


def quote_tokens(s):
    toks = []
    for t in re.sub(r"[^a-z0-9]+", " ", str(s).lower()).split():
        if t in W6_STOPWORDS:
            continue
        if len(t) > 3 and t.endswith("s") and not t.endswith("ss"):
            t = t[:-1]
        toks.append(t)
    return set(toks)


def label_in_quote(label, aliases, quote):
    qt = quote_tokens(quote)
    for cand in [label] + list(aliases or []):
        lt = quote_tokens(cand)
        if lt and lt <= qt:
            return True
    return False


def main():
    ap = argparse.ArgumentParser(description="Summarise a knowledge graph into metrics.")
    ap.add_argument("--graph", required=True)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()
    try:
        with open(args.graph, encoding="utf-8") as f:
            g = json.load(f)
    except (OSError, json.JSONDecodeError) as e:
        print(f"ERROR: cannot read graph JSON: {e}", file=sys.stderr)
        return 2

    nodes = g.get("nodes", []) if isinstance(g.get("nodes"), list) else []
    edges = g.get("edges", []) if isinstance(g.get("edges"), list) else []
    queries = g.get("queries", []) if isinstance(g.get("queries"), list) else []
    comparisons = g.get("comparisons", []) if isinstance(g.get("comparisons"), list) else []
    sources = sorted({n.get("source_id", "") for n in nodes if isinstance(n, dict)})

    by_type = Counter(n.get("type") for n in nodes if isinstance(n, dict))
    by_source = Counter(n.get("source_id") for n in nodes if isinstance(n, dict))
    by_relation = Counter(e.get("relation") for e in edges if isinstance(e, dict))
    by_strength = Counter(e.get("strength", "missing") for e in edges if isinstance(e, dict))
    edge_sources = Counter(
        (e.get("evidence") or {}).get("source_id") for e in edges if isinstance(e, dict))

    # Per-paper type coverage: which of the six entity types each paper has.
    coverage = {}
    for s in sources:
        present = sorted({n.get("type") for n in nodes
                          if isinstance(n, dict) and n.get("source_id") == s})
        coverage[s] = {"types_present": present,
                       "types_absent": [t for t in ENTITY_TYPES if t not in present],
                       "nodes": by_source.get(s, 0),
                       "edges_with_evidence_from_paper": edge_sources.get(s, 0)}

    node_ids = {n.get("id") for n in nodes if isinstance(n, dict)}
    linked = set()
    for e in edges:
        if isinstance(e, dict):
            linked.add(e.get("source"))
            linked.add(e.get("target"))
    orphan_nodes = sorted(nid for nid in node_ids if nid and nid not in linked)

    # Evidence completeness: nodes/edges carrying all three binding fields.
    def bound(item, ev=None):
        ev = ev if ev is not None else item
        return bool(ev.get("source_id") and ev.get("paragraph_id") and ev.get("quote"))

    nodes_bound = sum(1 for n in nodes if isinstance(n, dict) and bound(n))
    edges_bound = sum(1 for e in edges
                      if isinstance(e, dict) and bound(e, e.get("evidence") or {}))
    edges_conditioned = sum(1 for e in edges
                            if isinstance(e, dict) and e.get("condition"))
    edges_missing_condition = sorted(e.get("id") for e in edges
                                     if isinstance(e, dict) and "condition" not in e)
    edges_missing_strength = sorted(e.get("id") for e in edges
                                    if isinstance(e, dict) and "strength" not in e)
    # v1.3: nodes whose quote does not contain their label/alias (W6).
    quote_label_mismatch = sorted(n.get("id") for n in nodes
                                  if isinstance(n, dict) and n.get("label")
                                  and n.get("quote")
                                  and not label_in_quote(n["label"],
                                                         n.get("aliases"),
                                                         n["quote"]))
    weak_edges = [e.get("id") for e in edges
                  if isinstance(e, dict) and e.get("strength") == "inferred_weak"]

    verdicts = Counter(c.get("verdict") for c in comparisons if isinstance(c, dict))
    answered = sum(1 for q in queries if isinstance(q, dict) and not q.get("unanswerable"))
    unanswered = sum(1 for q in queries if isinstance(q, dict) and q.get("unanswerable"))

    metrics = {
        "graph": args.graph,
        "case_id": g.get("case_id", ""),
        "nodes": len(nodes),
        "edges": len(edges),
        "sources": sources,
        "nodes_by_type": {t: by_type.get(t, 0) for t in ENTITY_TYPES},
        "nodes_by_source": dict(sorted(by_source.items())),
        "edges_by_relation": dict(sorted(by_relation.items())),
        "edges_by_strength": dict(sorted(by_strength.items())),
        "coverage_by_source": coverage,
        "evidence_bound_nodes": f"{nodes_bound}/{len(nodes)}",
        "evidence_bound_edges": f"{edges_bound}/{len(edges)}",
        "edges_with_condition": f"{edges_conditioned}/{len(edges)}",
        "edges_missing_condition": edges_missing_condition,
        "edges_missing_strength": edges_missing_strength,
        "nodes_quote_label_mismatch": quote_label_mismatch,
        "weak_edges_never_answer_queries": weak_edges,
        "orphan_nodes_no_incident_edge": orphan_nodes,
        "merge_log_entries": len(g.get("merge_log", [])),
        "do_not_merge_entries": len(g.get("do_not_merge", [])),
        "comparisons": {"total": len(comparisons),
                        "by_verdict": dict(sorted(verdicts.items()))},
        "queries": {"total": len(queries), "answered": answered,
                    "unanswered": unanswered},
        "unreported_entries": len(g.get("unreported", [])),
    }
    text = json.dumps(metrics, ensure_ascii=False, indent=2)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(text + "\n")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
