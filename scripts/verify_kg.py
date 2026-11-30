#!/usr/bin/env python3
"""Deterministic Literature Knowledge Graph verifier.

Checks:
1. Node & Edge evidence grounding against corpus.json (source_id + paragraph_id/anchor + verbatim quote).
2. Anti-fabricated PDF page guard (rejects non-null page when source has_pdf_pages=False).
3. Cross-paper provenance isolation (rejects primary DOI leaked onto secondary source).
4. Controlled entity_types & relation_types mapping (permissive in prod, strict under --pedantic).
5. Anti-overmerge guard for generic terms across papers + merge_log / non_merge_decisions audit.
6. Minimum 3 grounded graph queries check.
Exit codes: 0 passed; 1 validation errors; 2 bad input.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections import Counter

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SCHEMA_PATH = os.path.join(os.path.dirname(SCRIPT_DIR), "references", "kg_schema.json")
PLACEHOLDER_RE = re.compile(r"\b(TODO|TBD|FIXME|XXX|PLACEHOLDER)\b", re.I)
BIO_ID_RE = re.compile(r"\b(?:[A-Za-z]{1,8}\d+[A-Za-z\-/]*|\d+[A-Za-z]+|IL-\d+|p53|ILC3|C57BL/6|293T)\b")
NUM_TOKEN_RE = re.compile(r"(?<![A-Za-z0-9_.])\d+(?:,\d{3})*(?:\.\d+)?%?(?![A-Za-z0-9_.])")


def norm(s: str) -> str:
    txt = (s or "").lower()
    txt = txt.replace("\u2212", "-").replace("\u2013", "-").replace("\u2014", "-").replace("\u2010", "-")
    txt = txt.replace("\u201c", '"').replace("\u201d", '"').replace("\u2018", "'").replace("\u2019", "'")
    txt = re.sub(r"\^([^^]{1,12})\^", r"\1", txt)
    return re.sub(r"\s+", " ", txt).strip()


def num_tokens(s: str) -> Counter:
    cleaned = BIO_ID_RE.sub(" ", s or "")
    return Counter(m.replace(",", "") for m in NUM_TOKEN_RE.findall(cleaned))


def load_schema() -> tuple[set[str], dict[str, str], set[str]]:
    sc = json.load(open(SCHEMA_PATH, encoding="utf-8"))
    etypes = set(sc.get("entity_types", []))
    rel_map = {}
    for canonical, info in sc.get("relation_types", {}).items():
        rel_map[canonical.lower()] = canonical
        for al in info.get("aliases", []):
            rel_map[al.lower()] = canonical
    generics = set(g.lower() for g in sc.get("generic_non_merge_terms", []))
    return etypes, rel_map, generics


def verify(corpus: dict, kg: dict, strict: bool = False, pedantic: bool = False) -> dict:
    etypes, rel_map, generics = load_schema()
    errors, warnings = [], []

    sources = {s["source_id"]: s for s in corpus.get("sources", [])}
    blocks_by_anchor = {}
    blocks_by_sp = {}
    for b in corpus.get("blocks", []):
        blocks_by_anchor[b["anchor"]] = b
        blocks_by_sp[(b["source_id"], b["paragraph_id"])] = b

    primary_doi = None
    if corpus.get("sources"):
        primary_doi = (corpus["sources"][0].get("provenance") or {}).get("doi")

    nodes = kg.get("nodes") or []
    edges = kg.get("edges") or []
    queries = kg.get("queries") or []
    merge_log = kg.get("merge_log") or []
    non_merge = kg.get("non_merge_decisions") or []

    if not nodes or not edges:
        errors.append({"code": "empty_graph", "detail": "KG must contain non-empty nodes[] and edges[]"})

    COMP_RE = re.compile(r"([<>≤≥]=?)\s*(-?\d+(?:\.\d+)?)")

    def check_ev_list(owner_id: str, ev_list: list, kind: str, claim_text: str = "") -> int:
        ok = 0
        if not ev_list:
            errors.append({"code": "missing_evidence", "id": owner_id, "kind": kind, "detail": f"{kind} {owner_id} has no evidence[]"})
            return 0
        for ev in ev_list:
            sid = ev.get("source_id")
            pid = ev.get("paragraph_id")
            anc = ev.get("anchor")
            quote = ev.get("quote") or ""
            pg = ev.get("page")
            if PLACEHOLDER_RE.search(quote):
                errors.append({"code": "placeholder_found", "id": owner_id, "detail": f"Placeholder in {owner_id} quote"})
                continue
            blk = None
            if sid and pid and (sid, pid) in blocks_by_sp:
                blk = blocks_by_sp[(sid, pid)]
            elif anc and anc in blocks_by_anchor:
                blk = blocks_by_anchor[anc]
            if blk is None:
                errors.append({"code": "missing_anchor", "id": owner_id, "source_id": sid, "paragraph_id": pid, "anchor": anc,
                               "detail": f"Anchor ({sid}, {pid}, {anc}) not found in corpus.json"})
                continue
            src_info = sources.get(blk["source_id"]) or {}
            if not src_info.get("has_pdf_pages", False) and pg is not None:
                errors.append({"code": "fabricated_pdf_page", "id": owner_id, "source_id": blk["source_id"], "page": pg,
                               "detail": f"Source '{blk['source_id']}' has no PDF pages (has_pdf_pages=false); page={pg} is fabricated"})
                continue
            if src_info.get("has_pdf_pages", False) and pg is not None and blk.get("page") is not None and int(pg) != int(blk["page"]):
                errors.append({"code": "page_mismatch", "id": owner_id, "expected": blk["page"], "got": pg,
                               "detail": f"Page mismatch for {blk['anchor']}: expected {blk['page']}, got {pg}"})
                continue
            nq, nb = norm(quote), norm(blk["text"])
            if not nq or nq not in nb:
                errors.append({"code": "quote_mismatch", "id": owner_id, "anchor": blk["anchor"],
                               "detail": f"Verbatim quote not found in {blk['anchor']}"})
                continue
            q_nums = num_tokens(quote)
            b_nums = num_tokens(blk["text"])
            missing_n = [k for k, v in q_nums.items() if b_nums[k] < v]
            if missing_n:
                errors.append({"code": "number_unsupported", "id": owner_id, "numbers": missing_n,
                               "detail": f"Quote numbers {missing_n} unsupported in {blk['anchor']}"})
                continue
            if claim_text:
                c_comps = COMP_RE.findall(claim_text)
                b_comps = COMP_RE.findall(blk["text"])
                for cop, cval in c_comps:
                    same_val_ops = {bop for bop, bval in b_comps if bval == cval}
                    if same_val_ops and cop not in same_val_ops:
                        errors.append({"code": "comparator_mismatch", "id": owner_id, "claim": f"{cop}{cval}",
                                       "source_ops": sorted(same_val_ops),
                                       "detail": f"Comparator mismatch for {cval} in {owner_id}: claim has '{cop}' vs source {sorted(same_val_ops)}"})
                        break
                if errors and errors[-1].get("code") == "comparator_mismatch" and errors[-1].get("id") == owner_id:
                    continue
            ok += 1
        return ok

    node_map = {}
    ev_total, ev_ok = 0, 0
    for n in nodes:
        nid = n.get("node_id") or n.get("id")
        if not nid:
            errors.append({"code": "missing_node_id", "detail": "Node missing node_id"})
            continue
        node_map[nid] = n
        if PLACEHOLDER_RE.search(json.dumps(n, ensure_ascii=False)):
            errors.append({"code": "placeholder_found", "id": nid, "detail": f"Placeholder in node {nid}"})
        nt = (n.get("type") or "").lower()
        if nt not in etypes:
            msg = {"code": "uncontrolled_entity_type", "id": nid, "type": n.get("type"), "detail": f"Entity type '{n.get('type')}' not in kg_schema.json"}
            (errors if pedantic else warnings).append(msg)
        evs = n.get("evidence") or []
        ev_total += max(1, len(evs))
        ev_ok += check_ev_list(nid, evs, "node", claim_text=str(n.get("canonical_name") or ""))

        # Anti-overmerge check for generic terms across multiple sources
        cname = norm(n.get("canonical_name") or n.get("label") or "")
        src_ids = {ev.get("source_id") for ev in evs if ev.get("source_id")}
        if len(src_ids) > 1 and (cname in generics or any(cname == g or cname.startswith(g + " ") for g in generics)):
            errors.append({"code": "generic_term_overmerge", "id": nid, "label": n.get("canonical_name"), "sources": sorted(src_ids),
                           "detail": f"Generic term '{n.get('canonical_name')}' merged across multiple sources {sorted(src_ids)} without disambiguation"})

    # Check cross-source DOI leak if kg.sources provided
    for ks in kg.get("sources") or []:
        sid = ks.get("source_id")
        if sid and primary_doi and sid != (corpus.get("sources") or [{}])[0].get("source_id"):
            if ks.get("doi") == primary_doi:
                errors.append({"code": "cross_source_provenance_leak", "source_id": sid, "doi": primary_doi,
                               "detail": f"Secondary source '{sid}' reused primary DOI '{primary_doi}'"})

    edge_ids = set()
    vocab_hits = 0
    for e in edges:
        eid = e.get("edge_id") or e.get("id")
        if not eid:
            errors.append({"code": "missing_edge_id", "detail": "Edge missing edge_id"})
            continue
        edge_ids.add(eid)
        s_id = e.get("source_node") or e.get("source")
        t_id = e.get("target_node") or e.get("target")
        if s_id not in node_map or t_id not in node_map:
            errors.append({"code": "dangling_edge", "id": eid, "source_node": s_id, "target_node": t_id,
                           "detail": f"Edge {eid} references missing node(s)"})
        rel = (e.get("relation") or "").strip().lower()
        if rel in rel_map:
            vocab_hits += 1
            if rel_map[rel] == "related_to" and (e.get("evidence_strength") or "").lower() == "direct":
                warnings.append({"code": "weak_relation_marked_direct", "id": eid,
                                 "detail": f"Edge {eid} uses generic 'related_to' with evidence_strength='direct'; prefer specific relation (e.g. evaluated_on/uses) or 'indirect'."})
        else:
            msg = {"code": "uncontrolled_relation", "id": eid, "relation": e.get("relation"),
                   "detail": f"Relation '{e.get('relation')}' not in kg_schema.json"}
            (errors if pedantic else warnings).append(msg)
        evs = e.get("evidence") or []
        ev_total += max(1, len(evs))
        ev_ok += check_ev_list(eid, evs, "edge", claim_text=str(e.get("conditions") or ""))

    # Multi-source alignment & non-merge audit
    if len(sources) > 1 and not (merge_log or non_merge):
        warnings.append({"code": "missing_cross_paper_alignment_log",
                         "detail": "Multi-source corpus should record merge_log[] or non_merge_decisions[]"})

    # Check merged nodes have multi-source evidence when corpus has >1 source
    if len(sources) > 1:
        for ml in merge_log:
            kid = ml.get("kept_node_id")
            kn = node_map.get(kid)
            if kn:
                ev_srcs = {ev.get("source_id") for ev in (kn.get("evidence") or []) if ev.get("source_id")}
                if len(ev_srcs) < 2:
                    warnings.append({"code": "merged_node_single_source_evidence", "node_id": kid,
                                     "detail": f"Merged node {kid} only has evidence from {sorted(ev_srcs)}; expected >=2 sources"})

    # Queries check (>=3 grounded queries)
    if len(queries) < 3:
        msg = {"code": "insufficient_queries", "count": len(queries),
               "detail": f"At least 3 executed queries required, got {len(queries)}"}
        (errors if strict or pedantic else warnings).append(msg)
    multi_source_query_found = False
    for qi, q in enumerate(queries, 1):
        qid = q.get("query_id") or f"Q{qi}"
        q_srcs = set()
        for mn in q.get("matched_node_ids") or []:
            if mn not in node_map:
                errors.append({"code": "query_ungrounded_node", "query_id": qid, "node_id": mn,
                               "detail": f"Query {qid} references unknown node_id '{mn}'"})
            else:
                for ev in node_map[mn].get("evidence") or []:
                    if ev.get("source_id"):
                        q_srcs.add(ev["source_id"])
        for me in q.get("matched_edge_ids") or []:
            if me not in edge_ids:
                errors.append({"code": "query_ungrounded_edge", "query_id": qid, "edge_id": me,
                               "detail": f"Query {qid} references unknown edge_id '{me}'"})
        if len(q_srcs) > 1:
            multi_source_query_found = True
    if len(sources) > 1 and len(queries) >= 3 and not multi_source_query_found:
        warnings.append({"code": "single_source_queries_only",
                         "detail": "Multi-source corpus has >=3 queries, but none spans multiple sources"})

    all_passed = len(errors) == 0
    return {
        "schema": "weekly-skill.paper_kg_qa/1",
        "mode": "pedantic" if pedantic else ("strict" if strict else "standard"),
        "all_passed": all_passed,
        "error_count": len(errors),
        "warning_count": len(warnings),
        "metrics": {
            "nodes_total": len(nodes),
            "edges_total": len(edges),
            "queries_total": len(queries),
            "evidence_total": ev_total,
            "evidence_verified": ev_ok,
            "evidence_pass_rate": round(ev_ok / ev_total, 4) if ev_total else 0.0,
            "relation_vocab_rate": round(vocab_hits / len(edges), 4) if edges else 0.0,
        },
        "errors": errors,
        "warnings": warnings,
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("corpus")
    ap.add_argument("kg")
    ap.add_argument("--out", default=None)
    ap.add_argument("--strict", action="store_true")
    ap.add_argument("--pedantic", action="store_true")
    a = ap.parse_args(argv)
    if not os.path.exists(a.corpus) or not os.path.exists(a.kg):
        print(json.dumps({"error": "corpus.json or kg_raw.json not found"}))
        return 2
    corpus = json.load(open(a.corpus, encoding="utf-8"))
    kg = json.load(open(a.kg, encoding="utf-8"))
    rep = verify(corpus, kg, strict=a.strict, pedantic=a.pedantic)
    if a.out:
        os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
        json.dump(rep, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(json.dumps(rep, ensure_ascii=False, indent=2))
    return 0 if rep["all_passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
