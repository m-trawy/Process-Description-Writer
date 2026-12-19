# Process Description skill — handoff

**Status:** working, in use
**Last updated:** 19 December 2026 (Rev B: company-neutral styling, project-details intake, PID Knowledge Graph input)

This document is for whoever picks the skill up next — to run it, to change it, or to
extend it. It covers what the skill does, the method behind it, the workflow, the
architecture, and where the seams are.

---

## 1. What this is

A Claude skill that produces a **process description** — the narrative document that sits
in a basic engineering, FEED or BEP package and explains how a plant works, section by
section, from feed to product.

It is not a template filler. A process description is rejected for predictable reasons:
missing equipment, missing or wrong tags, vague limits, invented numbers, and safety
statements nobody can trace. The skill is built to avoid those specific failures, and the
rules in `references/writing-rules.md` come from a survey of 15 industry PDs recorded in
`references/survey.md`.

**Output:** a Word document in the user's own name and style — cover with the project
details they gave, revision table, revision history, table of contents, auto-numbered
headings, and an annex registering every open point. Nothing company-specific is built in.

---

## 2. Features

| Feature | What it does |
|---|---|
| Four input modes | Enrich a draft the user already has; generate from a P&ID / Plant-as-Code graph JSON; generate from a PID Knowledge Graph (pid-to-kg); generate from an Aspen Plus case |
| PID Knowledge Graph reading | Converts pid-to-kg's `graph.json` (or its per-sheet readings) into the process graph: kept items, lines through valves, fittings and off-page connectors, loops and cascades, interlocks, reader issues |
| Aspen Plus case reading | Reads `.bkp`, `.apwz` and `.inp` directly: connectivity, block specifications, converged stream results, duties, utilities, reaction stoichiometry, run status |
| Stage-aware depth | Four stages (CON, BAS, DET, OPS) with a depth matrix that decides which sections appear and how far each goes |
| Two issue switches | Gap markers shown or hidden; scope complete or available-data-only. Four issue variants from one authored source |
| Marker and register system | `HOLD`, `TBC` and `INF` markers numbered automatically in document order, with a matching annex register |
| Model-quality findings | The Aspen analyser reports open ends, deactivated design specs, inactive blocks, mass imbalances, undeclared Henry components, utility inconsistencies |
| Consistency checking | A checker catches markers with no register row, orphan register rows, out-of-order numbering, tags not in the source, and source equipment never mentioned |
| Project details intake | Project, client, site, unit, document number, organisation, logo and style collected once from the user (Step 0B); nothing invented |
| Draft notice | Every Word file carries a fixed notice on the cover and in the footer: AI-assisted draft, not to be used or handed to a client until a qualified engineer has reviewed and revised it; Claude restates it on delivery |
| Styles | Four built-in styles in `scripts/themes.json` (classic, modern, minimal, technical) or a custom theme file; optional user-supplied logo |

---

## 3. Methodology

### 3.1 Where the rules come from

`references/survey.md` records a survey of 15 industry process descriptions — what the
good ones did and what got the weak ones rejected. Every rule in `writing-rules.md` traces
back to it. **When changing a rule, update the survey reference too**, or the next person
will not know why the rule exists.

### 3.2 Structure and depth

`references/structure.md` holds the master table of contents and a depth matrix across the
four stages:

| Code | Stage | Character |
|---|---|---|
| `CON` | Conceptual / TEA / licensor overview | 3–8 pages. Function and rationale. Tags optional. |
| `BAS` | Basic engineering / BEP / FEED **(default)** | 8–25 pages. Tags throughout, key operating conditions, main control loops. |
| `DET` | Detailed / IFC system description | Adds line numbers, valve and instrument tags, PSV set points, drains and vents. |
| `OPS` | Operating manual chapter | Adds process variables and their effect, trips and alarms, sequences. |

Sections 1 to 10 plus annexes. Each section carries a note on what it must contain, and
the matrix marks each as required, optional or not applicable per stage. Process-type
adaptations cover solids handling, batch, hydrometallurgy, fermentation and utility
systems.

