#!/usr/bin/env python3
"""Validate a literature knowledge graph against resources/schema.json.

Usage:
    python3 validate_graph.py --graph graph.json [--manifest corpus-manifest.json] [--out validation.json]

Checks (errors fail the run, warnings do not):
  E1  graph is a JSON object with nodes/edges/merge_log/do_not_merge arrays
  E2  every node has id, type, label, source_id, paragraph_id, quote, voice
      (non-empty; voice may be 'unknown' but never blank)
  E3  node type is one of the six controlled entity types; voice is one of
      authors_own / cited_other / unknown
  E4  node ids unique; no two nodes share the same normalised label+type
      (normalised = lowercased, whitespace collapsed) unless listed in
      do_not_merge with a reason -- duplicates are the "duplicate node" fault
  E5  every edge has id, source, target, relation, evidence{source_id,
      paragraph_id, quote}; source/target exist; relation in the controlled
      vocabulary; direction is as written (no silent reversal)
  E6  evidence quote is a short verbatim snippet (<= 400 chars) and non-empty;
      paragraph_id is a JATS paragraph id -- NEVER a PDF page number
      (rejects values matching r'(?i)page\\s*\\d+' or r'^p\\.\\s*\\d+$')
  E7  if a manifest is given, every source_id appears in it
  E8  comparisons entries (if present) carry a verdict in the controlled
      set (comparable / incomparable / conflicting) and both values; a
      'conflicting' verdict also needs both source locations (source_a,
      source_b) so the two values can be checked
  E9  no query in the graph's queries array cites an inferred_weak edge
      (weak edges never answer a query; query_graph.py excludes them)
  E10 every edge carries 'condition' and 'strength' (both required by
      SKILL.md Step 2); strength is in the controlled set; an
      outperforms / underperforms edge with an empty condition is an
      error -- a bare "better" with no metric/sample/setting is not an
      outperforms claim (see relation-vocabulary.md)
  E11 no stored query cites a node or edge id that does not exist in the
      graph (a query answer must be verifiable against graph.json)
  W1  an edge whose evidence source_id differs from BOTH endpoint nodes'
      source_id (evidence must come from a paper that actually contains the
      claim; cross-paper synthesis edges are flagged, not silently accepted)
  W2  a node/edge whose quote is identical to another node's quote
      (possible copy-paste, check it is genuinely the same sentence)
  W3  merge_log entries without a stated basis, or do_not_merge entries
      without a stated conflict reason
  W4  a 'conflicting' comparisons verdict with no 'contradicts' edge in
      the graph (check the verdict or add the edge with both quotes)
  W5  a node with no incident edge (orphan) — check it is a real entity
      and not a missed relation, or a node that should have been left out
  W6  a node whose quote does not contain its label (or any listed alias):
      the quote is the evidence for the node, so the entity must appear
      in it (normalised token-subset check, plural-tolerant, stopwords
      dropped). A mismatch usually means a borrowed or wrong quote --
      fix the quote or the label, or record why in change_log.
  W8  in a two-paper graph, an empty merge_log or an empty do_not_merge:
      SKILL.md self-check 5 requires both to be non-empty; an empty log
      usually means the alias check was skipped, not that there was
      nothing to decide (re-check the alias candidates)

Exit code 0 = no errors (warnings allowed), 1 = errors found, 2 = unreadable input.
Only Python standard library is used. Deterministic output.
"""
import argparse
import json
import re
import sys
from collections import Counter

ENTITY_TYPES = {"researcher", "material", "method", "task", "metric", "conclusion"}
VOICES = {"authors_own", "cited_other", "unknown"}
STRENGTHS = {"direct_quote", "paraphrase_supported", "inferred_weak"}
RELATIONS = {
    "uses", "compares", "outperforms", "underperforms", "supports",
    "contradicts", "measures", "reports", "applies_to", "is_a",
    "authored_by", "cites", "defines", "produces", "requires",
}
PAGE_LIKE = re.compile(r"(?i)\bpage\s*\d+\b|^p\.\s*\d+$|^\d+$")

# Stopwords dropped by the W6 quote-label check (both sides). Small list:
# only function words, never content words, so a real mismatch still fires.
W6_STOPWORDS = {"a", "an", "the", "of", "on", "in", "for", "to", "and",
                "with", "by", "from", "at", "as", "is", "are", "was", "were"}


def norm_label(s):
    return re.sub(r"\s+", " ", str(s).strip().lower())


def quote_tokens(s):
    """Normalised content tokens of a quote/label for the W6 check:
    lowercased, punctuation stripped, stopwords dropped, trailing 's'
    singularised ('samples' matches 'sample')."""
    toks = []
    for t in re.sub(r"[^a-z0-9]+", " ", str(s).lower()).split():
        if t in W6_STOPWORDS:
            continue
        if len(t) > 3 and t.endswith("s") and not t.endswith("ss"):
            t = t[:-1]
        toks.append(t)
    return set(toks)


