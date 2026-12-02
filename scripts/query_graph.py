#!/usr/bin/env python3
"""Run queries against a literature knowledge graph and record evidence.

Usage:
    python3 query_graph.py --graph graph.json --queries queries.json --out query-results.json
    python3 query_graph.py --graph graph.json --out query-results.json   # built-in 3 default queries

Query kinds (all executed against the graph JSON, never against raw text):
  neighbors   {node_label, relation?}  -- edges incident to the node, with evidence
  by_type     {type, source_id?}       -- all nodes of an entity type, optionally one paper only
  by_relation {relation, source_id?}   -- all edges of a relation type, optionally one paper's evidence only
  path        {from_label, to_label}   -- shortest path (<=3 hops) between two nodes
  evidence    {node_label}             -- the node's own source binding + incident edges
  compare     {label_a, label_b}       -- what each paper says about two candidate
                                          same-name objects (supports do-not-merge checks)

Every query result records: the subgraph (nodes + edges found), the supporting
evidence (source_id + paragraph_id + quote per edge/node), and an explicit
"unanswerable" note when the graph cannot answer the question -- a query with
no result is reported as unanswered, never filled in from general knowledge.
Edges with strength "inferred_weak" NEVER answer a query: they are excluded
from every result and listed per query as "weak_edges_excluded", so a weak
link can never silently support an answer.
Only Python standard library is used. Deterministic output (sorted ids).
"""
import argparse
import json
import re
import sys
from collections import deque

DEFAULT_QUERIES = [
    {"id": "q1", "kind": "neighbors", "question": "Which methods does the primary paper use, and what evidence supports each use?",
     "node_label": "__PRIMARY_METHODS__"},
    {"id": "q2", "kind": "by_relation", "question": "Which outperforms / contradicts relations exist, and what are their conditions and evidence?",
     "relation": "outperforms"},
    {"id": "q3", "kind": "compare", "question": "Do the two papers study the same material / sample, or different ones?",
     "label_a": "__PAPER1_MATERIAL__", "label_b": "__PAPER2_MATERIAL__"},
]


def norm(s):
    return re.sub(r"\s+", " ", str(s).strip().lower())


def find_nodes(nodes, label):
    return [n for n in nodes if norm(n.get("label", "")) == norm(label)]


def edge_view(e, by_id):
    return {
        "id": e.get("id"),
        "source": by_id.get(e.get("source"), {}).get("label", e.get("source")),
        "target": by_id.get(e.get("target"), {}).get("label", e.get("target")),
        "relation": e.get("relation"),
        "condition": e.get("condition", ""),
        "evidence": e.get("evidence", {}),
    }


def node_view(n):
    return {"id": n.get("id"), "type": n.get("type"), "label": n.get("label"),
            "source_id": n.get("source_id"), "paragraph_id": n.get("paragraph_id"),
            "quote": n.get("quote")}


