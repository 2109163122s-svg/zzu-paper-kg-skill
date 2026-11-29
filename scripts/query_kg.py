#!/usr/bin/env python3
"""Deterministic Knowledge Graph query & incremental update engine.

Subcommands:
- query: Execute subgraph/entity/relation queries against kg.json with full source+paragraph evidence.
- merge-update: Incrementally merge an incoming KG into a base KG while preserving existing node/edge IDs,
  blocking generic-term overmerges, logging merge_log / non_merge_decisions, and flagging conflicts.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SCHEMA_PATH = os.path.join(os.path.dirname(SCRIPT_DIR), "references", "kg_schema.json")


def norm_key(s: str) -> str:
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "", (s or "").lower())


def load_generics() -> set[str]:
    sc = json.load(open(SCHEMA_PATH, encoding="utf-8"))
    return {g.lower() for g in sc.get("generic_non_merge_terms", [])}


def cmd_query(kg_path: str, entity: str | None, relation: str | None, hops: int, query_id: str, question: str | None):
    kg = json.load(open(kg_path, encoding="utf-8"))
    nodes = kg.get("nodes", [])
    edges = kg.get("edges", [])
    node_map = {n["node_id"]: n for n in nodes}

    matched_nids = set()
    if entity:
        ek = norm_key(entity)
        for n in nodes:
            cands = [n.get("node_id", ""), n.get("canonical_name", "")] + list(n.get("aliases") or [])
            if any(ek and (ek == norm_key(c) or ek in norm_key(c)) for c in cands):
                matched_nids.add(n["node_id"])

    frontier = set(matched_nids)
    matched_eids = []
    for _ in range(max(1, hops)):
        next_frontier = set()
        for e in edges:
            if relation and (e.get("relation") or "").lower() != relation.lower():
                continue
            if not entity or e["source_node"] in frontier or e["target_node"] in frontier:
                if e["edge_id"] not in matched_eids:
                    matched_eids.append(e["edge_id"])
                next_frontier.update([e["source_node"], e["target_node"]])
        frontier.update(next_frontier)
        matched_nids.update(next_frontier)

    matched_edges = [e for e in edges if e["edge_id"] in set(matched_eids)]
    ev_list = []
    for e in matched_edges:
        for ev in e.get("evidence") or []:
            ev_list.append({"edge_id": e["edge_id"], **ev})

    res = {
        "query_id": query_id,
        "question": question or f"Subgraph query entity={entity or '*'}, relation={relation or '*'}, hops={hops}",
        "status": "answered" if matched_edges or (entity and matched_nids) else "undeterminable",
        "matched_node_ids": sorted(matched_nids),
        "matched_edge_ids": matched_eids,
        "answer_summary": (
            f"Found {len(matched_nids)} node(s) and {len(matched_edges)} edge(s) across sources."
            if matched_edges or matched_nids
            else "No grounded node or edge found in graph for this query."
        ),
        "evidence": ev_list,
    }
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


def cmd_merge_update(base_path: str, inc_path: str, out_path: str):
    base = json.load(open(base_path, encoding="utf-8"))
    inc = json.load(open(inc_path, encoding="utf-8"))
    generics = load_generics()

    nodes = [dict(n) for n in base.get("nodes", [])]
    edges = [dict(e) for e in base.get("edges", [])]
    merge_log = list(base.get("merge_log") or [])
    non_merge = list(base.get("non_merge_decisions") or [])
    conflicts = list(base.get("conflicts") or [])

    max_n = max([int(re.sub(r"\D", "", n["node_id"]) or 0) for n in nodes] + [0])
    max_e = max([int(re.sub(r"\D", "", e["edge_id"]) or 0) for e in edges] + [0])

    # Index existing non-generic nodes by (type, norm_key)
    key_to_nid = {}
    for n in nodes:
        nt = (n.get("type") or "").lower()
        for c in [n.get("canonical_name", "")] + list(n.get("aliases") or []):
            nk = norm_key(c)
            if nk:
                key_to_nid[(nt, nk)] = n["node_id"]
    nid_to_node = {n["node_id"]: n for n in nodes}

    id_remap = {}
    added_nodes = []
    for n in inc.get("nodes", []):
        old_id = n["node_id"]
        cname = n.get("canonical_name") or ""
        nt = (n.get("type") or "").lower()
        nk = norm_key(cname)
        is_generic = cname.lower().strip() in generics or any(cname.lower().strip().startswith(g + " ") for g in generics)

        matched_nid = None
        if not is_generic:
            for cand in [cname] + list(n.get("aliases") or []):
                ck = (nt, norm_key(cand))
                if ck in key_to_nid:
                    matched_nid = key_to_nid[ck]
                    break
        if matched_nid:
            id_remap[old_id] = matched_nid
            tgt = nid_to_node[matched_nid]
            tgt_aliases = set(tgt.get("aliases") or [])
            if cname and cname != tgt.get("canonical_name"):
                tgt_aliases.add(cname)
            tgt_aliases.update(n.get("aliases") or [])
            tgt["aliases"] = sorted(tgt_aliases)
            tgt["evidence"] = list(tgt.get("evidence") or []) + list(n.get("evidence") or [])
            merge_log.append({
                "kept_node_id": matched_nid,
                "merged_label": cname,
                "basis": f"Exact normalized name/alias match within entity_type='{nt}'",
            })
        else:
            if is_generic and any(norm_key(ex.get("canonical_name", "")) == nk for ex in nodes):
                non_merge.append({
                    "candidate_label": cname,
                    "incoming_source": (n.get("evidence") or [{}])[0].get("source_id"),
                    "reason": "Generic method/material/metric term kept separate to preserve paper-specific experimental conditions",
                })
            max_n += 1
            new_nid = f"ENT{max_n:04d}"
            id_remap[old_id] = new_nid
            nn = dict(n)
            nn["node_id"] = new_nid
            nodes.append(nn)
            nid_to_node[new_nid] = nn
            if not is_generic and nk:
                key_to_nid[(nt, nk)] = new_nid
            added_nodes.append(new_nid)

    # Remap & add edges; check opposing relations on same (source_node, target_node)
    OPPOSING = {("increases", "decreases"), ("supports", "contradicts"), ("activates", "inhibits"), ("causes", "fails_to_affect")}
    pair_rels = {}
    for e in edges:
        pair_rels.setdefault((e["source_node"], e["target_node"]), []).append(e)

    added_edges = []
    for e in inc.get("edges", []):
        s_new = id_remap.get(e["source_node"], e["source_node"])
        t_new = id_remap.get(e["target_node"], e["target_node"])
        rel = (e.get("relation") or "").lower()
        max_e += 1
        new_eid = f"REL{max_e:04d}"
        ne = dict(e)
        ne["edge_id"] = new_eid
        ne["source_node"] = s_new
        ne["target_node"] = t_new
        for prev in pair_rels.get((s_new, t_new), []):
            pr = (prev.get("relation") or "").lower()
            if (pr, rel) in OPPOSING or (rel, pr) in OPPOSING:
                conflicts.append({
                    "existing_edge_id": prev["edge_id"],
                    "incoming_edge_id": new_eid,
                    "pair": [s_new, t_new],
                    "relations": [pr, rel],
                    "detail": f"Opposing relations '{pr}' vs '{rel}' detected on ({s_new} -> {t_new}); both preserved with provenance.",
                })
        edges.append(ne)
        pair_rels.setdefault((s_new, t_new), []).append(ne)
        added_edges.append(new_eid)

    updated = {
        "schema": base.get("schema", "weekly-skill.paper_kg/1"),
        "sources": list(base.get("sources") or []) + [s for s in (inc.get("sources") or []) if s.get("source_id") not in {x.get("source_id") for x in (base.get("sources") or [])}],
        "nodes": nodes,
        "edges": edges,
        "merge_log": merge_log,
        "non_merge_decisions": non_merge,
        "conflicts": conflicts,
        "queries": list(base.get("queries") or []) + list(inc.get("queries") or []),
        "incremental_update_log": list(base.get("incremental_update_log") or []) + [{
            "added_nodes": added_nodes,
            "added_edges": added_edges,
            "merged_count": len(merge_log) - len(base.get("merge_log") or []),
            "conflicts_detected": len(conflicts) - len(base.get("conflicts") or []),
        }],
    }
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    json.dump(updated, open(out_path, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(json.dumps({"out": os.path.abspath(out_path), "nodes": len(nodes), "edges": len(edges), "added_nodes": added_nodes, "added_edges": added_edges, "conflicts": len(conflicts)}, ensure_ascii=False, indent=2))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    pq = sub.add_parser("query")
    pq.add_argument("kg")
    pq.add_argument("--entity", default=None)
    pq.add_argument("--relation", default=None)
    pq.add_argument("--hops", type=int, default=1)
    pq.add_argument("--query-id", default="Q1")
    pq.add_argument("--question", default=None)

    pm = sub.add_parser("merge-update")
    pm.add_argument("--base", required=True)
    pm.add_argument("--incoming", required=True)
    pm.add_argument("--out", required=True)

    a = ap.parse_args(argv)
    if a.cmd == "query":
        return cmd_query(a.kg, a.entity, a.relation, a.hops, a.query_id, a.question)
    if a.cmd == "merge-update":
        return cmd_merge_update(a.base, a.incoming, a.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