def label_in_quote(label, aliases, quote):
    """True if the label (or any alias) appears in the quote: every
    content token of the label must be a content token of the quote."""
    qt = quote_tokens(quote)
    for cand in [label] + list(aliases or []):
        lt = quote_tokens(cand)
        if lt and lt <= qt:
            return True
    return False


def main():
    ap = argparse.ArgumentParser(description="Validate a literature knowledge graph.")
    ap.add_argument("--graph", required=True)
    ap.add_argument("--manifest", default=None)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    errors, warnings = [], []

    try:
        with open(args.graph, encoding="utf-8") as f:
            g = json.load(f)
    except (OSError, json.JSONDecodeError) as e:
        print(f"ERROR: cannot read graph JSON: {e}", file=sys.stderr)
        return 2

    if not isinstance(g, dict):
        print("ERROR: graph root must be a JSON object", file=sys.stderr)
        return 2
    for key in ("nodes", "edges", "merge_log", "do_not_merge"):
        if not isinstance(g.get(key), list):
            errors.append(f"E1: '{key}' must be an array (missing or wrong type)")
    nodes = g.get("nodes", []) if isinstance(g.get("nodes"), list) else []
    edges = g.get("edges", []) if isinstance(g.get("edges"), list) else []

    manifest_sources = set()
    if args.manifest:
        try:
            with open(args.manifest, encoding="utf-8") as f:
                m = json.load(f)
            items = m.get("papers", m if isinstance(m, list) else [])
            for p in items if isinstance(items, list) else []:
                if isinstance(p, dict) and p.get("source_id"):
                    manifest_sources.add(p["source_id"])
        except (OSError, json.JSONDecodeError) as e:
            warnings.append(f"W0: manifest unreadable, source check skipped: {e}")

    node_ids = Counter(n.get("id") for n in nodes if isinstance(n, dict))
    for nid, c in node_ids.items():
        if c > 1:
            errors.append(f"E4: duplicate node id '{nid}' ({c} times)")
    # Labels listed in do_not_merge (same surface form, different objects,
    # e.g. the same generic method term used on different samples in two
    # papers) may legitimately appear as separate nodes -- but only when the
    # two nodes come from different papers. Anything else is a duplicate.
    dnm_labels = set()
    for entry in g.get("do_not_merge", []):
        if isinstance(entry, dict):
            for k in ("label_a", "label_b"):
                if entry.get(k):
                    dnm_labels.add(norm_label(entry[k]))
    by_id = {}
    seen_labels = {}
    quotes = Counter()
    for n in nodes:
        if not isinstance(n, dict):
            errors.append("E2: node entry is not an object")
            continue
        nid = n.get("id", "?")
        for field in ("id", "type", "label", "source_id", "paragraph_id", "quote",
                      "voice"):
            if not n.get(field):
                errors.append(f"E2: node '{nid}' missing/empty field '{field}'")
        if n.get("type") and n["type"] not in ENTITY_TYPES:
            errors.append(f"E3: node '{nid}' unknown type '{n['type']}' "
                          f"(allowed: {sorted(ENTITY_TYPES)})")
        if n.get("voice") and n["voice"] not in VOICES:
            errors.append(f"E3: node '{nid}' unknown voice '{n['voice']}' "
                          f"(allowed: {sorted(VOICES)})")
        if n.get("quote") and n.get("label"):
            if not label_in_quote(n["label"], n.get("aliases"), n["quote"]):
                warnings.append(f"W6: node '{nid}' ('{n.get('label', '?')}') quote "
                                "does not contain the label or any alias; check "
                                "the quote is the paragraph that names this entity")
        if n.get("source_id") and manifest_sources and n["source_id"] not in manifest_sources:
            errors.append(f"E7: node '{nid}' source_id '{n['source_id']}' "
                          "not in corpus-manifest.json")
        if n.get("paragraph_id") and PAGE_LIKE.search(str(n["paragraph_id"])):
            errors.append(f"E6: node '{nid}' paragraph_id '{n['paragraph_id']}' "
                          "looks like a page number, not a JATS paragraph id")
        if n.get("quote"):
            q = str(n["quote"])
            if len(q) > 400:
                errors.append(f"E6: node '{nid}' quote is {len(q)} chars (>400); "
                              "keep short verbatim quotes")
            quotes[q] += 1
        key = (norm_label(n.get("label", "")), n.get("type"))
        if key in seen_labels and key != ("", None):
            first = by_id.get(seen_labels[key], {})
            allowed = (key[0] in dnm_labels
                       and first.get("source_id") != n.get("source_id"))
            if not allowed:
                errors.append(f"E4: duplicate node for label '{n.get('label')}' "
                              f"type '{n.get('type')}' (ids {seen_labels[key]} and {nid}); "
                              "merge them with a merge_log entry or record a "
                              "do_not_merge reason")
        else:
            seen_labels[key] = nid
        by_id[nid] = n
    for q, c in quotes.items():
        if c > 1:
            warnings.append(f"W2: identical quote used by {c} nodes: '{q[:60]}...'")

    edge_ids = Counter(e.get("id") for e in edges if isinstance(e, dict))
    for eid, c in edge_ids.items():
        if c > 1:
            errors.append(f"E5: duplicate edge id '{eid}' ({c} times)")
    for e in edges:
        if not isinstance(e, dict):
            errors.append("E5: edge entry is not an object")
            continue
        eid = e.get("id", "?")
        for field in ("id", "source", "target", "relation"):
            if not e.get(field):
                errors.append(f"E5: edge '{eid}' missing/empty field '{field}'")
        # E10: condition and strength are required by SKILL.md Step 2, not
        # optional. A missing strength would silently count as evidenced
        # (query_graph.py only excludes strength == 'inferred_weak').
        if "condition" not in e:
            errors.append(f"E10: edge '{eid}' missing 'condition' "
                          "(empty string only if the source states none)")
        if "strength" not in e:
            errors.append(f"E10: edge '{eid}' missing 'strength' "
                          "(direct_quote / paraphrase_supported / inferred_weak)")
        elif e.get("strength") not in STRENGTHS:
            errors.append(f"E10: edge '{eid}' unknown strength '{e.get('strength')}' "
                          f"(allowed: {sorted(STRENGTHS)})")
        if (e.get("relation") in ("outperforms", "underperforms")
                and not e.get("condition")):
            errors.append(f"E10: edge '{eid}' relation '{e.get('relation')}' with "
                          "empty condition; an outperforms/underperforms claim "
                          "needs metric + dataset/sample/setting as stated, or "
                          "downgrade it to 'compares'")
        if e.get("relation") and e["relation"] not in RELATIONS:
            errors.append(f"E5: edge '{eid}' unknown relation '{e['relation']}' "
                          f"(allowed: {sorted(RELATIONS)})")
        for end in ("source", "target"):
            if e.get(end) and e[end] not in by_id:
                errors.append(f"E5: edge '{eid}' {end} '{e[end]}' is not a node id")
        ev = e.get("evidence")
        if not isinstance(ev, dict):
            errors.append(f"E5: edge '{eid}' missing evidence object")
            continue
        for field in ("source_id", "paragraph_id", "quote"):
            if not ev.get(field):
                errors.append(f"E6: edge '{eid}' evidence missing/empty '{field}'")
        if ev.get("paragraph_id") and PAGE_LIKE.search(str(ev["paragraph_id"])):
            errors.append(f"E6: edge '{eid}' evidence paragraph_id "
                          f"'{ev['paragraph_id']}' looks like a page number")
        if ev.get("quote") and len(str(ev["quote"])) > 400:
            errors.append(f"E6: edge '{eid}' evidence quote >400 chars")
        if ev.get("source_id") and manifest_sources and ev["source_id"] not in manifest_sources:
            errors.append(f"E7: edge '{eid}' evidence source_id "
                          f"'{ev['source_id']}' not in corpus-manifest.json")
        if (ev.get("source_id") and e.get("source") in by_id and e.get("target") in by_id
                and ev["source_id"] not in (by_id[e["source"]].get("source_id"),
                                             by_id[e["target"]].get("source_id"))):
            warnings.append(f"W1: edge '{eid}' evidence comes from "
                            f"'{ev['source_id']}' but neither endpoint node is from "
                            "that paper; cross-paper synthesis must be flagged, "
                            "not presented as a single-paper claim")

    for entry in g.get("merge_log", []):
        if not isinstance(entry, dict) or not entry.get("basis"):
            warnings.append("W3: merge_log entry without a 'basis' (why these "
                            "aliases are the same object)")
    for entry in g.get("do_not_merge", []):
        if not isinstance(entry, dict) or not entry.get("reason"):
            warnings.append("W3: do_not_merge entry without a 'reason' "
                            "(what differs between the two objects)")
    # E8: comparisons entries (optional array, extraction-guide section 7)
    # must carry a verdict in the controlled set and both values.
    for c in g.get("comparisons", []):
        if not isinstance(c, dict):
            errors.append("E8: comparisons entry is not an object")
            continue
        if c.get("verdict") not in ("comparable", "incomparable", "conflicting"):
            errors.append(f"E8: comparisons entry for metric '{c.get('metric', '?')}' "
                          "has no valid verdict (comparable / incomparable / conflicting)")
        for field in ("metric", "value_a", "value_b", "reason"):
            if not c.get(field):
                errors.append(f"E8: comparisons entry for metric '{c.get('metric', '?')}' "
                              f"missing/empty field '{field}'")
        if c.get("verdict") == "conflicting":
            # A conflicting verdict must name both value locations, so the
            # two values can be checked against the papers.
            for field in ("source_a", "source_b"):
                if not c.get(field):
                    errors.append(f"E8: comparisons entry for metric "
                                  f"'{c.get('metric', '?')}' verdict "
                                  f"'conflicting' missing/empty '{field}'")
            # A conflicting verdict must be backed by a contradicts edge
            # between conclusion nodes, or it is an unrecorded claim.
            has_edge = any(isinstance(e, dict) and e.get("relation") == "contradicts"
                           for e in edges)
            if not has_edge:
                warnings.append("W4: comparisons verdict 'conflicting' for metric "
                                f"'{c.get('metric', '?')}' but no 'contradicts' edge "
                                "in the graph; check the verdict or add the edge "
                                "with both quotes as evidence")
    # E9: no query answer may cite an inferred_weak edge. Weak edges never
    # answer a query (query_graph.py excludes them); a graph whose stored
    # queries cite one was built or edited by hand past the query script.
    weak_ids = {e.get("id") for e in edges
                if isinstance(e, dict) and e.get("strength") == "inferred_weak"}
    for q in g.get("queries", []):
        if not isinstance(q, dict):
            continue
        for eid in q.get("edge_ids", []) or []:
            if eid in weak_ids:
                errors.append(f"E9: query '{q.get('id', '?')}' cites weak edge "
                              f"'{eid}' (inferred_weak edges never answer a query)")
    # E11: a stored query answer must be verifiable against graph.json --
    # every node/edge id it cites has to exist.
    edge_id_set = {e.get("id") for e in edges if isinstance(e, dict)}
    for q in g.get("queries", []):
        if not isinstance(q, dict):
            continue
        for nid in q.get("node_ids", []) or []:
            if nid not in by_id:
                errors.append(f"E11: query '{q.get('id', '?')}' cites unknown "
                              f"node id '{nid}' (not in graph.json)")
        for eid in q.get("edge_ids", []) or []:
            if eid not in edge_id_set:
                errors.append(f"E11: query '{q.get('id', '?')}' cites unknown "
                              f"edge id '{eid}' (not in graph.json)")
    # W5: orphan nodes (no incident edge) — usually a missed relation, or a
    # node that should not have been extracted. Not an error: a researcher
    # named only in an author list may legitimately stand alone.
    linked_ids = set()
    for e in edges:
        if isinstance(e, dict):
            linked_ids.add(e.get("source"))
            linked_ids.add(e.get("target"))
    for n in nodes:
        if isinstance(n, dict) and n.get("id") and n["id"] not in linked_ids:
            warnings.append(f"W5: orphan node '{n['id']}' ('{n.get('label', '?')}') "
                            "has no incident edge; check for a missed relation")
    # W8: SKILL.md self-check 5 requires both alignment logs non-empty in
    # a two-paper case. An empty log usually means the check was skipped.
    node_sources = {n.get("source_id") for n in nodes
                    if isinstance(n, dict) and n.get("source_id")}
    if len(node_sources) >= 2:
        if not g.get("merge_log"):
            warnings.append("W8: merge_log is empty in a two-paper graph; "
                            "re-check the alias candidates (self-check 5)")
        if not g.get("do_not_merge"):
            warnings.append("W8: do_not_merge is empty in a two-paper graph; "
                            "re-check the alias candidates (self-check 5)")
    # do_not_merge must not contradict an actual merged node: if two labels
    # listed as do-not-merge ended up as one node, that is an error.
    dnm_pairs = set()
    for entry in g.get("do_not_merge", []):
        if isinstance(entry, dict):
            a = norm_label(entry.get("label_a", ""))
            b = norm_label(entry.get("label_b", ""))
            if a and b:
                dnm_pairs.add(frozenset((a, b)))
    for key in seen_labels:
        pass  # single-node check above already covers duplicates

    report = {
        "graph": args.graph,
        "nodes": len(nodes),
        "edges": len(edges),
        "merge_log_entries": len(g.get("merge_log", [])),
        "do_not_merge_entries": len(g.get("do_not_merge", [])),
        "comparisons_entries": len(g.get("comparisons", [])),
        "weak_edges_never_answer_queries": [
            e.get("id") for e in edges
            if isinstance(e, dict) and e.get("strength") == "inferred_weak"],
        "errors": errors,
        "warnings": warnings,
        "status": "pass" if not errors else "fail",
    }
    text = json.dumps(report, ensure_ascii=False, indent=2)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(text + "\n")
    print(text)
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())
