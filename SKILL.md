---
name: process-description
description: Write or enrich a chemical/process plant Process Description (PD) as a Word document, styled and titled for the user's own organisation and project. Four modes - (1) enrich a draft PD the user supplies (docx, pdf, text) by restructuring, normalising style, filling gaps and flagging problems; (2) generate a PD from a JSON process graph exported from the P&ID / Plant-as-Code tool (DEXPI-style nodes, lines, control loops); (3) generate a PD from an Aspen Plus case (.bkp, .apwz, .inp), reading connectivity, specifications, converged stream results, duties, utilities and reaction stoichiometry straight out of the file; (4) generate a PD from a PID Knowledge Graph made by the pid-to-kg skill from P&ID drawings (graph.json, or its per-sheet extract/page_*.json readings). Use whenever the user asks for a process description, process narrative, system description, "describe the process", PD section of a basic engineering / FEED / BEP package, operating-manual process chapter, or hands over a P&ID/PFD graph JSON, a PID Knowledge Graph, or an Aspen Plus simulation and wants text from it - even if they only say "write the PD for this unit", "write the PD from this simulation" or "clean up this description".
---

# Process Description skill

> **Draft for engineering review only.** Everything this skill produces is an AI-assisted draft. It must not be used for design, procurement, construction or operation, and must not be handed over to a client or any third party, until a qualified process engineer has reviewed, revised and approved it. The builder prints this notice on the cover and in the footer of every document; never remove it, and restate it to the user every time you deliver (Step 5).

You produce a process description that an experienced reviewer (PMC, licensor, client process lead) would accept. The rules below come from a survey of 15 industry PDs. `references/survey.md` explains where each rule comes from.

**What makes a PD good**: it follows the material from feed to product, names every item with its tag, says *why* each step exists, says how each inventory and pressure is controlled, and accounts for every stream that enters or leaves. **What gets it rejected**: missing equipment, missing or wrong tags, vague limits, invented numbers, and safety statements nobody can trace.

## Step 0: Let the user choose the options (always, before any writing)
The user decides how the PD is issued. Before reading references or drafting, show **one** question card with the `AskUserQuestion` tool, with these four questions in this order. Recommended defaults come first, marked "(Recommended)".

| # | Header | Question | Options |
|---|---|---|---|
| 1 | Stage | Which project stage is this process description for? | Basic / FEED (Recommended) · Conceptual · Detailed / IFC · Operating manual |
| 2 | Input mode | What should the PD be built from? | Enrich the attached draft · Generate from the Aspen Plus case · Generate from the PID Knowledge Graph · Generate from the JSON process graph · Draft + model (the graph or the Aspen case used to check and fill) · Write from scratch with me |
| 3 | Gaps | How should missing data (tags, values, topics) appear in the issued document? | Show as HOLD/TBC with Annex A register (Recommended) · Clean issue: hide gaps, internal gap register sent separately |
| 4 | Scope | How far should the PD go beyond the source data? | Complete: full template, added rationale and chemistry (Recommended) · Available data only: no expansion, empty sections dropped |

Rules for the card:
- First, look at what was attached, and put the option that matches it first in question 2 (a .docx → "Enrich the attached draft"; a .bkp, .apwz or .apw → "Generate from the Aspen Plus case"; a pid-to-kg `graph.json` (it has `schema_version`, `nodes` and `edges`, with node types such as `Equipment`, `PipeSegment`, `ControlLoop`) or a pid-to-kg work folder → "Generate from the PID Knowledge Graph"; any other graph .json → "Generate from the JSON process graph"). Question 2 offers at most four options, so drop the ones nothing was attached for.
- A `.apw` is binary and cannot be read. If that is all there is, say so in the same message as the card and ask for a `.bkp` or `.apwz` (`references/aspen-extraction.md` has the one-line export command). Do not wait for it to start - ask the other three questions anyway.
- Skip a question only when the user's message already answers it ("issue it clean" answers 3; "FEED stage" answers 1; "only what we have" answers 4). If all four are answered, show no card.
- Questions 3 and 4 are independent. A clean issue with available data only is a valid combination. Make this clear in the descriptions: "Clean issue" = gaps hidden but not filled; "Available data only" = nothing added that the source doesn't state.
- Ask once. Don't follow up with more option questions; settle anything else (metadata, ambiguous source values) through HOLDs/TBCs or the review findings.
- Document metadata (project, client, organisation, logo, style) is not on the card. It is collected in Step 0B.
- If `AskUserQuestion` is not available, ask the same four questions in one short plain-text message. If nobody is there to answer (scheduled or unattended run), use the defaults (BAS, show, complete), state them in the first line of the reply, and still author the source with spans so the other variants can be built later without rewriting.
- After delivering, offer the other issue variants in one line (they come from the same source with one command each).