def run_query(q, graph):
    nodes = graph.get("nodes", [])
    edges = graph.get("edges", [])
    by_id = {n["id"]: n for n in nodes if isinstance(n, dict) and n.get("id")}
    kind = q.get("kind")
    out = {"id": q.get("id"), "kind": kind, "question": q.get("question", ""),
           "nodes": [], "edges": [], "evidence": [], "answer": "",
           "unanswerable": "", "weak_edges_excluded": []}

    def split_weak(es):
        """Drop inferred_weak edges: they never answer a query. Returns
        (strong edges, excluded weak edge ids)."""
        strong = [e for e in es if e.get("strength") != "inferred_weak"]
        excluded = sorted(e.get("id") for e in es
                          if e.get("strength") == "inferred_weak" and e.get("id"))
        if excluded:
            out["weak_edges_excluded"] = sorted(
                set(out["weak_edges_excluded"]) | set(excluded))
        return strong

    def collect(ns, es):
        out["nodes"] = sorted((node_view(n) for n in ns), key=lambda d: d["id"] or "")
        out["edges"] = sorted((edge_view(e, by_id) for e in es), key=lambda d: d["id"] or "")
        ev = []
        for n in out["nodes"]:
            ev.append({"source_id": n["source_id"], "paragraph_id": n["paragraph_id"],
                       "quote": n["quote"], "for": n["label"]})
        for e in out["edges"]:
            ev.append({**e["evidence"], "for": f"{e['source']} -{e['relation']}-> {e['target']}"})
        out["evidence"] = ev

    if kind == "neighbors":
        hits = find_nodes(nodes, q.get("node_label", ""))
        if not hits:
            out["unanswerable"] = (f"No node labelled '{q.get('node_label')}' in the graph; "
                                   "the question cannot be answered from this graph.")
            return out
        n = hits[0]
        rel = q.get("relation")
        es = [e for e in edges if (e.get("source") == n["id"] or e.get("target") == n["id"])
              and (not rel or e.get("relation") == rel)]
        es = split_weak(es)
        ns = [by_id[e[s]] for e in es for s in ("source", "target")
              if e.get(s) in by_id] + [n]
        ns = [x for x in {x["id"]: x for x in ns if x.get("id") in by_id}.values()]
        collect(ns, es)
        out["answer"] = f"{len(es)} edge(s) incident to '{n['label']}'."
        if not es:
            out["unanswerable"] = (f"Node '{n['label']}' exists but has no incident edges; "
                                   "no relation can be reported for it.")
            if out["weak_edges_excluded"]:
                out["unanswerable"] += (f" {len(out['weak_edges_excluded'])} weak edge(s) "
                                        "were excluded and never answer a query.")
    elif kind == "by_type":
        ns = [n for n in nodes if n.get("type") == q.get("type")
              and (not q.get("source_id") or n.get("source_id") == q.get("source_id"))]
        collect(ns, [])
        out["answer"] = f"{len(ns)} node(s) of type '{q.get('type')}'" + (
            f" from '{q.get('source_id')}'." if q.get("source_id") else ".")
        if not ns:
            out["unanswerable"] = f"No nodes of type '{q.get('type')}' in the graph" + (
                f" from '{q.get('source_id')}'." if q.get("source_id") else ".")
    elif kind == "by_relation":
        es = [e for e in edges if e.get("relation") == q.get("relation")
              and (not q.get("source_id")
                   or (e.get("evidence") or {}).get("source_id") == q.get("source_id"))]
        es = split_weak(es)
        ns = [by_id[e[s]] for e in es for s in ("source", "target")
              if e.get(s) in by_id]
        ns = list({x["id"]: x for x in ns}.values())
        collect(ns, es)
        out["answer"] = f"{len(es)} edge(s) with relation '{q.get('relation')}'" + (
            f" evidenced by '{q.get('source_id')}'." if q.get("source_id") else ".")
        if not es:
            out["unanswerable"] = (f"No '{q.get('relation')}' relation in the graph"
                                   + (f" evidenced by '{q.get('source_id')}'"
                                      if q.get("source_id") else "")
                                   + "; do not infer one from co-occurrence.")
    elif kind == "path":
        a = find_nodes(nodes, q.get("from_label", ""))
        b = find_nodes(nodes, q.get("to_label", ""))
        if not a or not b:
            out["unanswerable"] = ("One or both endpoint nodes are absent from the graph "
                                   f"('{q.get('from_label')}' / '{q.get('to_label')}').")
            return out
        adj = {}
        for e in edges:
            if e.get("strength") == "inferred_weak":
                continue  # a path must not route through a weak edge
            adj.setdefault(e.get("source"), []).append(e)
            adj.setdefault(e.get("target"), []).append(e)
        prev, seen = {a[0]["id"]: None}, deque([a[0]["id"]])
        found = None
        while seen:
            cur = seen.popleft()
            if cur == b[0]["id"]:
                found = cur
                break
            for e in adj.get(cur, []):
                nxt = e.get("target") if e.get("source") == cur else e.get("source")
                if nxt and nxt not in seen:
                    seen.add(nxt)
                    prev[nxt] = (cur, e)
        if not found:
            # Was there a path using weak edges only? Report it as excluded,
            # not as a connection.
            adj_all = {}
            for e in edges:
                adj_all.setdefault(e.get("source"), []).append(e)
                adj_all.setdefault(e.get("target"), []).append(e)
            prev_w, seen_w = {a[0]["id"]: None}, deque([a[0]["id"]])
            found_w = None
            while seen_w:
                cur = seen_w.popleft()
                if cur == b[0]["id"]:
                    found_w = cur
                    break
                for e in adj_all.get(cur, []):
                    nxt = e.get("target") if e.get("source") == cur else e.get("source")
                    if nxt and nxt not in seen_w:
                        seen_w.add(nxt)
                        prev_w[nxt] = (cur, e)
            if found_w is not None:
                weak_on_path, cur = [], found_w
                while prev_w[cur] is not None:
                    p, e = prev_w[cur]
                    if e.get("strength") == "inferred_weak" and e.get("id"):
                        weak_on_path.append(e["id"])
                    cur = p
                out["weak_edges_excluded"] = sorted(set(weak_on_path))
                out["unanswerable"] = (f"No path using evidenced edges between "
                                       f"'{a[0]['label']}' and '{b[0]['label']}'; the "
                                       "only connection uses weak (inferred_weak) edges "
                                       f"{sorted(set(weak_on_path))}, which never answer "
                                       "a query.")
                return out
            out["unanswerable"] = (f"No path (<= any length, searched whole graph) between "
                                   f"'{a[0]['label']}' and '{b[0]['label']}'; the graph "
                                   "does not connect them.")
            return out
        path_edges, cur = [], found
        while prev[cur] is not None:
            p, e = prev[cur]
            path_edges.append(e)
            cur = p
        path_edges.reverse()
        path_edges = split_weak(path_edges)
        ns = [by_id[e[s]] for e in path_edges for s in ("source", "target") if e.get(s) in by_id]
        ns = list({x["id"]: x for x in ns}.values())
        collect(ns, path_edges)
        out["answer"] = f"Path of {len(path_edges)} edge(s)."
    elif kind == "evidence":
        hits = find_nodes(nodes, q.get("node_label", ""))
        if not hits:
            out["unanswerable"] = f"No node labelled '{q.get('node_label')}'."
            return out
        collect(hits, [])
        out["answer"] = f"Source binding for '{hits[0]['label']}'."
    elif kind == "compare":
        a = find_nodes(nodes, q.get("label_a", ""))
        b = find_nodes(nodes, q.get("label_b", ""))
        if not a or not b:
            out["unanswerable"] = ("Cannot compare: one or both labels are absent from "
                                   f"the graph ('{q.get('label_a')}' / '{q.get('label_b')}').")
            return out
        na, nb = a[0], b[0]
        same_node = na["id"] == nb["id"]
        collect([na, nb] if not same_node else [na], [])
        if same_node:
            out["answer"] = (f"'{na['label']}' is a single merged node (see merge_log for "
                             "the basis); the two papers' mentions were judged the same object.")
        else:
            dnm = [d for d in graph.get("do_not_merge", [])
                   if {norm(d.get("label_a", "")), norm(d.get("label_b", ""))}
                   == {norm(na["label"]), norm(nb["label"])}]
            if dnm:
                out["answer"] = ("Different objects: kept as separate nodes. Reason: "
                                 + dnm[0].get("reason", "recorded in do_not_merge."))
            else:
                out["answer"] = ("Separate nodes with no recorded merge or do-not-merge "
                                 "decision; treat as different objects until a merge basis "
                                 "is recorded.")
    else:
        out["unanswerable"] = f"Unknown query kind '{kind}'."
    return out