### 3.3 The paragraph pattern

Every flow paragraph follows the same shape, which is what makes a PD readable and
checkable:

> **from → into → what happens → why → conditions → control and destinations**

The "why" is the part that separates a usable PD from a stream table in prose. State why
a step exists, not only that it happens.

### 3.4 Markers

Written in authoring form; numbered automatically in document order:

| Authoring form | Meaning |
|---|---|
| `{HOLD: what is missing \| Owner}` | Information that does not exist yet |
| `{TBC: why unconfirmed \| Owner}` | Information that exists but is unconfirmed |
| `{INF-M: statement \|\| evidence}` | A medium-confidence inference, to be confirmed |
| `{HOLD#key: …}` then `{@key}` | Cite the same marker again later |

### 3.5 The two issue switches

Both default to the first value. They are independent — a clean issue with available data
only is valid.

| Switch | Values | Effect |
|---|---|---|
| Gap markers | `show` / `hide` | `show`: markers in the text plus Annex A. `hide` (clean issue): no markers, no annex, gaps written around silently, register delivered separately as an internal file |
| Scope | `complete` / `available` | `complete`: full template for the stage, added rationale and chemistry. `available`: only what the source states, empty sections dropped |

**A clean issue hides gaps; it never fills them.** No value, tag or statement is invented
to make the text read complete. Always tell the user what the clean issue left out —
especially any safety, relief or control content.

### 3.6 Span authoring — the key idea

The source is authored **once**, with spans, and all four issue variants are generated
from it without rewriting:

| Span | Meaning | Removed when |
|---|---|---|
| `<< … >>` | Gap-dependent text | markers are hidden |
| `[[ … ]]` | Added content, not stated by the source | scope is available-data-only |

The discipline that makes this work: **every sentence must read correctly both with and
without its spans.** Write so that removing a gap span leaves grammatical, true prose —
not a dangling clause. `writing-rules.md` §8 covers this with examples.

In hide mode the numbering script refuses `INF-M` statements that sit outside a gap span,
because they would read as confirmed fact. Confirm them with the user, move them inside a
span, or pass `--allow-inferred` only if the user accepts them.

### 3.7 Reading an Aspen case

`references/aspen-extraction.md` is the full reference. The essentials:

| Format | Usable |
|---|---|
| `.bkp` | Yes, directly — plain text keyword language, carries results if saved after a run |
| `.apwz` | Yes — the analyser reads the `.bkp` held inside the archive |
| `.inp` | Partly — connectivity and specifications, no results |
| `.apw` | No — binary. Ask for a `.bkp` export |

Two traps that will silently corrupt everything downstream if missed:

- **Duty units.** Aspen stores duty in cal/s for a kcal-based unit set. The analyser
  converts at 4.184e-6 MW per cal/s. Always sanity-check one duty against its utility
  flow before quoting any: a steam duty of Q MW needs roughly `Q × 3600 / 2.2` kg/h of
  low pressure steam. If that does not come out, the unit set differs and every duty is
  wrong by the same factor.
- **Component order.** Stream results are four blocks of `n` values followed by scalars,
  so everything depends on `n`. Component names can contain brackets and quotes —
  `"NH4)2SO4"` is real — and a naive parse truncates the list, shifting every composition
  without any error. The analyser self-calibrates by checking the mass slice sums to the
  stored total, and warns if it had to correct `n`. **If that warning appears, stop and
  look.**

**What a case gives you that a graph cannot:** real flows, compositions, temperatures,
pressures, duties, utility consumption, stoichiometry and conversion.

**What it can never give, so these stay HOLDs:** plant tag numbers (block IDs are
simulation identifiers, not plant tags), PFD and P&ID numbers, line numbers, instruments
and control loops, relief and trips, sparing, materials, sizing, residence times,
start-up, shutdown, turndown, SIP and CIP.

**Watch the modelling shorthand.** Aspen models are built to close a balance, not to
describe a plant. A `Sep` block with fixed splits may be a centrifuge, a filter or a
crystalliser — the case does not say. Describe the function you can defend from the
connectivity and the specification, and make the equipment type a HOLD rather than
inventing one. Where a split fraction is a specified recovery rather than a calculated
one, say so.