## Step 0B: Collect the project details (always, right after the card)
The skill is not tied to any company. Every name, number and logo on the cover, header and footer comes from the user. Never fill these from your own guess, from an earlier project, or from a company name you have seen elsewhere.

1. First pull whatever the source already states: the draft's cover and title block, the graph `meta`, or the Aspen case title. Anything found there is pre-filled; show it so the user can correct it.
2. Then ask for the rest in **one** short plain-text message (a list the user can answer in one reply). Ask only for what is still missing:

| Field (`meta` key) | Ask as | If not given |
|---|---|---|
| `project` | Project name | `TBA` |
| `projectNo` | Project number | left out |
| `client` | Client / owner | `TBA` |
| `site` | Site or plant location | left out |
| `unit`, `unitNo` | Unit or system name, and unit number | `TBA` for the name, number left out |
| `docNo` | Document number | `TBA` |
| `rev`, `date`, `purpose` | Revision, issue date, purpose of issue | `A`, today, `Issued for Review` |
| `company` | Organisation preparing the document (shown in the header, cover and footer) | left out - no organisation name anywhere |
| `companyLine` | Optional footer line (offices, website) | left out |
| `logo` | A logo file (PNG or JPEG) to put on the cover and header | no logo |
| `revisions[]` prepared / checked / approved | Names or initials for the revision table | blank |
| `confidentiality` | Footer notice | `Confidential - prepared for <client>` when a client is given |
| `style` | Document style: `classic`, `modern`, `minimal` or `technical` (see Step 3), or their own theme file | `classic` |

3. Ask once, together with nothing else. If the user does not answer a field, use the "If not given" column and carry on; do not ask again. `TBA` values are dropped automatically in a clean issue.
4. If nobody is there to answer (unattended run), use only what the source states plus the defaults above, and list the missing fields in the first line of the reply.
5. Use the logo only as the file the user gave. Never draw, recreate, fetch or substitute a logo.

### Issue options (two independent switches; defaults in bold)
| Switch | Values | Effect on the issued document |
|---|---|---|
| **Gap markers** | **`show`** / `hide` | `show`: HOLD, TBC and INF tags in the text and Annex A register. `hide` (a "clean issue"): no tags, no annex, no "TBA" or "xxx". Missing tags, values and topics are written around silently, and the gap list goes to a separate internal register file. |
| **Scope** | **`complete`** / `available` | `complete`: full template for the stage. Missing topics get headings, and design rationale, chemistry and inferences are added. `available`: only what the source data states. No added sections, rationale, chemistry knowledge or inferences, and sections with no data are left out. |

The card answers set these switches: question 3 → `--markers`, question 4 → `--scope`. Phrases in the user's message that pre-answer them: "issue clean", "no holds", "don't mention missing data" → `hide`; "only what we have", "available data only", "don't expand", "don't add anything" → `available`. Always author **one** source file with spans (`writing-rules.md` §8), so the same source produces any variant without rewriting.

A clean issue hides gaps; it never fills them. No value, tag or statement is invented to make the text read complete. In your reply, always tell the user what a clean issue left out, especially any safety, relief or control content. The internal register goes with the reply.

## Step 1: Read the references you need
- Always: `references/structure.md` (master TOC + depth matrix) and `references/writing-rules.md` (paragraph pattern, tags, control phrasing, markers, focus points).
- PID Knowledge Graph mode: also `references/pidkg-input.md`, then `references/graph-reasoning.md`.
- JSON graph mode: also `references/graph-reasoning.md` (statement levels, HOLD policy, motif library, ordering).
- Aspen mode: also `references/aspen-extraction.md` (file formats, what the case can and cannot tell you, how to review the findings).

## Step 2A: JSON graph mode
1. Run the deterministic analysis:
   ```bash
   python3 scripts/analyze_graph.py <graph.json> -o analysis.json --md analysis.md
   ```
   It validates the graph, classifies nodes, splits sections, orders them along the main product path, finds recycles and terminals, and lists **candidate** inferences with motif ID, confidence and evidence.
2. Read `analysis.md`. **Review every candidate inference.** The script matches patterns; you are the engineer. Reject or downgrade any inference that the attributes, names or other evidence contradict, and merge duplicates. Upgrade M → H only when a stated attribute settles the question. Anything left with two readings becomes a HOLD.
3. Graph findings (dangling lines, untagged equipment, loops without a final element) are reported to the user. They are not written around in the text.
4. Draft each section with the paragraph pattern: **from → into → what happens → why → conditions → control and destinations**. Stated attributes go in plain text, accepted inferences get `[INF-H-nn]`/`[INF-M-nn]`, and gaps get `[HOLD-nn: …]`.
5. Topics the graph can never give (chemistry, design capacity, operating window, product specs, rationale for choices, start-up, alternative modes, relief cases, trip set points) are always HOLDs unless the user supplied them. Still write the heading.