def main():
    ap = argparse.ArgumentParser(description="Run queries against a knowledge graph.")
    ap.add_argument("--graph", required=True)
    ap.add_argument("--queries", default=None)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    try:
        with open(args.graph, encoding="utf-8") as f:
            graph = json.load(f)
    except (OSError, json.JSONDecodeError) as e:
        print(f"ERROR: cannot read graph JSON: {e}", file=sys.stderr)
        return 2
    queries = None
    if args.queries:
        try:
            with open(args.queries, encoding="utf-8") as f:
                queries = json.load(f)
        except (OSError, json.JSONDecodeError) as e:
            print(f"ERROR: cannot read queries JSON: {e}", file=sys.stderr)
            return 2
    if not queries:
        queries = DEFAULT_QUERIES
        print("NOTE: no --queries file given; running the 3 built-in default queries. "
              "Defaults use placeholder labels (__PRIMARY_METHODS__ etc.) and will "
              "report unanswerable unless the graph contains those labels; "
              "supply a real queries.json for case queries.", file=sys.stderr)
    results = [run_query(q, graph) for q in queries]
    answered = sum(1 for r in results if not r["unanswerable"])
    weak_excluded = sorted({eid for r in results
                            for eid in r.get("weak_edges_excluded", [])})
    doc = {"graph": args.graph, "queries_run": len(results),
           "answered": answered, "unanswered": len(results) - answered,
           "weak_edges_excluded": weak_excluded,
           "results": results}
    with open(args.out, "w", encoding="utf-8") as f:
        f.write(json.dumps(doc, ensure_ascii=False, indent=2) + "\n")
    print(f"Ran {len(results)} queries: {answered} answered, "
          f"{len(results) - answered} unanswered (see {args.out})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