---

## 4. Workflow

```
Step 0  Options card          four questions, once, before reading anything
Step 0B Project details       one plain message for project, client, organisation, logo, style
Step 1  Read references       structure.md + writing-rules.md, plus the mode's own
Step 2  Analyse the source    2A graph JSON | 2B draft | 2C Aspen case | 2D PID Knowledge Graph
Step 3  Author source.json    spans and markers; then number, then build
Step 4  Check                 consistency checker, render, focus-point checks
Step 5  Reply                 deliver, report findings, state assumptions
```

### Step 0 — options

One `AskUserQuestion` card, four questions in this order: **stage**, **input mode**,
**gaps**, **scope**. Recommended defaults first. Put the option matching what was attached
first in question 2. Skip any question the user's message already answered; if all four
are answered, show no card. Ask once — settle anything else through HOLDs or the review
findings. On an unattended run, use the defaults (BAS, show, complete) and say so in the
first line of the reply.

### Step 0B — project details

The cover, header and footer carry only what the user gives: project, project number,
client, site, unit, document number, revision, organisation name and footer line, logo
file, signatories and style. Pre-fill from the source, ask once for the rest in one plain
message, default anything unanswered (`TBA` or left out). Never fill these from guesswork
or an earlier job.

### Step 2D — PID Knowledge Graph

```bash
python3 scripts/convert_pidkg.py <work/plant | graph.json> -o graph.json --md conversion.md
```

Then Step 2A on the converted graph. `references/pidkg-input.md` explains the mapping and
the analyser readings to correct by hand on drawings read back into a graph.

### Step 2A — graph JSON

```bash
python3 scripts/analyze_graph.py <graph.json> -o analysis.json --md analysis.md
```

Validates, classifies nodes, splits and orders sections, finds recycles and terminals,
and proposes inferences with motif ID, confidence and evidence.

### Step 2B — draft enrichment

Extract with `pandoc -t markdown draft.docx` or `pdftotext -layout draft.pdf`. Map every
paragraph onto the master TOC. Keep the user's facts and wording where correct — enrich,
do not replace. Check any mass balance arithmetically before rewriting; report
discrepancies, never silently "fix" the user's numbers. Collect problems in a review
findings list with location and suggested fix.

### Step 2C — Aspen case

```bash
python3 scripts/analyze_aspen.py <case.apwz> -o analysis.json --md analysis.md
```

Then, in order: check the duty sanity; review every candidate inference; **report the
model findings to the user in the reply, not only in the document**; state the capacity
basis explicitly, because a case often runs one section at full rate and another at part
rate, or sends most of a stream to an open end.

### Step 3 — author and build

```bash
python3 scripts/number_markers.py source.json content.json \
        [--markers hide] [--scope available] [--register-out gaps.json]
node    scripts/build_docx.js content.json "<DocNo> Process Description Rev <X>.docx"
# clean issue: also build the internal register
node    scripts/build_docx.js gaps.json "<name> - internal gap register.docx"
```

### Step 4 — check

```bash
python3 scripts/check_pd.py content.json [--analysis analysis.json]
```

Then render and look at the pages, and run the focus-point checks from
`writing-rules.md` §5:

- every equipment node, PFD item or Aspen block is mentioned at least once
- every tag in the text exists in the source, and no plant tag has been invented
- no number appears in the text that is not in the source
- no safety statement goes beyond what the source states
- each stream is described once, and each marker has a register row

### Step 5 — reply

Send the document. One line on what it covers, the counts, the findings the user must act
on, and the stage assumption if one was made. Do not repeat the document's content. Offer
the other issue variants in one line — they come from the same source with one command.

---

## 5. Architecture

