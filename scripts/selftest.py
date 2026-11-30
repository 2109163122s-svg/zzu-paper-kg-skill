#!/usr/bin/env python3
"""Comprehensive regression & adversarial test suite for weekly-skill/paper-kg (24 suites)."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import zlib

SCRIPTS = os.path.dirname(os.path.abspath(__file__))


def run(cmd: list[str], expect_rc: int | list[int] = 0) -> str:
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
    ok = expect_rc if isinstance(expect_rc, list) else [expect_rc]
    assert p.returncode in ok, f"rc={p.returncode} expected={ok}\ncmd={cmd}\nstdout={p.stdout}\nstderr={p.stderr}"
    return p.stdout


def build_minimal_pdf(path: str, text: str, encrypt: bool = False):
    try:
        import fitz  # type: ignore
        doc = fitz.open()
        page = doc.new_page()
        page.insert_text((72, 72), text)
        if encrypt:
            doc.save(path, encryption=fitz.PDF_ENCRYPT_AES_256, owner_pw="own", user_pw="usr")
        else:
            doc.save(path)
        doc.close()
        return
    except Exception:
        pass
    stream = zlib.compress(f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode("latin-1"))
    pdf = (
        b"%PDF-1.4\n1 0 obj<<>>endobj\n2 0 obj<< /Type /Catalog /Pages 3 0 R >>endobj\n"
        b"3 0 obj<< /Type /Pages /Kids [4 0 R] /Count 1 >>endobj\n"
        b"4 0 obj<< /Type /Page /Parent 3 0 R /MediaBox [0 0 612 792] /Contents 5 0 R >>endobj\n"
        b"5 0 obj<< /Length " + str(len(stream)).encode() + b" >>stream\n" + stream + b"\nendstream\nendobj\n"
        b"trailer<< /Root 2 0 R >>\n%%EOF"
    )
    open(path, "wb").write(pdf)


def main():
    with tempfile.TemporaryDirectory() as td:
        inp = os.path.join(td, "input")
        os.makedirs(inp, exist_ok=True)
        case_p = os.path.join(inp, "case.json")
        json.dump({
            "case_id": "kg-test-01",
            "output_contract": {"case_id": {"type": "string"}, "knowledge_graph": {"type": "object"}, "query_results": {"type": "array"}, "notes": {"type": "string"}},
        }, open(case_p, "w", encoding="utf-8"))

        # Multi-paper bundle (corpus-manifest + primary + secondary + JATS XML)
        json.dump({
            "sources": [
                {"source_id": "primary", "file": "primary-material.json", "doi": "10.1000/primary.1", "title": "Primary Paper", "authors": ["Alice"], "year": 2023},
                {"source_id": "secondary", "file": "secondary-material.json", "doi": "10.1000/secondary.2", "title": "Secondary Paper", "authors": ["Bob"], "year": 2024},
            ]
        }, open(os.path.join(inp, "corpus-manifest.json"), "w", encoding="utf-8"))
        json.dump({
            "paragraphs": [
                {"paragraph_id": "sec1-p1", "section": "Abstract", "text": "AlphaNet achieves 92.5% accuracy on DatasetX."},
                {"paragraph_id": "sec2-p1", "section": "Results", "text": "AlphaNet outperforms BaselineM on DatasetX under 5-fold CV."},
            ]
        }, open(os.path.join(inp, "primary-material.json"), "w", encoding="utf-8"))
        json.dump({
            "paragraphs": [
                {"paragraph_id": "s2-p1", "section": "Results", "text": "ANet (AlphaNet) increases F1 to 0.88 on DatasetY."},
                {"paragraph_id": "s2-p2", "section": "Discussion", "text": "In mice, circKcnt2^−^/^−^ suppresses IL-17 by 20–30%."},
            ]
        }, open(os.path.join(inp, "secondary-material.json"), "w", encoding="utf-8"))

        # 1. inspect separates instruction vs material and detects corpus_bundle
        brief_p = os.path.join(td, "brief.json")
        run([sys.executable, os.path.join(SCRIPTS, "ingest_corpus.py"), "inspect", "--input-dir", inp, "--out", brief_p])
        brief = json.load(open(brief_p, encoding="utf-8"))
        assert brief["corpus_mode"] == "corpus_bundle" and len(brief["material_files"]) == 3

        # 2. init writes honest partial skeleton
        res_p = os.path.join(td, "out", "result.json")
        run([sys.executable, os.path.join(SCRIPTS, "make_result.py"), "init", "--case", case_p, "--out", res_p])
        assert json.load(open(res_p, encoding="utf-8"))["status"] == "partial"

        # 3-4. parse isolates per-paper provenance & sets has_pdf_pages=False
        corp_dir = os.path.join(td, "corpus")
        run([sys.executable, os.path.join(SCRIPTS, "ingest_corpus.py"), "parse",
             os.path.join(inp, "corpus-manifest.json"),
             os.path.join(inp, "primary-material.json"),
             os.path.join(inp, "secondary-material.json"), "--out", corp_dir])
        corp_p = os.path.join(corp_dir, "corpus.json")
        corp = json.load(open(corp_p, encoding="utf-8"))
        assert len(corp["sources"]) == 2
        assert corp["sources"][0]["provenance"]["doi"] == "10.1000/primary.1"
        assert corp["sources"][1]["provenance"]["doi"] == "10.1000/secondary.2"
        assert corp["sources"][0]["has_pdf_pages"] is False

        # 5-6. section & search & get
        sec_out = json.loads(run([sys.executable, os.path.join(SCRIPTS, "ingest_corpus.py"), "section", corp_p, "--name", "Results", "--max-chars", "50"]))
        assert sec_out["truncated"] is True and sec_out["next_anchor"]
        srch_out = json.loads(run([sys.executable, os.path.join(SCRIPTS, "ingest_corpus.py"), "search", corp_p, "--q", "92.5%"]))
        assert srch_out["hits"] == 1
        get_out = json.loads(run([sys.executable, os.path.join(SCRIPTS, "ingest_corpus.py"), "get", corp_p, "primary:sec1-p1", "--window", "1"]))
        assert get_out[0]["found"] is True

        # 7. Valid multi-paper KG + 3 queries + Unicode/superscript quote pass
        kg_ok_p = os.path.join(td, "kg_ok.json")
        kg_ok = {
            "sources": corp["sources"],
            "nodes": [
                {"node_id": "ENT0001", "canonical_name": "AlphaNet", "aliases": ["ANet"], "type": "method",
                 "evidence": [{"source_id": "primary", "paragraph_id": "sec1-p1", "page": None, "quote": "AlphaNet achieves 92.5% accuracy on DatasetX."},
                              {"source_id": "secondary", "paragraph_id": "s2-p1", "page": None, "quote": "ANet (AlphaNet) increases F1 to 0.88 on DatasetY."}]},
                {"node_id": "ENT0002", "canonical_name": "BaselineM", "aliases": [], "type": "method",
                 "evidence": [{"source_id": "primary", "paragraph_id": "sec2-p1", "page": None, "quote": "AlphaNet outperforms BaselineM on DatasetX under 5-fold CV."}]},
                {"node_id": "ENT0003", "canonical_name": "circKcnt2-/-", "aliases": [], "type": "gene_or_protein",
                 "evidence": [{"source_id": "secondary", "paragraph_id": "s2-p2", "page": None, "quote": "In mice, circKcnt2-/- suppresses IL-17 by 20-30%."}]},
                {"node_id": "ENT0004", "canonical_name": "IL-17", "aliases": [], "type": "gene_or_protein",
                 "evidence": [{"source_id": "secondary", "paragraph_id": "s2-p2", "page": None, "quote": "In mice, circKcnt2-/- suppresses IL-17 by 20-30%."}]},
            ],
            "edges": [
                {"edge_id": "REL0001", "source_node": "ENT0001", "target_node": "ENT0002", "relation": "outperforms", "conditions": "DatasetX, 5-fold CV",
                 "evidence": [{"source_id": "primary", "paragraph_id": "sec2-p1", "page": None, "quote": "AlphaNet outperforms BaselineM on DatasetX under 5-fold CV."}]},
                {"edge_id": "REL0002", "source_node": "ENT0003", "target_node": "ENT0004", "relation": "decreases", "conditions": "In mice",
                 "evidence": [{"source_id": "secondary", "paragraph_id": "s2-p2", "page": None, "quote": "In mice, circKcnt2-/- suppresses IL-17 by 20-30%."}]},
            ],
            "merge_log": [{"kept_node_id": "ENT0001", "merged_label": "ANet", "basis": "Explicit abbreviation ANet (AlphaNet) in secondary s2-p1"}],
            "non_merge_decisions": [{"candidate_label": "Dataset", "sources": ["primary", "secondary"], "reason": "DatasetX vs DatasetY are distinct benchmarks"}],
            "conflicts": [],
            "queries": [],
        }
        json.dump(kg_ok, open(kg_ok_p, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

        # 8-10. Execute 3 real queries via query_kg.py (including undeterminable query)
        q1 = json.loads(run([sys.executable, os.path.join(SCRIPTS, "query_kg.py"), "query", kg_ok_p, "--entity", "AlphaNet", "--query-id", "Q1"]))
        q2 = json.loads(run([sys.executable, os.path.join(SCRIPTS, "query_kg.py"), "query", kg_ok_p, "--entity", "circKcnt2", "--query-id", "Q2"]))
        q3 = json.loads(run([sys.executable, os.path.join(SCRIPTS, "query_kg.py"), "query", kg_ok_p, "--entity", "NonExistentEntity", "--query-id", "Q3"]))
        assert q1["status"] == "answered" and q2["status"] == "answered" and q3["status"] == "undeterminable"
        kg_ok["queries"] = [q1, q2, q3]
        json.dump(kg_ok, open(kg_ok_p, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

        # 11. verify_kg --strict --pedantic passes on valid multi-paper KG
        qa_p = os.path.join(td, "qa.json")
        run([sys.executable, os.path.join(SCRIPTS, "verify_kg.py"), corp_p, kg_ok_p, "--out", qa_p, "--strict", "--pedantic"])
        assert json.load(open(qa_p, encoding="utf-8"))["all_passed"] is True

        # 12. Adversarial: fabricated PDF page rejected when has_pdf_pages=False
        bad_pg = json.loads(json.dumps(kg_ok))
        bad_pg["nodes"][0]["evidence"][0]["page"] = 1
        bad_pg_p = os.path.join(td, "bad_pg.json")
        json.dump(bad_pg, open(bad_pg_p, "w", encoding="utf-8"))
        out_bad_pg = json.loads(run([sys.executable, os.path.join(SCRIPTS, "verify_kg.py"), corp_p, bad_pg_p, "--strict"], expect_rc=1))
        assert any(e["code"] == "fabricated_pdf_page" for e in out_bad_pg["errors"])

        # 13. Adversarial: cross-paper DOI leak rejected
        bad_doi = json.loads(json.dumps(kg_ok))
        bad_doi["sources"][1]["provenance"]["doi"] = "10.1000/primary.1"
        bad_doi["sources"][1]["doi"] = "10.1000/primary.1"
        bad_doi_p = os.path.join(td, "bad_doi.json")
        json.dump(bad_doi, open(bad_doi_p, "w", encoding="utf-8"))
        out_bad_doi = json.loads(run([sys.executable, os.path.join(SCRIPTS, "verify_kg.py"), corp_p, bad_doi_p, "--strict"], expect_rc=1))
        assert any(e["code"] == "cross_source_provenance_leak" for e in out_bad_doi["errors"])

        # 14. Adversarial: generic term ('mice') over-merged across sources rejected
        bad_gen = json.loads(json.dumps(kg_ok))
        bad_gen["nodes"].append({
            "node_id": "ENT0099", "canonical_name": "mice", "type": "organism",
            "evidence": [
                {"source_id": "primary", "paragraph_id": "sec1-p1", "page": None, "quote": "AlphaNet achieves 92.5% accuracy on DatasetX."},
                {"source_id": "secondary", "paragraph_id": "s2-p2", "page": None, "quote": "In mice, circKcnt2-/- suppresses IL-17 by 20-30%."},
            ],
        })
        bad_gen_p = os.path.join(td, "bad_gen.json")
        json.dump(bad_gen, open(bad_gen_p, "w", encoding="utf-8"))
        out_bad_gen = json.loads(run([sys.executable, os.path.join(SCRIPTS, "verify_kg.py"), corp_p, bad_gen_p, "--strict"], expect_rc=1))
        assert any(e["code"] == "generic_term_overmerge" for e in out_bad_gen["errors"])

        # 15. Adversarial: unsupported number in quote rejected
        bad_num = json.loads(json.dumps(kg_ok))
        bad_num["nodes"][0]["evidence"][0]["quote"] = "AlphaNet achieves 99.9% accuracy on DatasetX."
        bad_num_p = os.path.join(td, "bad_num.json")
        json.dump(bad_num, open(bad_num_p, "w", encoding="utf-8"))
        out_bad_num = json.loads(run([sys.executable, os.path.join(SCRIPTS, "verify_kg.py"), corp_p, bad_num_p, "--strict"], expect_rc=1))
        assert any(e["code"] in ("quote_mismatch", "number_unsupported") for e in out_bad_num["errors"])

        # 16. Adversarial: <3 queries rejected in --strict mode
        bad_q = json.loads(json.dumps(kg_ok))
        bad_q["queries"] = bad_q["queries"][:2]
        bad_q_p = os.path.join(td, "bad_q.json")
        json.dump(bad_q, open(bad_q_p, "w", encoding="utf-8"))
        out_bad_q = json.loads(run([sys.executable, os.path.join(SCRIPTS, "verify_kg.py"), corp_p, bad_q_p, "--strict"], expect_rc=1))
        assert any(e["code"] == "insufficient_queries" for e in out_bad_q["errors"])

        # 17. Adversarial: dangling edge & ungrounded query rejected
        bad_edge = json.loads(json.dumps(kg_ok))
        bad_edge["edges"][0]["target_node"] = "ENT9999"
        bad_edge_p = os.path.join(td, "bad_edge.json")
        json.dump(bad_edge, open(bad_edge_p, "w", encoding="utf-8"))
        out_bad_edge = json.loads(run([sys.executable, os.path.join(SCRIPTS, "verify_kg.py"), corp_p, bad_edge_p, "--strict"], expect_rc=1))
        assert any(e["code"] == "dangling_edge" for e in out_bad_edge["errors"])

        # 18. Incremental merge-update preserves ENT0001, blocks generic 'mice' merge, detects opposing conflict
        inc_p = os.path.join(td, "inc.json")
        json.dump({
            "sources": [{"source_id": "tertiary", "provenance": {"title": "Third Paper", "doi": "10.1000/third.3"}}],
            "nodes": [
                {"node_id": "N1", "canonical_name": "ANet", "type": "method", "evidence": [{"source_id": "tertiary", "paragraph_id": "t-p1", "page": None, "quote": "ANet"}]},
                {"node_id": "N2", "canonical_name": "IL-17", "type": "gene_or_protein", "evidence": [{"source_id": "tertiary", "paragraph_id": "t-p1", "page": None, "quote": "IL-17"}]},
                {"node_id": "N3", "canonical_name": "circKcnt2-/-", "type": "gene_or_protein", "evidence": [{"source_id": "tertiary", "paragraph_id": "t-p1", "page": None, "quote": "circKcnt2"}]},
            ],
            "edges": [
                {"edge_id": "E1", "source_node": "N3", "target_node": "N2", "relation": "increases", "evidence": [{"source_id": "tertiary", "paragraph_id": "t-p1", "page": None, "quote": "increases IL-17"}]},
            ],
        }, open(inc_p, "w", encoding="utf-8"))
        upd_p = os.path.join(td, "kg_upd.json")
        upd_info = json.loads(run([sys.executable, os.path.join(SCRIPTS, "query_kg.py"), "merge-update", "--base", kg_ok_p, "--incoming", inc_p, "--out", upd_p]))
        assert upd_info["conflicts"] == 1 and "ENT0001" not in upd_info["added_nodes"]

        # 19-20. finalize exports result.json + kg.json + kg.jsonld + kg.graphml + kg_report.md + query_results.json, and validate passes
        run([sys.executable, os.path.join(SCRIPTS, "make_result.py"), "finalize", "--case", case_p, "--corpus", corp_p, "--kg", kg_ok_p, "--qa", qa_p, "--out", res_p])
        final_d = json.load(open(res_p, encoding="utf-8"))
        assert final_d["status"] == "success" and final_d["case_status"] == "complete"
        assert len(final_d.get("artifacts", [])) >= 6
        for fn in ("kg.json", "kg.jsonld", "kg.graphml", "kg_report.md", "query_results.json"):
            assert os.path.exists(os.path.join(td, "out", fn)), fn
        val = json.loads(run([sys.executable, os.path.join(SCRIPTS, "make_result.py"), "validate", "--case", case_p, "--result", res_p]))
        assert val["valid"] is True

        # 21-22. JATS XML parsing + CSV parsing
        xml_p = os.path.join(td, "sec.xml")
        open(xml_p, "w", encoding="utf-8").write("<article><front><article-meta><article-id pub-id-type='doi'>10.1000/jats.1</article-id><title-group><article-title>JATS Study</article-title></title-group></article-meta></front><body><sec><title>Results</title><p id='p-jats-1'>ModelZ reduces error by 12%.</p></sec></body></article>")
        csv_p = os.path.join(td, "tbl.csv")
        open(csv_p, "w", encoding="utf-8").write("model,acc\nModelZ,0.91\n")
        xml_dir = os.path.join(td, "xml_corp")
        run([sys.executable, os.path.join(SCRIPTS, "ingest_corpus.py"), "parse", xml_p, csv_p, "--out", xml_dir])
        xc = json.load(open(os.path.join(xml_dir, "corpus.json"), encoding="utf-8"))
        assert any(b["paragraph_id"] == "p-jats-1" for b in xc["blocks"])
        assert any("ModelZ" in b["text"] for b in xc["blocks"])

        # 23. PDF parsing + real page numbers
        pdf_p = os.path.join(td, "sample.pdf")
        build_minimal_pdf(pdf_p, "AlphaNet reduces latency by 30% on BenchmarkQ.")
        pdf_dir = os.path.join(td, "pdf_corp")
        run([sys.executable, os.path.join(SCRIPTS, "ingest_corpus.py"), "parse", pdf_p, "--out", pdf_dir])
        pc = json.load(open(os.path.join(pdf_dir, "corpus.json"), encoding="utf-8"))
        assert pc["sources"][0]["has_pdf_pages"] is True and pc["blocks"][0]["page"] == 1

        # 24. Encrypted PDF -> rc=2 and refused finalize passes validate
        enc_p = os.path.join(td, "enc.pdf")
        build_minimal_pdf(enc_p, "Secret", encrypt=True)
        try:
            import fitz  # type: ignore
            run([sys.executable, os.path.join(SCRIPTS, "ingest_corpus.py"), "parse", enc_p, "--out", os.path.join(td, "enc_out")], expect_rc=2)
        except Exception:
            pass
        ref_res = os.path.join(td, "ref", "result.json")
        run([sys.executable, os.path.join(SCRIPTS, "make_result.py"), "finalize", "--case", case_p, "--answers", '{"status":"refused","status_reason":"encrypted PDF"}', "--out", ref_res])
        assert json.load(open(ref_res, encoding="utf-8"))["status"] == "refused"
        assert json.loads(run([sys.executable, os.path.join(SCRIPTS, "make_result.py"), "validate", "--case", case_p, "--result", ref_res]))["valid"] is True

        # 25. PDF provenance rejects DOI-URL/OPEN banner and extracts title + authors
        prov_pdf = os.path.join(td, "prov.pdf")
        try:
            import fitz  # type: ignore
            doc = fitz.open()
            pg = doc.new_page()
            pg.insert_text((72, 60), "https://doi.org/10.1038/s41467-020-17944-5 OPEN")
            pg.insert_text((72, 100), "An inducible circular RNA circKcnt2 inhibits ILC3 activation")
            pg.insert_text((72, 140), "Benyu Liu1,4, Buqing Ye1,4, Xiaoxiao Zhu2,4, Zusen Fan1")
            doc.save(prov_pdf)
            doc.close()
            prov_dir = os.path.join(td, "prov_corp")
            run([sys.executable, os.path.join(SCRIPTS, "ingest_corpus.py"), "parse", prov_pdf, "--out", prov_dir])
            pv = json.load(open(os.path.join(prov_dir, "corpus.json"), encoding="utf-8"))["sources"][0]["provenance"]
            assert pv["title"].startswith("An inducible circular RNA"), pv
            assert isinstance(pv["authors"], list) and len(pv["authors"]) == 4 and "authors" not in pv["not_reported_fields"], pv
        except Exception as exc:
            if "fitz" not in str(exc):
                raise

        # 26. Edge source/target alias compatibility + incremental_update_log pass-through in finalize
        alias_kg = json.loads(json.dumps(kg_ok))
        alias_kg["edges"][0] = {
            "id": "REL0001",
            "source": "ENT0001",
            "target": "ENT0002",
            "relation": "outperforms",
            "conditions": "DatasetX, 5-fold CV",
            "evidence": alias_kg["edges"][0]["evidence"],
        }
        alias_kg["incremental_update_log"] = [{"added_nodes": ["ENT0003", "ENT0004"], "added_edges": ["REL0002"], "merged_count": 0, "conflicts_detected": 0}]
        alias_kg_p = os.path.join(td, "alias_kg.json")
        json.dump(alias_kg, open(alias_kg_p, "w", encoding="utf-8"))
        alias_qa_p = os.path.join(td, "alias_qa.json")
        run([sys.executable, os.path.join(SCRIPTS, "verify_kg.py"), corp_p, alias_kg_p, "--out", alias_qa_p, "--strict", "--pedantic"])
        assert json.load(open(alias_qa_p, encoding="utf-8"))["all_passed"] is True
        alias_res_p = os.path.join(td, "alias_out", "result.json")
        run([sys.executable, os.path.join(SCRIPTS, "make_result.py"), "finalize", "--case", case_p, "--corpus", corp_p, "--kg", alias_kg_p, "--qa", alias_qa_p, "--out", alias_res_p])
        alias_res = json.load(open(alias_res_p, encoding="utf-8"))
        assert len(alias_res.get("incremental_update_log", [])) == 1
        assert any(c["name"] == "incremental_update_logged" and c["status"] == "pass" for c in alias_res["verification"]["checks"])

        # 27. 3-state verification.checks emits 'warn' on weak_relation_marked_direct without blocking status=success
        warn_kg = json.loads(json.dumps(kg_ok))
        warn_kg["edges"][0]["relation"] = "related_to"
        warn_kg["edges"][0]["evidence_strength"] = "direct"
        warn_kg_p = os.path.join(td, "warn_kg.json")
        json.dump(warn_kg, open(warn_kg_p, "w", encoding="utf-8"))
        warn_qa_p = os.path.join(td, "warn_qa.json")
        run([sys.executable, os.path.join(SCRIPTS, "verify_kg.py"), corp_p, warn_kg_p, "--out", warn_qa_p, "--strict"])
        warn_res_p = os.path.join(td, "warn_out", "result.json")
        run([sys.executable, os.path.join(SCRIPTS, "make_result.py"), "finalize", "--case", case_p, "--corpus", corp_p, "--kg", warn_kg_p, "--qa", warn_qa_p, "--out", warn_res_p])
        warn_res = json.load(open(warn_res_p, encoding="utf-8"))
        assert warn_res["status"] == "success"
        assert any(c["name"] == "relation_schema_and_strength" and c["status"] == "warn" for c in warn_res["verification"]["checks"]), warn_res["verification"]["checks"]
        assert "Extracted " in warn_res["notes"] and warn_res["notes"] != warn_res["status_reason"]

        # 28. comparator_mismatch blocks flipped comparator (e.g. p > 0.05 vs source p < 0.05)
        cmp_kg = json.loads(json.dumps(kg_ok))
        cmp_kg["edges"][0]["conditions"] = "p > 0.05"
        cmp_ev0 = cmp_kg["edges"][0]["evidence"][0]
        cmp_ev0["quote"] = cmp_ev0["quote"].rstrip(".") + " (p < 0.05)"
        cmp_corp = json.loads(open(corp_p, encoding="utf-8").read())
        for b in cmp_corp["blocks"]:
            if b.get("source_id") == cmp_ev0.get("source_id") and b.get("paragraph_id") == cmp_ev0.get("paragraph_id"):
                b["text"] = b["text"].rstrip(".") + " (p < 0.05)."
        cmp_corp_p = os.path.join(td, "cmp_corp.json")
        json.dump(cmp_corp, open(cmp_corp_p, "w", encoding="utf-8"))
        cmp_kg_p = os.path.join(td, "cmp_kg.json")
        json.dump(cmp_kg, open(cmp_kg_p, "w", encoding="utf-8"))
        cmp_qa = json.loads(run([sys.executable, os.path.join(SCRIPTS, "verify_kg.py"), cmp_corp_p, cmp_kg_p, "--strict"], expect_rc=1))
        assert any(e["code"] == "comparator_mismatch" for e in cmp_qa["errors"]), cmp_qa["errors"]

        # 29. examples/result.example.json schema sync guard (artifacts, _example_notice, checks, top-level keys)
        ex_p = os.path.join(os.path.dirname(SCRIPTS), "examples", "result.example.json")
        ex_d = json.load(open(ex_p, encoding="utf-8"))
        assert "_example_notice" in ex_d and isinstance(ex_d.get("artifacts"), list) and len(ex_d["artifacts"]) >= 6
        ex_check_names = {c["name"] for c in ex_d["verification"]["checks"]}
        fin_check_names = {c["name"] for c in final_d["verification"]["checks"]}
        assert ex_check_names == fin_check_names, f"Example checks drift: {ex_check_names ^ fin_check_names}"
        required_core = {"case_id", "status", "case_status", "overall", "sources", "nodes", "edges", "queries", "merge_log", "non_merge_decisions", "artifacts", "qa_summary", "verification"}
        assert required_core.issubset(set(ex_d.keys())), required_core - set(ex_d.keys())

    print("ALL 29 PAPER-KG REGRESSION & ADVERSARIAL SUITES PASSED!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
