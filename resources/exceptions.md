# Exception handling — failure modes, detection, action, handover

Every failure below is recorded, never hidden: in `result.json`
(`status`, `unreported`, `limits`, `change_log`) and, where the table
says so, in `inventory.json`. "Partial" with a named cause is a valid
deliverable; a silent gap is not.

| # | Failure | How it is detected | What the agent does | What is recorded / where a human takes over |
|---|---|---|---|---|
| F1 | Input file missing (`case.json`, manifest, either material file) | File not found when read in Step 1 | Record as missing; continue with what exists; never reconstruct it | `inventory.json` lists the missing file; `result.json` `status: partial`, `limits` names it |
| F2 | Manifest / material JSON malformed | `json.load` fails | Stop extraction for that file; use the other paper; do not hand-edit the input to "fix" it | `unreported`: "file X unreadable (<error>), not used"; `status: partial` |
| F3 | PDF supplied instead of JSON/XML text | `case.json` lists a `.pdf` input | Extract with `pdftotext -layout`; verify output is non-empty text | If `pdftotext` absent: fall back to supplied JSON/XML text and record the fallback in `result.json`; if no text source exists, `status: unanswerable` with the reason |
| F4 | PDF extracts as garbage / empty | `pdftotext` output <100 chars or no sentence punctuation | Try the JSON/XML text; if none, treat the paper as unreadable | `unreported`: paper unreadable, graph covers the other paper only; `status: partial` |
| F5 | A paragraph yields no entities | Coverage record (review R1) lists it as a suspect | Re-read it once; if it genuinely names no entity of the six types, clear it from the suspect list with a one-line reason | Coverage record in `inventory.json`; not an error |
| F6 | Same abbreviation, different expansions (or same term, different objects) | Alignment pass finds the candidate | Keep separate nodes; `do_not_merge` with reason and both source ids | `do_not_merge` entry; never merge on a shared surface form |
| F7 | Alias decision cannot be settled from the text | No basis in either paper | Keep separate nodes; record in `unreported` as "possible alias, undecided — kept separate" | `unreported` entry; a human reviewer decides later — the graph does not guess |
| F8 | Two papers report different numbers for what looks like the same metric | Comparison pass (extraction-guide §7) | Run the object → metric → conditions test and name the mismatch; record a `comparisons` entry: `comparable` / `incomparable` / `conflicting`; add a `contradicts` edge **only** for a genuine conflict (same defined object, same metric, same stated conditions, both values quoted). If one paper explicitly compares against the other's stated result, that statement is itself the evidence for the edge | `comparisons` verdict + `unreported` if incomparable; never a combined number, never a forced `contradicts` edge, never `incomparable` as a default for "not sure" |
| F9 | Query has no result (no such relation / node / path) | `query_graph.py` reports it unanswered | Report `unanswerable` with the reason; check first that the label is spelled exactly as in `graph.json` | Query result carries `unanswerable`; never fill from general knowledge |
| F10 | Validation fails (exit 1) | `validate_graph.py` lists errors | Fix every error before proceeding: delete bad nodes/edges, correct ids, record the fix in `change_log`; re-run until exit 0. New in v1.3: E10 (edge missing `condition`/`strength`, invalid `strength`, or `outperforms`/`underperforms` with empty `condition` — downgrade to `compares` or fill the condition), E11 (stored query cites a node/edge id that does not exist — fix the id), E2/E3 (node `voice` missing or invalid — use `unknown` if genuinely unclear). Warnings are reviewed, not ignored: W6 (node quote does not contain its label/alias — fix the quote or the label, or record why in `change_log`), W8 (empty `merge_log`/`do_not_merge` in a two-paper graph — re-check the alias candidates) | `validation.json` kept; `result.json` `validation.status` is `pass` only after exit 0 |
| F11 | A script crashes / Python missing | Non-zero exit, traceback | Re-run once; if it still fails, check the input file is valid JSON (F2); do not hand-edit script output to look passing | The failure and the fallback (manual check per review-checklist) are recorded in `change_log`; `status: partial` if a script could not run |
| F12 | Evidence quote >400 chars or paragraph id looks like a page | Validator E6 | Shorten the quote to the sentence that states the claim; replace any page-like id with the real JATS paragraph id — or delete the node/edge if no real paragraph id exists | Fix in `graph.json`; never invent a paragraph id |
| F13 | Budget pressure (64 model requests / 900 s) | Step 1 inventory is done but extraction is incomplete | Save the partial graph now (`/app/work/graph.json` + partial `result.json` with `status: partial`); then improve incrementally, cheapest fixes first (R3 edge re-reads before new extraction). Run the review in priority order (query-answering edges first); if the budget runs out, record honestly which checks were fully re-read and which were spot-checked — `partial` only when a defect found cannot be fixed, not because a spot-check did not run | Partial deliverable saved early; `limits` names what is missing; `review.coverage` states what ran |
| F14 | The two papers contradict each other inside one paper (source-internal conflict) | Re-reading finds two passages that cannot both hold | Keep both claims as separate conclusion nodes with their own evidence; record the conflict in `unreported`; do not pick a winner | `unreported` entry with both paragraph ids; no `contradicts` edge unless a paper states the conflict |
| F15 | `material.json` mistaken for a third paper | Step 1 inventory | Treat it as an index only; cite it nowhere as evidence | Inventory notes its role; review R6 checks it is cited nowhere |

## Human handover points

Hand the graph to a human reviewer (do not guess) when: an alias decision
cannot be settled from the text (F7); a `contradicts` edge is suspected but
the "same object / same metric / same conditions" test is not clearly met
(F8); a whole paper is unreadable (F3/F4); or validation errors cannot be
fixed without deleting more than a third of the graph (F10). In each case
the deliverable is still written with `status: partial` and the handover
question stated in `limits` — the work so far is preserved, not discarded.