```
SKILL.md                      the instructions Claude follows; the entry point
references/
  structure.md                master TOC + depth matrix by stage
  writing-rules.md            paragraph pattern, tags, control phrasing, markers, spans
  survey.md                   the 15-PD survey the rules derive from
  graph-reasoning.md          statement levels, HOLD policy, motif library (graph mode)
  aspen-extraction.md         file formats, duty units, component order, findings (Aspen mode)
  pidkg-input.md              PID Knowledge Graph mapping and corrections (pid-to-kg mode)
scripts/
  analyze_graph.py            graph JSON  -> analysis.json / analysis.md
  analyze_aspen.py            Aspen case  -> analysis.json / analysis.md
  convert_pidkg.py            pid-to-kg graph.json or page readings -> graph JSON
  number_markers.py           source.json -> content.json (+ gaps.json)
  check_pd.py                 consistency checks on content.json
  build_docx.js               content.json -> styled .docx
  themes.json                 the built-in styles (colours, fonts, heading treatment)
assets/
  sample_graph.json           worked example input
  example_content.json        worked example built from sample_graph.json
  example_source_with_spans.json   a source authored with spans; builds all four variants
tests/
  run_all.py                  runs every worked example through the whole chain
  pidkg_c201/                 C-201 depropanizer: AI P&ID Generator drawings read by pid-to-kg
  pidkg_synthetic/            hand-written graph.json exercising the graph.json reader
```

### Data contracts

```
PID KG ─ convert_pidkg.py ─┐
                 ┌─ analyze_graph.py ─┐
source material ─┤                    ├─> analysis.json ──> (Claude authors)
                 └─ analyze_aspen.py ─┘                            │
                                                                   v
                                          source.json  (spans + authoring-form markers)
                                                                   │
                                                      number_markers.py
                                                           │        │
                                                   content.json   gaps.json
                                                           │        │
                                                     check_pd.py    │
                                                           │        │
                                                      build_docx.js │
                                                           │        │
                                                        PD .docx   register .docx
```

**`analysis.json`** — both analysers emit the same shape, so the rest of the chain does
not care which produced it: `findings`, `nodes`, `sections`, `order`, `terminals`,
`recycles`, `inferences`. The Aspen analyser adds `streams`, `duties`, `utilities`,
`chemistry`, `run` and `disabled`, which a graph cannot carry.

**`source.json`** — `meta`, `revisions`, `history`, `blocks[]`. Block types the builder
understands: `h1`, `h2`, `p`, `bullets`, `numbered`, `table`, `equation`, `note`,
`pagebreak`. Markers and spans live inside `text` values.

**`content.json`** — the same shape with markers numbered and spans resolved, plus a
`register` array. This is the builder's input. `assets/example_content.json` is a complete
worked example.

---

## 6. Dependencies

| Runtime | Version used | Needed for |
|---|---|---|
| Python | 3.13 (3.8+ is enough) | the analysers, numbering and checking — **standard library only** |
| Node.js | 22 | `build_docx.js` |
| npm `docx` | — | the only third-party dependency in the whole skill |

Optional, for Step 4 rendering: LibreOffice (`soffice`) to convert to PDF, and
`pdftoppm` to rasterise pages for visual review. Optional, for Step 2B: `pandoc` and
`pdftotext`.

```bash
npm install
# python needs nothing installed
```

---

## 7. Setting it up as a Claude Code project

1. Clone the repo.
2. `npm install` — the only install step.
3. Make the skill visible to Claude Code. Either keep the repo as the skill folder:

   ```bash
   mkdir -p ~/.claude/skills
   ln -s "$(pwd)" ~/.claude/skills/process-description
   ```

   or, to scope it to one project, link it into that project's `.claude/skills/` instead.
4. `CLAUDE.md` in the repo root carries the working conventions for Claude Code — read it
   before changing anything.

The repo root **is** the skill folder: `SKILL.md` sits at the top level, with
`references/`, `scripts/` and `assets/` beside it. That means the same checkout serves as
both the development repo and the installed skill, with no build or copy step.

---

## 8. Git conventions

