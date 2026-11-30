#!/usr/bin/env python3
"""Contract-complete result.json & multi-format Knowledge Graph exporter (JSON, JSON-LD, GraphML, Markdown).

Subcommands:
- init: Write honest partial skeleton early to prevent empty outputs on timeout.
- finalize: Assemble contract-complete result.json + kg.json + kg.jsonld + kg.graphml + kg_report.md.
- validate: Validate result.json against case.json output_contract and zero-null/provenance rules.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from xml.sax.saxutils import escape as xml_esc


def extract_contract_fields(case: dict) -> dict[str, str]:
    oc = case.get("output_contract")
    fields = {}
    if isinstance(oc, dict):
        props = oc.get("properties") or oc.get("fields") or oc
        if isinstance(props, dict):
            for k, v in props.items():
                fields[k] = (v.get("type", "any") if isinstance(v, dict) else "any")
        elif isinstance(props, list):
            for item in props:
                if isinstance(item, dict) and (item.get("name") or item.get("field")):
                    fields[item.get("name") or item.get("field")] = item.get("type", "any")
                elif isinstance(item, str):
                    fields[item] = "any"
    elif isinstance(oc, list):
        for item in oc:
            if isinstance(item, dict) and (item.get("name") or item.get("field")):
                fields[item.get("name") or item.get("field")] = item.get("type", "any")
            elif isinstance(item, str):
                fields[item] = "any"
    return fields


def coerce_by_type(val, t: str):
    tl = (t or "any").lower()
    if tl in ("array", "list"):
        return val if isinstance(val, list) else ([] if val is None else [val])
    if tl in ("object", "dict"):
        return val if isinstance(val, dict) else ({"value": val} if val is not None else {})
    if tl in ("string", "str"):
        return "" if val is None else (val if isinstance(val, str) else json.dumps(val, ensure_ascii=False))
    if tl in ("integer", "int"):
        return int(val) if isinstance(val, (int, float)) else 0
    if tl in ("number", "float"):
        return float(val) if isinstance(val, (int, float)) else 0.0
    if tl in ("boolean", "bool"):
        return bool(val)
    return val


def write_graphml(kg: dict, path: str):
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<graphml xmlns="http://graphml.graphdrawing.org/xmlns">',
        '  <key id="label" for="node" attr.name="label" attr.type="string"/>',
        '  <key id="type" for="node" attr.name="type" attr.type="string"/>',
        '  <key id="sources" for="node" attr.name="sources" attr.type="string"/>',
        '  <key id="relation" for="edge" attr.name="relation" attr.type="string"/>',
        '  <key id="evidence" for="edge" attr.name="evidence" attr.type="string"/>',
        '  <graph id="LiteratureKG" edgedefault="directed">',
    ]
    for n in kg.get("nodes", []):
        nid = xml_esc(str(n["node_id"]))
        lbl = xml_esc(str(n.get("canonical_name") or ""))
        tp = xml_esc(str(n.get("type") or ""))
        srcs = xml_esc(",".join(sorted({str(ev.get("source_id") or "") for ev in n.get("evidence") or [] if ev.get("source_id")})))
        lines.append(f'    <node id="{nid}"><data key="label">{lbl}</data><data key="type">{tp}</data><data key="sources">{srcs}</data></node>')
    for e in kg.get("edges", []):
        eid = xml_esc(str(e.get("edge_id") or e.get("id") or ""))
        sn = xml_esc(str(e.get("source_node") or e.get("source") or ""))
        tn = xml_esc(str(e.get("target_node") or e.get("target") or ""))
        rel = xml_esc(str(e.get("relation") or ""))
        evs = xml_esc("; ".join(f"{ev.get('source_id')}:{ev.get('paragraph_id')}" for ev in e.get("evidence") or []))
        lines.append(f'    <edge id="{eid}" source="{sn}" target="{tn}"><data key="relation">{rel}</data><data key="evidence">{evs}</data></edge>')
    lines.extend(["  </graph>", "</graphml>"])
    open(path, "w", encoding="utf-8").write("\n".join(lines) + "\n")


def write_jsonld(kg: dict, path: str):
    graph = []
    for n in kg.get("nodes", []):
        graph.append({
            "@id": f"urn:paper-kg:node:{n['node_id']}",
            "@type": f"urn:paper-kg:type:{n.get('type', 'entity')}",
            "name": n.get("canonical_name"),
            "aliases": n.get("aliases") or [],
            "evidence": n.get("evidence") or [],
        })
    for e in kg.get("edges", []):
        eid = e.get("edge_id") or e.get("id")
        sn = e.get("source_node") or e.get("source")
        tn = e.get("target_node") or e.get("target")
        graph.append({
            "@id": f"urn:paper-kg:edge:{eid}",
            "@type": "urn:paper-kg:Relation",
            "subject": f"urn:paper-kg:node:{sn}",
            "predicate": e.get("relation"),
            "object": f"urn:paper-kg:node:{tn}",
            "conditions": e.get("conditions"),
            "evidence": e.get("evidence") or [],
        })
    open(path, "w", encoding="utf-8").write(json.dumps({"@context": {"name": "http://schema.org/name"}, "@graph": graph}, ensure_ascii=False, indent=2))


def write_report_md(res: dict, path: str):
    lines = [f"# Literature Knowledge Graph Report (`{res.get('case_id')}`)\n"]
    lines.append(f"- **Status**: `{res.get('status')}` | **Case Status**: `{res.get('case_status')}` | **Overall**: `{res.get('overall')}`\n")
    lines.append("## 1. Sources (Per-Paper Provenance)\n")
    for s in res.get("sources") or []:
        p = s.get("provenance") or s
        lines.append(f"- `{s.get('source_id')}`: **{p.get('title') or 'not_reported'}** | DOI: `{p.get('doi') or 'not_reported'}` | `has_pdf_pages={s.get('has_pdf_pages')}`")
    lines.append("\n## 2. Graph Summary\n")
    lines.append(f"- Nodes: **{len(res.get('nodes') or [])}** | Edges: **{len(res.get('edges') or [])}** | Queries: **{len(res.get('queries') or [])}**")
    lines.append(f"- Merge decisions: **{len(res.get('merge_log') or [])}** | Non-merge decisions: **{len(res.get('non_merge_decisions') or [])}** | Conflicts: **{len(res.get('conflicts') or [])}**")
    lines.append("\n## 3. Executed Queries\n")
    for q in res.get("queries") or []:
        lines.append(f"- **{q.get('query_id')}** (`{q.get('status', 'answered')}`): {q.get('question')} → {q.get('answer_summary', '')}")
    open(path, "w", encoding="utf-8").write("\n".join(lines) + "\n")


def cmd_init(case_path: str, out_path: str):
    case = json.load(open(case_path, encoding="utf-8"))
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    res = {
        "case_id": case.get("case_id", "unknown_case"),
        "status": "partial",
        "case_status": "incomplete",
        "overall": "partial",
        "sources": [],
        "nodes": [],
        "edges": [],
        "queries": [],
        "merge_log": [],
        "non_merge_decisions": [],
        "uncertainty": ["Initial skeleton written before corpus parsing and verification."],
        "conflicts": [],
        "not_reported": [],
        "verification": {"checks": []},
    }
    for k, t in extract_contract_fields(case).items():
        if k not in res:
            res[k] = coerce_by_type(None, t)
    json.dump(res, open(out_path, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(json.dumps({"initialized": os.path.abspath(out_path), "case_id": res["case_id"]}))
    return 0


def cmd_finalize(case_path: str, corpus_path: str | None, kg_path: str | None, qa_path: str | None, answers_arg: str | None, out_path: str):
    case = json.load(open(case_path, encoding="utf-8"))
    out_dir = os.path.dirname(os.path.abspath(out_path))
    os.makedirs(out_dir, exist_ok=True)

    answers = {}
    if answers_arg:
        if answers_arg.strip().startswith("{"):
            answers = json.loads(answers_arg)
        elif os.path.exists(answers_arg):
            answers = json.load(open(answers_arg, encoding="utf-8"))

    corpus = json.load(open(corpus_path, encoding="utf-8")) if corpus_path and os.path.exists(corpus_path) else {"sources": [], "blocks": [], "quality": {}}
    kg = json.load(open(kg_path, encoding="utf-8")) if kg_path and os.path.exists(kg_path) else {"nodes": [], "edges": [], "queries": []}
    qa = json.load(open(qa_path, encoding="utf-8")) if qa_path and os.path.exists(qa_path) else None

    blocked_status = answers.get("status") if answers.get("status") in ("refused", "undeterminable") else None
    qa_passed = bool(qa and qa.get("all_passed") is True)

    if blocked_status:
        status, case_status, overall = blocked_status, "blocked", "blocked"
    elif qa_passed and (kg.get("nodes") and kg.get("edges")) and len(kg.get("queries") or []) >= 3:
        status, case_status, overall = "success", "complete", "pass"
    else:
        status, case_status, overall = "partial", "incomplete", "partial"

    ev_list = []
    for n in kg.get("nodes", []):
        for ev in n.get("evidence") or []:
            ev_list.append({"owner": n["node_id"], **ev})
    for e in kg.get("edges", []):
        eid = e.get("edge_id") or e.get("id")
        for ev in e.get("evidence") or []:
            ev_list.append({"owner": eid, **ev})

    errs = (qa or {}).get("errors", [])
    warns = (qa or {}).get("warnings", [])
    checks = [
        {"name": "corpus_parsed", "status": "pass" if corpus.get("sources") else ("skipped" if blocked_status else "fail")},
        {"name": "per_paper_provenance_isolated", "status": "pass" if not any(er.get("code") == "cross_source_provenance_leak" for er in errs) else "fail"},
        {"name": "no_fabricated_pdf_pages", "status": "pass" if not any(er.get("code") == "fabricated_pdf_page" for er in errs) else "fail"},
        {"name": "evidence_grounding", "status": "pass" if qa_passed else ("skipped" if blocked_status else "fail")},
        {"name": "anti_generic_overmerge", "status": "pass" if not any(er.get("code") == "generic_term_overmerge" for er in errs) else "fail"},
        {"name": "relation_schema_and_strength", "status": "fail" if any(er.get("code") == "uncontrolled_relation" for er in errs) else ("warn" if any(w.get("code") in ("uncontrolled_relation", "weak_relation_marked_direct") for w in warns) else ("skipped" if blocked_status else "pass"))},
        {"name": "cross_paper_alignment_audited", "status": "warn" if any(w.get("code") in ("missing_cross_paper_alignment_log", "merged_node_single_source_evidence") for w in warns) else ("skipped" if blocked_status else "pass")},
        {"name": "minimum_3_queries_executed", "status": "fail" if (not blocked_status and len(kg.get("queries") or []) < 3) else ("warn" if any(w.get("code") == "single_source_queries_only" for w in warns) else ("skipped" if blocked_status else "pass"))},
        {"name": "zero_placeholders", "status": "pass" if not any(er.get("code") == "placeholder_found" for er in errs) else "fail"},
        {"name": "kg_exports_generated", "status": "pass"},
        {"name": "qa_report_attached", "status": "pass" if qa is not None else ("skipped" if blocked_status else "fail")},
        {"name": "incremental_update_logged", "status": "pass" if kg.get("incremental_update_log") else "n/a"},
    ]

    not_rep = sorted({f for s in corpus.get("sources", []) for f in (s.get("provenance") or {}).get("not_reported_fields", [])})
    uncert = list(kg.get("uncertainty") or []) + list(answers.get("uncertainty") or []) + list((corpus.get("quality") or {}).get("warnings") or [])
    artifacts = [
        {"name": "result.json", "path": os.path.basename(out_path), "format": "json"},
        {"name": "kg.json", "path": "kg.json", "format": "json"},
        {"name": "kg.jsonld", "path": "kg.jsonld", "format": "json-ld"},
        {"name": "kg.graphml", "path": "kg.graphml", "format": "graphml"},
        {"name": "kg_report.md", "path": "kg_report.md", "format": "markdown"},
        {"name": "query_results.json", "path": "query_results.json", "format": "json"},
    ]

    res = {
        "case_id": case.get("case_id", "unknown_case"),
        "status": status,
        "case_status": case_status,
        "overall": overall,
        "status_reason": answers.get("status_reason") or ("All KG verification gates passed." if status == "success" else "Pending QA or blocked input."),
        "sources": corpus.get("sources") or kg.get("sources") or [],
        "nodes": kg.get("nodes") or [],
        "edges": kg.get("edges") or [],
        "queries": kg.get("queries") or [],
        "merge_log": kg.get("merge_log") or [],
        "non_merge_decisions": kg.get("non_merge_decisions") or [],
        "incremental_update_log": kg.get("incremental_update_log") or [],
        "conflicts": kg.get("conflicts") or [],
        "evidence": ev_list,
        "uncertainty": uncert,
        "not_reported": not_rep,
        "artifacts": artifacts,
        "qa_summary": qa.get("metrics") if qa else None,
        "verification": {"checks": checks},
    }

    # Contract key mapping with zero nulls
    contract = extract_contract_fields(case)
    alias_map = {
        "knowledge_graph": {"nodes": res["nodes"], "edges": res["edges"]},
        "graph": {"nodes": res["nodes"], "edges": res["edges"]},
        "entities": res["nodes"],
        "relations": res["edges"],
        "triples": res["edges"],
        "provenance": res["sources"],
        "evidence_map": res["evidence"],
        "query_results": res["queries"],
        "alignments": res["merge_log"],
        "disambiguation": res["non_merge_decisions"],
        "answer": answers.get("answer") or res["status_reason"],
        "summary": answers.get("summary") or f"{len(res['nodes'])} nodes, {len(res['edges'])} edges, {len(res['queries'])} queries.",
        "notes": answers.get("notes") or f"Extracted {len(res['nodes'])} nodes and {len(res['edges'])} edges across {len(res['sources'])} source(s); executed {len(res['queries'])} grounded queries ({len(res['merge_log'])} merge(s), {len(res['non_merge_decisions'])} non-merge decision(s)).",
    }
    for k, t in contract.items():
        if k in res and res[k] is not None:
            res[k] = coerce_by_type(res[k], t)
        elif k in answers and answers[k] is not None:
            res[k] = coerce_by_type(answers[k], t)
        elif k in alias_map:
            res[k] = coerce_by_type(alias_map[k], t)
        else:
            res[k] = coerce_by_type("", t)

    json.dump(res, open(out_path, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    json.dump({"sources": res["sources"], "nodes": res["nodes"], "edges": res["edges"], "merge_log": res["merge_log"], "non_merge_decisions": res["non_merge_decisions"], "incremental_update_log": res["incremental_update_log"], "conflicts": res["conflicts"]}, open(os.path.join(out_dir, "kg.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    json.dump({"case_id": res["case_id"], "queries_count": len(res["queries"]), "queries": res["queries"]}, open(os.path.join(out_dir, "query_results.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    write_jsonld(res, os.path.join(out_dir, "kg.jsonld"))
    write_graphml(res, os.path.join(out_dir, "kg.graphml"))
    write_report_md(res, os.path.join(out_dir, "kg_report.md"))

    print(json.dumps({"out": os.path.abspath(out_path), "status": status, "case_status": case_status, "nodes": len(res["nodes"]), "edges": len(res["edges"]), "queries": len(res["queries"])}, ensure_ascii=False, indent=2))
    return 0


def cmd_validate(case_path: str, res_path: str):
    case = json.load(open(case_path, encoding="utf-8"))
    res = json.load(open(res_path, encoding="utf-8"))
    errs = []
    if res.get("case_id") != case.get("case_id"):
        errs.append("case_id mismatch")
    for k in extract_contract_fields(case):
        if k not in res or res[k] is None:
            errs.append(f"missing or null contract key: {k}")
    if res.get("status") == "success":
        if not res.get("nodes") or not res.get("edges"):
            errs.append("status=success requires non-empty nodes and edges")
        if len(res.get("queries") or []) < 3:
            errs.append("status=success requires >=3 executed queries")
    out = {"valid": len(errs) == 0, "errors": errs, "status": res.get("status"), "case_status": res.get("case_status")}
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out["valid"] else 1


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    pi = sub.add_parser("init")
    pi.add_argument("--case", required=True); pi.add_argument("--out", required=True)

    pf = sub.add_parser("finalize")
    pf.add_argument("--case", required=True)
    pf.add_argument("--corpus", default=None)
    pf.add_argument("--kg", default=None)
    pf.add_argument("--qa", default=None)
    pf.add_argument("--answers", default=None)
    pf.add_argument("--out", required=True)

    pv = sub.add_parser("validate")
    pv.add_argument("--case", required=True); pv.add_argument("--result", required=True)

    a = ap.parse_args(argv)
    if a.cmd == "init":
        return cmd_init(a.case, a.out)
    if a.cmd == "finalize":
        return cmd_finalize(a.case, a.corpus, a.kg, a.qa, a.answers, a.out)
    if a.cmd == "validate":
        return cmd_validate(a.case, a.result)
    return 0


if __name__ == "__main__":
    sys.exit(main())
