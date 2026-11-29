#!/usr/bin/env python3
"""Multi-paper & multi-format corpus ingestion for Literature Knowledge Graph construction.

Supports:
- Corpus manifests & JATS/JSON bundles (corpus-manifest.json, material.json, primary-material.json,
  secondary-material.json, secondary-publisher.xml) with strict per-paper provenance isolation and
  JATS paragraph_id preservation (never fabricates PDF page numbers when has_pdf_pages=False).
- 4-tier PDF fallback (PyMuPDF -> pypdf -> pdftotext -> stdlib zlib), DOCX, HTML, MD, TXT, CSV/TSV.
- Outputs corpus.json, quality.json, reading_digest.md, candidates.md.
Exit codes: 0 ok; 2 missing/encrypted; 3 no backend; 4 no extractable text.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
import zlib
from collections import Counter

DOI_RE = re.compile(r"\b(10\.\d{4,9}/[-._;()/:A-Za-z0-9]+)\b")
YEAR_RE = re.compile(r"\b(19\d{2}|20[0-2]\d)\b")
CAPTION_START_RE = re.compile(
    r"^\s*(Figure|Fig\.?|FIGURE|FIG\.?|Table|TABLE|Tab\.|Scheme|Algorithm|Supplementary\s+(?:Figure|Table|Fig\.?)|Extended\s+Data\s+(?:Fig\.?|Table)|图|表)\s*(S?\d+|[IVX]+)?\b",
    re.U,
)
KNOWN_HEADINGS = {
    "abstract", "introduction", "background", "results", "results and discussion",
    "discussion", "conclusions", "conclusion", "methods", "materials and methods",
    "methodology", "experimental", "experiments", "related work", "references",
    "acknowledgements", "acknowledgments", "funding", "supplementary",
}
BANNER_WORDS = {"article", "research article", "review", "open", "open access", "brief communication", "letter"}
INSTRUCTION_NAMES = {
    "case.json", "task.md", "instruction.md", "target-fields.json",
    "claims-to-verify.json", "config.json", "queries.json",
}
RELATION_HINT_RE = re.compile(
    r"\b(?:uses?|employ(?:s|ed)?|appl(?:y|ies|ied)|outperforms?|surpass(?:es|ed)?|beats?|"
    r"compar(?:e|es|ed)|evaluat(?:e|es|ed)|supports?|confirms?|contradicts?|refutes?|"
    r"causes?|induc(?:e|es|ed)|increases?|decreases?|reduces?|inhibits?|suppresses?|"
    r"activates?|binds?|interacts?\s+with|measures?|quantifies?|treats?|achieves?)\b",
    re.I,
)


def sha256_16(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def norm_space(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "")).strip()


def split_sentences(text: str) -> list[str]:
    protected = re.sub(r"\b(Fig|Figs|Eq|Ref|Sec|No|Vol|pp|et al|vs|e\.g|i\.e|Dr|Prof)\.\s*", lambda m: m.group(0).replace(".", "<DOT>"), text)
    parts = re.split(r"(?<=[\.\?\!。？！])\s+", protected)
    return [p.replace("<DOT>", ".").strip() for p in parts if p.strip()]


def parse_pdf_blocks(path: str, out_dir: str, ocr_mode: str, max_pages: int | None):
    try:
        import fitz  # type: ignore
        try:
            fitz.TOOLS.mupdf_display_errors(False)
        except Exception:
            pass
    except Exception:
        fitz = None

    blocks = []
    warnings = []
    page_count = 0
    if fitz is not None:
        doc = fitz.open(path)
        if doc.is_encrypted:
            return None, 2, {"fatal": "encrypted", "message": "PDF is encrypted and requires a password"}
        page_count = len(doc)
        lim = min(page_count, max_pages) if max_pages else page_count
        flagged_dir = os.path.join(out_dir, "flagged_pages")
        for pno in range(lim):
            page = doc[pno]
            raw_blocks = page.get_text("blocks") or []
            text_blocks = [b for b in raw_blocks if len(b) >= 5 and isinstance(b[4], str) and b[4].strip()]
            if not text_blocks:
                warnings.append({"code": "unreadable_page", "page": pno + 1, "detail": f"Page {pno+1} has no extractable text layer"})
                os.makedirs(flagged_dir, exist_ok=True)
                try:
                    page.get_pixmap(dpi=144).save(os.path.join(flagged_dir, f"page_{pno+1}.png"))
                except Exception:
                    pass
                continue
            pw = page.rect.width or 600.0
            # Two-column ordering heuristic
            left = [b for b in text_blocks if (b[0] + b[2]) / 2.0 < pw * 0.52 and (b[2] - b[0]) < pw * 0.58]
            right = [b for b in text_blocks if b not in left]
            ordered = sorted(left, key=lambda b: (round(b[1], 1), b[0])) + sorted(right, key=lambda b: (round(b[1], 1), b[0]))
            if len(left) < 2 or len(right) < 2:
                ordered = sorted(text_blocks, key=lambda b: (round(b[1], 1), b[0]))
            cur_sec = "Body"
            for bi, b in enumerate(ordered):
                txt = norm_space(b[4].replace("-\n", "").replace("\n", " "))
                if not txt:
                    continue
                low = re.sub(r"^[\d\.\sIVX]+", "", txt.lower()).strip(" .:")
                if low in KNOWN_HEADINGS and len(txt) <= 80:
                    cur_sec = txt
                    btype = "heading"
                elif CAPTION_START_RE.match(txt):
                    btype = "caption"
                else:
                    btype = "paragraph"
                blocks.append({
                    "paragraph_id": f"p{pno+1}-b{bi}",
                    "anchor": f"p{pno+1}-b{bi}",
                    "page": pno + 1,
                    "section": cur_sec,
                    "type": btype,
                    "bbox": [round(float(b[0]), 1), round(float(b[1]), 1), round(float(b[2]), 1), round(float(b[3]), 1)],
                    "text": txt,
                })
        doc.close()
        if not blocks:
            return None, 4, {"fatal": "no_text", "message": "Scanned PDF without extractable text layer", "warnings": warnings}
        return {"pages": page_count, "has_pdf_pages": True, "blocks": blocks, "warnings": warnings, "backend": "pymupdf"}, 0, {}

    # Fallback 2: pypdf
    try:
        from pypdf import PdfReader  # type: ignore
        reader = PdfReader(path)
        if reader.is_encrypted:
            return None, 2, {"fatal": "encrypted", "message": "PDF is encrypted"}
        page_count = len(reader.pages)
        lim = min(page_count, max_pages) if max_pages else page_count
        for pno in range(lim):
            txt = reader.pages[pno].extract_text() or ""
            for bi, para in enumerate([norm_space(p) for p in re.split(r"\n\s*\n", txt) if norm_space(p)]):
                blocks.append({"paragraph_id": f"p{pno+1}-b{bi}", "anchor": f"p{pno+1}-b{bi}", "page": pno + 1, "section": "Body", "type": "paragraph", "text": para})
        if not blocks:
            return None, 4, {"fatal": "no_text", "message": "No extractable text via pypdf"}
        return {"pages": page_count, "has_pdf_pages": True, "blocks": blocks, "warnings": warnings, "backend": "pypdf"}, 0, {}
    except Exception:
        pass

    # Fallback 3: pdftotext
    if shutil.which("pdftotext"):
        try:
            raw = subprocess.check_output(["pdftotext", path, "-"], stderr=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace")
            for pno, page_txt in enumerate(raw.split("\f"), 1):
                for bi, para in enumerate([norm_space(p) for p in re.split(r"\n\s*\n", page_txt) if norm_space(p)]):
                    blocks.append({"paragraph_id": f"p{pno}-b{bi}", "anchor": f"p{pno}-b{bi}", "page": pno, "section": "Body", "type": "paragraph", "text": para})
            if blocks:
                return {"pages": max(b["page"] for b in blocks), "has_pdf_pages": True, "blocks": blocks, "warnings": warnings, "backend": "pdftotext"}, 0, {}
        except Exception:
            pass

    # Fallback 4: stdlib zlib stream scan
    raw_bytes = open(path, "rb").read()
    streams = re.findall(rb"stream\r?\n(.*?)\r?\nendstream", raw_bytes, re.S)
    extracted = []
    for st in streams:
        try:
            dec = zlib.decompress(st).decode("latin-1", errors="ignore")
            extracted.extend(re.findall(r"\(([^()]{3,})\)\s*Tj", dec))
        except Exception:
            continue
    if extracted:
        txt = norm_space(" ".join(extracted))
        blocks.append({"paragraph_id": "p1-b0", "anchor": "p1-b0", "page": 1, "section": "Body", "type": "paragraph", "text": txt})
        return {"pages": 1, "has_pdf_pages": True, "blocks": blocks, "warnings": [{"code": "stdlib_pdf_fallback", "detail": "Extracted via stdlib zlib fallback"}], "backend": "stdlib_zlib"}, 0, {}
    return None, 3, {"fatal": "no_backend", "message": "No PDF extraction backend succeeded"}


def extract_pdf_provenance(path: str, blocks: list[dict]) -> dict:
    head_text = "\n".join(b["text"] for b in blocks[:25])
    doi_m = DOI_RE.search(head_text)
    doi = doi_m.group(1).rstrip(".,;)") if doi_m else None
    year = None
    if doi:
        ym = re.search(r"(19\d{2}|20[0-2]\d)", doi)
        if ym:
            year = int(ym.group(1))
    if year is None:
        ym = YEAR_RE.search(head_text)
        if ym:
            year = int(ym.group(1))

    def is_url_or_banner(t: str) -> bool:
        low = t.lower().strip()
        if low in BANNER_WORDS or low.startswith(("doi:", "http://", "https://", "www.")):
            return True
        if "https://" in low or "http://" in low or low.endswith(" open") or low == "open":
            return True
        return False

    def looks_like_authors(t: str) -> bool:
        if "," not in t or len(t) > 400:
            return False
        if re.search(r"[A-Z][a-z]+\s+[A-Z][A-Za-z\-]+(?:\d|,|\s*&|\s+and\b)", t) and re.search(r"\d", t):
            return True
        parts = [p.strip() for p in re.split(r",|\band\b|&", t) if p.strip()]
        name_like = sum(1 for p in parts if re.match(r"^[A-Z][a-zA-Z\-]+\s+[A-Z][a-zA-Z\-]+[\d\*†‡]*$", p))
        return len(parts) >= 2 and name_like >= max(2, len(parts) // 2)

    title = None
    authors = None
    for b in blocks[:12]:
        if b.get("page") != 1:
            continue
        t = b["text"].strip()
        if is_url_or_banner(t):
            continue
        if authors is None and looks_like_authors(t):
            raw_parts = [p.strip() for p in re.split(r",|\band\b|&", t) if p.strip()]
            cleaned = []
            for p in raw_parts:
                # Strip trailing/embedded superscript digits & symbols (e.g. "Benyu Liu1,4" -> "Benyu Liu")
                c = re.sub(r"[\d\*†‡§¶]+$", "", p).strip()
                c = re.sub(r"\s+", " ", c)
                if re.match(r"^[A-Z][a-zA-Z\-]+\s+[A-Z][a-zA-Z\-]+$", c):
                    cleaned.append(c)
            if len(cleaned) >= 2:
                authors = cleaned
            continue
        if title is None and b.get("type") in ("heading", "paragraph") and 25 <= len(t) <= 240:
            if not t.isupper():
                title = t

    not_rep = [k for k, v in (("title", title), ("authors", authors), ("year", year), ("doi", doi)) if not v]
    return {
        "title": title,
        "authors": authors,
        "year": year,
        "doi": doi,
        "source_file": os.path.basename(path),
        "source_sha256_16": sha256_16(path),
        "not_reported_fields": not_rep,
    }


def parse_text_or_structured(path: str, source_id: str, manifest_meta: dict | None = None) -> dict:
    ext = os.path.splitext(path)[1].lower()
    blocks = []
    has_pdf_pages = False
    prov = dict(manifest_meta or {})
    prov.setdefault("source_id", source_id)
    prov.setdefault("source_file", os.path.basename(path))
    prov.setdefault("source_sha256_16", sha256_16(path))

    if ext == ".xml":
        try:
            tree = ET.parse(path)
            root = tree.getroot()
            art_title = "".join(root.find(".//article-title").itertext()).strip() if root.find(".//article-title") is not None else None
            if art_title and not prov.get("title"):
                prov["title"] = norm_space(art_title)
            doi_el = root.find(".//article-id[@pub-id-type='doi']")
            if doi_el is not None and doi_el.text and not prov.get("doi"):
                prov["doi"] = doi_el.text.strip()
            pid_counter = 0
            for sec in root.findall(".//body//sec") or [root]:
                sec_title_el = sec.find("./title")
                sec_name = norm_space("".join(sec_title_el.itertext())) if sec_title_el is not None else "Body"
                for p in sec.findall("./p"):
                    pid = p.attrib.get("id") or f"jats-p{pid_counter+1}"
                    pid_counter += 1
                    txt = norm_space("".join(p.itertext()))
                    if txt:
                        blocks.append({
                            "source_id": source_id,
                            "paragraph_id": pid,
                            "anchor": f"{source_id}:{pid}",
                            "page": None,
                            "section": sec_name,
                            "type": "paragraph",
                            "text": txt,
                        })
        except Exception:
            pass
    elif ext == ".json":
        jd = json.load(open(path, encoding="utf-8"))
        if isinstance(jd, dict):
            for k in ("title", "doi", "year", "authors", "license"):
                if jd.get(k) and not prov.get(k):
                    prov[k] = jd[k]
            paras = jd.get("paragraphs") or jd.get("blocks") or []
            if isinstance(paras, list) and paras:
                for idx, item in enumerate(paras, 1):
                    if isinstance(item, dict):
                        pid = str(item.get("paragraph_id") or item.get("id") or item.get("anchor") or f"p{idx}")
                        txt = norm_space(item.get("text") or item.get("content") or "")
                        sec = str(item.get("section") or "Body")
                        pg = item.get("page")
                        if pg is not None:
                            has_pdf_pages = True
                        if txt:
                            blocks.append({
                                "source_id": str(item.get("source_id") or source_id),
                                "paragraph_id": pid,
                                "anchor": f"{item.get('source_id') or source_id}:{pid}",
                                "page": pg,
                                "section": sec,
                                "type": item.get("type") or "paragraph",
                                "text": txt,
                            })
            elif isinstance(jd.get("sections"), list):
                for sidx, sec in enumerate(jd["sections"], 1):
                    sname = str(sec.get("title") or sec.get("heading") or f"Section {sidx}")
                    txt = norm_space(sec.get("text") or sec.get("content") or "")
                    if txt:
                        pid = f"sec{sidx}-p1"
                        blocks.append({
                            "source_id": source_id, "paragraph_id": pid, "anchor": f"{source_id}:{pid}",
                            "page": None, "section": sname, "type": "paragraph", "text": txt,
                        })
            else:
                for k in ("abstract", "text", "body", "content", "passage", "source_text"):
                    if jd.get(k):
                        for pidx, chunk in enumerate(re.split(r"\n\s*\n", str(jd[k])), 1):
                            c = norm_space(chunk)
                            if c:
                                pid = f"{k}-p{pidx}"
                                blocks.append({"source_id": source_id, "paragraph_id": pid, "anchor": f"{source_id}:{pid}", "page": None, "section": k.title(), "type": "paragraph", "text": c})
    elif ext in (".csv", ".tsv"):
        delim = "\t" if ext == ".tsv" else ","
        with open(path, encoding="utf-8", errors="replace", newline="") as cf:
            rows = list(csv.reader(cf, delimiter=delim))
        if rows:
            hdr = [h.strip() for h in rows[0]]
            for ri, r in enumerate(rows[1:], 1):
                pairs = [f"{hdr[ci] if ci < len(hdr) and hdr[ci] else f'col{ci+1}'}={v.strip()}" for ci, v in enumerate(r) if v.strip()]
                if pairs:
                    pid = f"row-{ri}"
                    blocks.append({"source_id": source_id, "paragraph_id": pid, "anchor": f"{source_id}:{pid}", "page": None, "section": os.path.basename(path), "type": "paragraph", "text": f"Row {ri}: " + "; ".join(pairs) + "."})
    else:
        if ext == ".docx":
            import zipfile
            with zipfile.ZipFile(path) as zf:
                root = ET.fromstring(zf.read("word/document.xml"))
            ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
            raw = "\n\n".join("".join(t.text or "" for t in p.findall(".//w:t", ns)).strip() for p in root.findall(".//w:p", ns) if "".join(t.text or "" for t in p.findall(".//w:t", ns)).strip())
        else:
            raw = open(path, encoding="utf-8", errors="replace").read()
            if ext in (".html", ".htm"):
                raw = re.sub(r"<script[\s\S]*?</script>|<style[\s\S]*?</style>", " ", raw, flags=re.I)
                raw = re.sub(r"</?(?:h[1-6]|p|div|li|tr|br)[^>]*>", "\n\n", raw, flags=re.I)
                raw = re.sub(r"<[^>]+>", " ", raw)
        cur_sec = "Body"
        pidx = 0
        for chunk in re.split(r"\n\s*\n", raw):
            c = norm_space(chunk)
            if not c:
                continue
            if c.startswith("#"):
                cur_sec = c.lstrip("#").strip() or cur_sec
                continue
            pidx += 1
            pid = f"p{pidx}"
            blocks.append({"source_id": source_id, "paragraph_id": pid, "anchor": f"{source_id}:{pid}", "page": None, "section": cur_sec, "type": "paragraph", "text": c})

    not_rep = [k for k in ("title", "authors", "year", "doi") if not prov.get(k)]
    prov["not_reported_fields"] = not_rep
    return {"source_id": source_id, "provenance": prov, "has_pdf_pages": has_pdf_pages, "blocks": blocks}


def cmd_inspect(input_dir: str, out_path: str | None):
    info = {
        "input_dir": os.path.abspath(input_dir),
        "material_files": [],
        "instruction_files": [],
        "corpus_mode": "single_or_multi_file",
        "recommended_materials": [],
        "contract_keys": [],
        "case": None,
        "task_md_preview": None,
    }
    if os.path.isdir(input_dir):
        for dp, _, fns in os.walk(input_dir):
            for fn in sorted(fns):
                fp = os.path.join(dp, fn)
                rel = os.path.relpath(fp, input_dir)
                entry = {"path": fp, "rel": rel, "bytes": os.path.getsize(fp)}
                if fn.lower() in INSTRUCTION_NAMES or "contract" in fn.lower():
                    info["instruction_files"].append(entry)
                else:
                    info["material_files"].append(entry)
        names = {os.path.basename(m["path"]).lower(): m["path"] for m in info["material_files"]}
        if "corpus-manifest.json" in names or "material.json" in names or ("primary-material.json" in names and "secondary-material.json" in names):
            info["corpus_mode"] = "corpus_bundle"
            info["recommended_materials"] = [m["path"] for m in info["material_files"]]
        else:
            prio = {".pdf": 0, ".xml": 1, ".docx": 1, ".md": 2, ".html": 3, ".htm": 3, ".txt": 4, ".csv": 4, ".tsv": 4, ".json": 5}
            ordered = sorted(info["material_files"], key=lambda x: (prio.get(os.path.splitext(x["path"])[1].lower(), 9), -x["bytes"]))
            info["recommended_materials"] = [m["path"] for m in ordered]
        cp = next((f["path"] for f in info["instruction_files"] if os.path.basename(f["path"]).lower() == "case.json"), None)
        if cp and os.path.exists(cp):
            c = json.load(open(cp, encoding="utf-8"))
            info["case"] = c
            oc = c.get("output_contract")
            if isinstance(oc, dict):
                info["contract_keys"] = list((oc.get("properties") or oc.get("fields") or oc).keys())
            elif isinstance(oc, list):
                info["contract_keys"] = [x.get("name") or x.get("field") or x for x in oc]
        tp = next((f["path"] for f in info["instruction_files"] if os.path.basename(f["path"]).lower() == "task.md"), None)
        if tp and os.path.exists(tp):
            info["task_md_preview"] = open(tp, encoding="utf-8", errors="replace").read()[:3000]
    if out_path:
        os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
        json.dump(info, open(out_path, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(json.dumps(info, ensure_ascii=False, indent=2))
    return 4 if not (info["material_files"] or info["instruction_files"]) else 0


def write_outputs(corpus: dict, out_dir: str):
    os.makedirs(out_dir, exist_ok=True)
    json.dump(corpus, open(os.path.join(out_dir, "corpus.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump(corpus["quality"], open(os.path.join(out_dir, "quality.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)

    # reading_digest.md
    digest = ["# Corpus Reading Digest\n"]
    digest.append(f"- Sources: **{len(corpus['sources'])}**, Total Blocks: **{len(corpus['blocks'])}**\n")
    digest.append("## 1. Per-Source Provenance (Isolated — Never Mix Primary DOI/Authors to Secondary)\n")
    digest.append("| source_id | file | has_pdf_pages | title | authors | year | doi | not_reported |")
    digest.append("|-|-|-|-|-|-|-|-|")
    for s in corpus["sources"]:
        p = s["provenance"]
        auth = ", ".join(p["authors"][:3]) + (" et al." if len(p["authors"]) > 3 else "") if isinstance(p.get("authors"), list) else str(p.get("authors") or "null")
        digest.append(f"| `{s['source_id']}` | `{p.get('source_file')}` | `{s.get('has_pdf_pages')}` | {p.get('title') or 'null'} | {auth} | {p.get('year') or 'null'} | `{p.get('doi') or 'null'}` | `{p.get('not_reported_fields', [])}` |")
    digest.append("\n## 2. Researcher & Section Anchors Hint\n")
    for s in corpus["sources"]:
        p = s["provenance"]
        if isinstance(p.get("authors"), list) and p["authors"]:
            first_b = next((b["anchor"] for b in corpus["blocks"] if b["source_id"] == s["source_id"] and p["authors"][0].split()[0] in b["text"]), f"{s['source_id']}:p1")
            digest.append(f"- `{s['source_id']}` researchers ({len(p['authors'])}): {', '.join(p['authors'][:5])}{'...' if len(p['authors'])>5 else ''} (anchor hint: `{first_b}`)")
    open(os.path.join(out_dir, "reading_digest.md"), "w", encoding="utf-8").write("\n".join(digest) + "\n")

    # candidates.md
    cands = ["# KG Entity & Relation Extraction Candidates\n"]
    picked = []
    for b in corpus["blocks"]:
        if b["type"] != "paragraph" or len(b["text"]) < 40:
            continue
        for sent in split_sentences(b["text"]):
            if 35 <= len(sent) <= 320 and RELATION_HINT_RE.search(sent):
                picked.append((b["source_id"], b["paragraph_id"], b["anchor"], b.get("page"), b.get("section"), sent))
                if len(picked) >= 120:
                    break
        if len(picked) >= 120:
            break
    for idx, (sid, pid, anc, pg, sec, sent) in enumerate(picked, 1):
        pg_str = f"page={pg}" if pg is not None else "page=null(JATS/text)"
        cands.append(f"- **CAND{idx:04d}** [`{anc}` | source=`{sid}` | {pg_str} | sec=`{sec}`]: {sent}")
    open(os.path.join(out_dir, "candidates.md"), "w", encoding="utf-8").write("\n".join(cands) + "\n")
    return len(picked)


def cmd_parse(inputs: list[str], out_dir: str, ocr: str, max_pages: int | None):
    os.makedirs(out_dir, exist_ok=True)
    # Expand directory if passed
    expanded = []
    for p in inputs:
        if os.path.isdir(p):
            for dp, _, fns in os.walk(p):
                for fn in sorted(fns):
                    if fn.lower() not in INSTRUCTION_NAMES:
                        expanded.append(os.path.join(dp, fn))
        else:
            expanded.append(p)
    if not expanded:
        return {"fatal": "no_input", "message": "No input files found"}, 2

    manifest_by_file = {}
    manifest_path = next((p for p in expanded if os.path.basename(p).lower() == "corpus-manifest.json"), None)
    if manifest_path:
        try:
            mf = json.load(open(manifest_path, encoding="utf-8"))
            items = mf.get("sources") or mf.get("papers") or mf.get("documents") or (mf if isinstance(mf, list) else [])
            for item in items:
                if isinstance(item, dict):
                    fn = os.path.basename(str(item.get("file") or item.get("path") or ""))
                    if fn:
                        manifest_by_file[fn] = item
        except Exception:
            pass

    # If both material.json and primary/secondary-material.json exist, skip redundant combined material.json if individual ones exist
    bnames = {os.path.basename(p).lower() for p in expanded}
    has_split = "primary-material.json" in bnames or "secondary-material.json" in bnames

    sources, all_blocks, warnings = [], [], []
    overall_code = 0
    src_idx = 0
    for fp in expanded:
        bn = os.path.basename(fp).lower()
        if bn in ("corpus-manifest.json", "secondary-publisher.xml") and has_split:
            continue
        if bn == "material.json" and has_split:
            continue
        if not os.path.exists(fp):
            return {"fatal": "not_found", "path": fp}, 2
        src_idx += 1
        ext = os.path.splitext(fp)[1].lower()
        mmeta = manifest_by_file.get(os.path.basename(fp)) or {}
        sid = str(mmeta.get("source_id") or ("primary" if "primary" in bn else ("secondary" if "secondary" in bn else f"S{src_idx}")))

        if ext == ".pdf":
            pdf_res, code, err = parse_pdf_blocks(fp, out_dir, ocr, max_pages)
            if pdf_res is None:
                if len(expanded) == 1:
                    return err, code
                warnings.append({"code": err.get("fatal", "pdf_error"), "source_id": sid, "detail": err.get("message")})
                overall_code = overall_code or code
                continue
            prov = extract_pdf_provenance(fp, pdf_res["blocks"])
            prov["source_id"] = sid
            for b in pdf_res["blocks"]:
                b["source_id"] = sid
                b["anchor"] = b["paragraph_id"] if len(expanded) == 1 else f"{sid}:{b['paragraph_id']}"
                all_blocks.append(b)
            sources.append({"source_id": sid, "provenance": prov, "has_pdf_pages": True, "pages": pdf_res["pages"], "blocks_count": len(pdf_res["blocks"])})
            warnings.extend(pdf_res.get("warnings", []))
        else:
            parsed = parse_text_or_structured(fp, sid, mmeta)
            # Handle combined material.json containing multiple source_ids
            sub_groups = {}
            for b in parsed["blocks"]:
                sub_groups.setdefault(b["source_id"], []).append(b)
            if len(sub_groups) > 1:
                for sub_sid, blks in sub_groups.items():
                    sub_prov = dict(manifest_by_file.get(sub_sid) or parsed["provenance"])
                    sub_prov["source_id"] = sub_sid
                    sources.append({"source_id": sub_sid, "provenance": sub_prov, "has_pdf_pages": parsed["has_pdf_pages"], "pages": None, "blocks_count": len(blks)})
                    all_blocks.extend(blks)
            else:
                sources.append({"source_id": sid, "provenance": parsed["provenance"], "has_pdf_pages": parsed["has_pdf_pages"], "pages": None, "blocks_count": len(parsed["blocks"])})
                all_blocks.extend(parsed["blocks"])

    corpus = {
        "schema": "weekly-skill.paper_kg_corpus/1",
        "sources": sources,
        "blocks": all_blocks,
        "quality": {
            "sources_count": len(sources),
            "blocks_count": len(all_blocks),
            "warnings": warnings,
        },
    }
    n_cands = write_outputs(corpus, out_dir)
    print(json.dumps({
        "out": os.path.abspath(out_dir),
        "sources": [s["source_id"] for s in sources],
        "blocks": len(all_blocks),
        "candidates": n_cands,
        "warnings": [w.get("code") for w in warnings],
    }, ensure_ascii=False, indent=2))
    return corpus, overall_code


def cmd_section(corpus: dict, name: str, max_chars: int, start_id: str | None, source_id: str | None):
    blocks = [b for b in corpus.get("blocks", []) if (not source_id or b["source_id"] == source_id)]
    matched = [b for b in blocks if name.lower() in (b.get("section") or "").lower()]
    if start_id:
        idx = next((i for i, b in enumerate(matched) if b["anchor"] == start_id or b["paragraph_id"] == start_id), 0)
        matched = matched[idx:]
    out, total, next_id, trunc = [], 0, None, False
    for b in matched:
        if out and total + len(b["text"]) > max_chars:
            trunc = True
            next_id = b["anchor"]
            break
        out.append(b)
        total += len(b["text"])
    print(json.dumps({"section": name, "returned": len(out), "returned_chars": total, "truncated": trunc, "next_anchor": next_id, "blocks": out}, ensure_ascii=False, indent=2))
    return 0


def cmd_search(corpus: dict, q: str, limit: int):
    ql = q.lower()
    hits = []
    for b in corpus.get("blocks", []):
        if ql in b["text"].lower():
            hits.append({"anchor": b["anchor"], "source_id": b["source_id"], "paragraph_id": b["paragraph_id"], "page": b.get("page"), "section": b.get("section"), "text": b["text"][:400]})
            if len(hits) >= limit:
                break
    print(json.dumps({"query": q, "hits": len(hits), "results": hits}, ensure_ascii=False, indent=2))
    return 0


def cmd_get(corpus: dict, anchors: list[str], window: int):
    blocks = corpus.get("blocks", [])
    idx_map = {b["anchor"]: i for i, b in enumerate(blocks)}
    pid_map = {b["paragraph_id"]: i for i, b in enumerate(blocks)}
    out = []
    for a in anchors:
        i = idx_map.get(a, pid_map.get(a))
        if i is None:
            out.append({"anchor": a, "found": False})
            continue
        lo, hi = max(0, i - window), min(len(blocks), i + window + 1)
        out.append({"anchor": a, "found": True, "block": blocks[i], "context": [blocks[j] for j in range(lo, hi) if j != i]})
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    pi = sub.add_parser("inspect")
    pi.add_argument("--input-dir", default="/input")
    pi.add_argument("--out", default=None)

    pp = sub.add_parser("parse")
    pp.add_argument("inputs", nargs="+")
    pp.add_argument("--out", default="/app/work/corpus")
    pp.add_argument("--ocr", default="auto", choices=["auto", "off", "force"])
    pp.add_argument("--max-pages", type=int, default=None)

    ps = sub.add_parser("section")
    ps.add_argument("corpus")
    ps.add_argument("--name", required=True)
    ps.add_argument("--max-chars", type=int, default=6000)
    ps.add_argument("--start-anchor", default=None)
    ps.add_argument("--source-id", default=None)

    pq = sub.add_parser("search")
    pq.add_argument("corpus")
    pq.add_argument("--q", required=True)
    pq.add_argument("--limit", type=int, default=15)

    pg = sub.add_parser("get")
    pg.add_argument("corpus")
    pg.add_argument("anchors", nargs="+")
    pg.add_argument("--window", type=int, default=1)

    a = ap.parse_args(argv)
    if a.cmd == "inspect":
        return cmd_inspect(a.input_dir, a.out)
    if a.cmd == "parse":
        res, code = cmd_parse(a.inputs, a.out, a.ocr, a.max_pages)
        if code != 0 and isinstance(res, dict) and "fatal" in res:
            os.makedirs(a.out, exist_ok=True)
            json.dump(res, open(os.path.join(a.out, "quality.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
            print(json.dumps(res, ensure_ascii=False))
        return code
    corpus = json.load(open(a.corpus, encoding="utf-8"))
    if a.cmd == "section":
        return cmd_section(corpus, a.name, a.max_chars, a.start_anchor, a.source_id)
    if a.cmd == "search":
        return cmd_search(corpus, a.q, a.limit)
    if a.cmd == "get":
        return cmd_get(corpus, a.anchors, a.window)
    return 0


if __name__ == "__main__":
    sys.exit(main())