| Path | Committed |
|---|---|
| `SKILL.md`, `references/`, `scripts/`, `assets/` | Yes — these are the skill |
| `assets/` worked examples | Yes — they are the regression tests |
| `*.docx`, `analysis.json`, `content.json`, `gaps.json`, `source.json` at root | No — working output, see `.gitignore` |
| `node_modules/`, `__pycache__/` | No |

Suggested branch naming: `rules/<what>` for changes to the writing rules or structure,
`analyser/<what>` for the extraction scripts, `builder/<what>` for the Word builder.

**Commit the survey alongside a rule change.** A rule with no traceable origin is the
thing this skill exists to prevent in its own output; the same applies to its source.

---

## 9. Extending it

| To add | Where | Watch for |
|---|---|---|
| A new stage | `references/structure.md` depth matrix, and the Step 0 card in `SKILL.md` | The matrix drives which sections appear; adding a column is not enough on its own |
| A new process-type adaptation | `references/structure.md` §Process-type adaptations, plus a domain note in `SKILL.md` | Keep domain notes short and specific — they are read every run |
| A new inference motif | `analyze_graph.py` motif library, or the motif section of `analyze_aspen.py` | Give it an ID, a confidence and evidence. Never emit `H` confidence for something a stated attribute does not settle |
| A new model finding | the `find(...)` calls in `analyze_aspen.py` | Phrase it as an observation with its evidence, not as a correction. The user owns the model |
| A new input mode | a new `analyze_*.py` emitting the same `analysis.json` shape, a new Step 2x in `SKILL.md`, a reference file, and an option on the Step 0 card | The shared `analysis.json` contract is what keeps the rest of the chain unchanged |
| A new document style | `scripts/themes.json` | Every theme must carry every key; use fonts Word ships with, so the file looks the same everywhere |
| A new block type in the document | `build_docx.js` block dispatch, and the schema note at the top of that file | `check_pd.py` and `number_markers.py` both walk blocks — check they handle it |

---

## 10. Known limitations

- **`VFRAC-HOT` and similar keyword inference.** Where the skill writes or reads Aspen
  keywords that do not appear in the user's own file, treat them as inferred until proven
  against a real case.
- **Section splitting is a starting point.** Both analysers cluster equipment around major
  items and order them topologically. Neither knows how the plant is operated. Merge
  sections that are one function — a sterilisation train is one section, not three — and
  split any whose narrative would run past two pages at BAS.
- **`.inp` and un-run `.bkp` files carry no results.** Check `run.datetime` and whether
  `streams` came back populated. Without results every flow, temperature and duty becomes
  a HOLD.
- **The Aspen analyser reads; it does not validate thermodynamics.** A converged case can
  still be physically wrong. The findings catch structural problems, not modelling
  judgement.
- **Regression tests are end-to-end only.** `npm test` (`tests/run_all.py`) runs every worked
  example through the chain and compares the PID Knowledge Graph conversions exactly; there
  are no unit tests and no check of the prose itself.
- **PID Knowledge Graph mode inherits the analyser's blind spots.** Reflux, reboiler return
  and minimum-flow lines come out as recycles, and sectioning around a column is poor; the
  writer corrects these by hand (`references/pidkg-input.md`). The C-201 readings were made
  from an earlier drawing revision than the PDF beside them, so the PD lacks PIC-201,
  TIC-207 and the trips that the current drawing and `model.json` show.

---

## 11. Validating a change

Before committing a change to any script, run `npm test` (or `python3 tests/run_all.py`).
It runs the steps below on every worked example and stops at the first failure. By hand:

```bash
python3 scripts/analyze_graph.py assets/sample_graph.json -o /tmp/a.json --md /tmp/a.md
python3 scripts/number_markers.py assets/example_source_with_spans.json /tmp/c.json \
        --register-out /tmp/g.json
python3 scripts/check_pd.py /tmp/c.json
node    scripts/build_docx.js /tmp/c.json /tmp/out.docx
```

Then the same with `--markers hide` and with `--scope available`, which exercises the span
resolution — that is where regressions hide.

For the Aspen analyser, run it against a real case and check three things: the component
count warning does not appear, one duty reconciles against its utility flow, and the
findings list contains nothing obviously absurd.