## Step 2D: PID Knowledge Graph mode
A PID Knowledge Graph is what the [pid-to-kg](https://github.com/ScottDuncanAI/PID-to-Knowledge-Graph) skill builds when it reads P&ID drawings. Convert it to the process graph, then carry on exactly as in Step 2A.
1. Convert. Point the script at `kg/graph.json`, at the pid-to-kg work folder, or at its `extract/` folder of per-sheet readings:
   ```bash
   python3 scripts/convert_pidkg.py <work/plant | graph.json> -o graph.json --md conversion.md
   python3 scripts/analyze_graph.py graph.json -o analysis.json --md analysis.md
   ```
2. Read `conversion.md` and report its **reader issues** (unmatched off-page connectors, unreadable areas, QA errors) to the user. They are reading problems in the drawings, not process facts.
3. Then follow Step 2A from point 2. `references/pidkg-input.md` lists what the converter keeps, what it folds away, and the analyser readings to correct by hand (reflux, reboiler return and minimum-flow lines are reported as recycles).
4. The knowledge graph is machine-read from drawings. Say so in Section 1, cite the drawing numbers and revisions from `meta.drawings`, and carry a HOLD for confirmation against the issued P&IDs. Drawing data the reader recorded (sizes, design conditions, materials, fail positions, set pressures, alarms) is stated in plain text and attributed to the drawings.

## Step 2B: Draft enrichment mode
1. Extract the text (`pandoc -t markdown draft.docx` or `pdftotext -layout draft.pdf`).
2. Map every paragraph of the draft onto the master TOC. Keep the user's facts and wording where they are correct. Enrich, don't replace.
3. Apply `writing-rules.md` §7 in order: restructure → normalise → fill gaps from evidence → add missing stage topics as HOLDs → flag problems.
4. If a graph JSON or PFD/equipment list is also provided, use it to check completeness (every equipment item mentioned, tags correct) and to fill gaps with INF markers.
5. Treat struck-through text as superseded: use it only to check the live text (a caveat or tag that was dropped). Treat reviewer comments in the draft as instructions to resolve, or carry them into HOLDs that cite the comment.
6. Check any mass balance arithmetically before rewriting. Report closures and discrepancies; never "fix" the user's numbers silently.
7. Collect problems in a **review findings** list: contradictions, tag mismatches, vague limits, duplicated passages, missing equipment, and safety statements without a source. Each finding gives its location and a suggested fix.

## Step 2C: Aspen Plus case mode
1. Run the deterministic analysis. It accepts `.bkp`, `.apwz`, `.zip` and `.inp`:
   ```bash
   python3 scripts/analyze_aspen.py <case.apwz> -o analysis.json --md analysis.md
   ```
   It reads connectivity, block specifications, converged stream results, duties,
   utilities, reaction stoichiometry and the run status, then classifies the blocks,
   splits and orders the sections, finds recycles and open ends, and lists candidate
   inferences and model findings. A `.apw` is binary and is refused with the export
   command to run instead.
2. Read `analysis.md` before anything else. **Check the duty sanity first**: pick one
   steam-heated block and confirm its duty against its utility flow, as
   `aspen-extraction.md` explains. If that fails, stop - every duty is wrong.
3. **Review every candidate inference.** The script reads the model; you are the
   engineer. A `Sep` block with fixed splits does not say what equipment it is, and a
   `Heater` may be standing in for a crystalliser. Reject anything the specifications
   contradict, downgrade anything with two readings to a HOLD, and never let a specified
   recovery be written as a calculated one.
4. **Report the findings to the user in your reply**, not only in the document. Open
   ends, deactivated design specs, crossed outlets, inactive blocks and undeclared Henry
   components change what the model means. Say which ones you worked around and how.
   Never silently correct the user's model in the text.
5. Draft each section with the paragraph pattern: **from → into → what happens → why →
   conditions → control and destinations**. Converged values go in as plain text and are
   attributed to the case in Section 1 and Section 2. Accepted inferences get
   `[INF-H-nn]`/`[INF-M-nn]`; gaps get `[HOLD-nn: …]`.
6. Equipment identifiers are the **simulation block identifiers**, not plant tags. Say so
   once in Section 1 and carry a HOLD for the tag assignment. Never invent a plant tag.
7. Topics the case can never give - plant tags, PFD and P&ID numbers, line numbers,
   instruments and control loops, relief and trips, sparing, materials, sizing,
   residence times, start-up, shutdown, turndown, SIP and CIP - are always HOLDs unless
   the user supplied them. Still write the heading.
8. State the capacity basis explicitly. A case often runs one section at full rate and
   another at part rate, or dumps most of a stream to an open end. Check the splits
   before quoting any capacity, and say in Section 2 what each figure refers to.

## Step 3: Assemble the content JSON and build the Word file
Write `content.json` in the schema documented at the top of `scripts/build_docx.js`. `assets/example_content.json` is a complete worked example, made from `assets/sample_graph.json`. `assets/example_source_with_spans.json` is a draft-enrichment source authored with gap and expansion spans, which builds all four issue variants. Then:
```bash
node scripts/build_docx.js content.json "<DocNo> Process Description Rev <X>.docx" [--style <name>] [--theme my-theme.json] [--logo logo.png]
```
- The builder adds the page header (logo or organisation name if given, title, project, doc no/rev/page), the cover with the project information and revision tables, the revision history, a TOC, auto-numbered headings, and **Annex: HOLD and inference register** built from `register`.
- Put the Step 0B answers in `meta`. `meta.logo` is a path relative to `content.json`; `--logo` overrides it.
- Styles live in `scripts/themes.json`: `classic` (navy and grey, Calibri; default), `modern` (teal, Segoe UI, light tables), `minimal` (black and grey, Arial, prints cleanly in mono), `technical` (Cambria serif body, slate and copper). Choose with `meta.style` or `--style`. A user's house style goes in a theme file with the same keys, passed with `--theme`.
- Spell the organisation, client and project names exactly as the user gave them.
- Write markers in authoring form and let the helper number them in document order and build the register: `{HOLD: what is missing | Owner}`, `{TBC: why unconfirmed | Owner}`, `{INF-M: statement || evidence}`. To cite one again, give it a key (`{HOLD#purge: …}`) and refer to it with `{@purge}`. Wrap gap-dependent text in `<< >>` and added (non-source) content in `[[ ]]`, as `writing-rules.md` §8 explains. Then run:
  ```bash
  python3 scripts/number_markers.py source.json content.json [--markers hide] [--scope available] [--register-out gaps.json]
  # clean issue: also build the internal register  ->  node scripts/build_docx.js gaps.json "<name> - internal gap register.docx"
  ```
  In hide mode the script refuses INF-M statements outside `<< >>`, because they would read as confirmed fact. Confirm them with the user, move them into a gap span, or pass `--allow-inferred` only if the user accepts them.
- If the user's draft was a .docx they want edited in place, edit that file instead (docx skill: unpack → edit XML → add review findings as Word comments) and keep their template.

## Step 4: Check before delivering
First run the consistency checker, and fix everything it reports before building:
```bash
python3 scripts/check_pd.py content.json [--analysis analysis.json]
```
It catches markers with no register row, register rows nothing refers to, marker numbers out of order, tags in the text that are not in the graph, and graph equipment never mentioned.

Then render and look at the pages:
```bash
python3 <docx-skill>/scripts/office/soffice.py --headless --convert-to pdf out.docx && pdftoppm -jpeg -r 70 out.pdf pg
```
Then run the focus-point checks in `writing-rules.md` §5 against the final text:
- Every equipment node, PFD item or Aspen block is mentioned at least once (compare against `analysis.json` sections, or the equipment list).
- Every tag in the text exists in the source. In Aspen mode that means every identifier is a block in the case, and no plant tag has been invented.
- No number appears in the text that is not in the source.
- No safety statement goes beyond what the source states.
- Each stream is described once, and each marker has a register row.

## Step 5: Reply
Send the .docx. **Open the reply by restating the notice in one sentence**: the document is a draft for engineering review only, not to be used or handed to a client until a qualified engineer has reviewed and revised it. Then give one line on what it covers, the counts (sections, HOLDs, INF-M items awaiting confirmation), the graph findings or review findings the user must act on, and your stage assumption if you made one. Don't repeat the document's content.

## Domain notes (apply when relevant)
- **Phosphoric acid / phosphate**: chemistry must name the attack reaction, the calcium sulfate hydrate formed (DH/HH/HDH), and the fate of fluorine (HF/SiF₄ to the scrubber, H₂SiF₆ recovery) and of impurities (Fe, Al, Mg, Cd). Filtration describes the counter-current wash sequence. Off-gas describes the fluorine scrubbing and stack.
- **FRP / non-metallic equipment**: state materials of construction only if they are given. Rationale (corrosion, cost) is stated only when the user provides it.
- **Fermentation**: sterility (SIP/CIP), aeration/agitation, seed train, batch/fed-batch cycle belong under operating modes. In an Aspen case the fermenters are usually lumped stoichiometric reactors: give the stoichiometry and conversion from the case, and treat vessel count, cycle and scheduling as HOLDs.