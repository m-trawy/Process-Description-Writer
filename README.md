# Process Description Writer

By Mohamed El Trawy ([@m-trawy](https://github.com/m-trawy)).

> **Draft output only.** Nothing this skill produces may be used or given to a client until
> a qualified engineer has reviewed and revised it. See [Disclaimer](#disclaimer).

**Hand over a draft, a P&ID graph, a PID Knowledge Graph or an Aspen Plus case, and get a
process description that says how the plant works, names every item by its tag, and lists
every gap instead of filling it.**

<p align="center"><a href="docs/process-description-skill.mp4"><img src="docs/process-description-skill.gif" width="480" alt="Animation: a P&amp;ID is read node by node while the process description is written beside it"></a></p>

<p align="center"><em>P&amp;ID in, process description out (25 s; click for the full-resolution video). The branding in the animation is the author's own example: the skill adds no company name, logo or style of its own.</em></p>

[![Two pages of the C-201 depropanizer process description](docs/example-pages.png)](examples/c201/C-201%20Process%20Description.pdf)

*Cover and Section 4 of the [C-201 depropanizer example](examples/c201/), written from a
P&ID set that was drawn by the [AI P&ID Generator](https://github.com/ScottDuncanAI/AI-PID-Generator)
and read back by [PID-to-Knowledge-Graph](https://github.com/ScottDuncanAI/PID-to-Knowledge-Graph).*

`process-description` is a Claude skill that writes the process description (PD) of a
basic engineering, FEED or BEP package: the narrative that follows the material from feed
to product, section by section, and explains why each step is there. It:

- **Reads four kinds of source.** A draft PD you already have (Word, PDF or text), a P&ID
  or Plant-as-Code process graph (JSON), a PID Knowledge Graph made from P&ID drawings, or
  an Aspen Plus case (`.bkp`, `.apwz`, `.inp`) with its converged results.
- **Writes to a standard structure.** Ten sections plus annexes, with a depth matrix for
  four project stages: conceptual, basic/FEED, detailed and operating manual.
- **Never invents a number, a tag or a safety statement.** Anything the source doesn't
  give becomes a numbered HOLD, TBC or INF marker, listed in an annex register.
- **Issues four ways from one source.** Show the gaps or issue it clean, and keep to the
  available data or complete the template. A clean issue hides gaps; it never fills them.
- **Reports what it found.** Missing equipment, tag mismatches, open ends in the model,
  unmatched off-page connectors and mass balance discrepancies come back as findings, not
  silent fixes.
- **Uses your name, not ours.** Project, client, document number, organisation and logo
  are asked for once and spelled exactly as you give them, in one of four styles or your
  own.

Ask for things like *"write the process description for this unit"*, *"clean up this
draft PD"*, *"write the PD from this simulation"* or *"describe the process on these
P&IDs from the knowledge graph"*.

It builds on two other projects. The PID Knowledge Graph input reads the output of Scott
Duncan's [PID-to-Knowledge-Graph](https://github.com/ScottDuncanAI/PID-to-Knowledge-Graph),
and the test case uses a P&ID set from his [AI P&ID Generator](https://github.com/ScottDuncanAI/AI-PID-Generator).

## Quick start

You need [Claude Code](https://claude.com/claude-code), Python 3.8 or later and Node.js 18
or later. No programming is needed to use the skill.

1. **Download.** Clone this repository, or download it as a ZIP and unpack it.
2. **Install.** In the folder, run `npm install` once (the Python side needs nothing).
   Then make the skill visible to Claude Code by linking the folder into your skills folder:

   | System | Command |
   |---|---|
   | macOS / Linux | `ln -s "$(pwd)" ~/.claude/skills/process-description` |
   | Windows (PowerShell, as admin) | `New-Item -ItemType SymbolicLink -Path "$HOME\.claude\skills\process-description" -Target (Get-Location)` |

   To use it in one project only, link it into that project's `.claude/skills/` instead.
3. **Add your source.** Put the draft, graph, knowledge graph (`work/<plant>/kg/graph.json`
   or the whole pid-to-kg work folder) or Aspen case in your working folder.
4. **Ask in plain words.**
   > Write the process description for the depropanizer from the knowledge graph in work/c201.

   Claude asks four questions on one card (stage, source, gaps shown or hidden, full or
   available-data scope), then one short message for the project details: project and
   client names, unit, document number, your organisation, a logo file and the style.
   Anything you leave out becomes `TBA` or is left off.
5. **Review the result.** You get the Word file, the counts of open items, and the
   findings you need to act on. Ask for the other issue variants or another style; they
   come from the same source with one command.
   > Issue it clean, in the modern style.

Want to see what it makes first? Open [`examples/c201/`](examples/c201/).

## How it works

![How it works: your source, Claude reads it, number and check, your Word PD](docs/how-it-works.svg)

**Claude makes the engineering judgements; tested scripts do the reading, numbering,
checking and typesetting.**

### 1. Read the source

A script turns the source into one shared analysis: equipment by role, sections in flow
order, battery limits, recycles, control loops and candidate inferences, each with a motif
ID, a confidence level and its evidence.

| Source | Script | What it reads |
|---|---|---|
| Process graph JSON | `analyze_graph.py` | nodes, lines and control loops in DEXPI-style classes |
| PID Knowledge Graph | `convert_pidkg.py`, then `analyze_graph.py` | pid-to-kg `graph.json` or its per-sheet readings: equipment, valves, instruments, lines across sheets, loops, cascades, interlocks, reader issues |
| Aspen Plus case | `analyze_aspen.py` | connectivity, block specifications, stream results, duties, utilities, stoichiometry, run status, model findings |
| Draft PD | `pandoc` / `pdftotext` | the text, mapped onto the master table of contents |

### 2. Claude reviews and writes

Claude reviews every candidate inference (accepts, downgrades or rejects it), then writes
each section with one paragraph pattern: **from → into → what happens → why → conditions →
control and destinations**. The rules come from a survey of 15 industry PDs, recorded in
[`references/survey.md`](references/survey.md). Gaps are written as markers, and text that
depends on a gap or goes beyond the source is wrapped in spans, so one source builds every
issue variant.

### 3. Number, check and build

`number_markers.py` numbers the markers in document order and builds the register.
`check_pd.py` catches markers with no register row, numbering out of order, tags in the
text that are not in the source, and equipment never mentioned. `build_docx.js` typesets
the Word file: cover, revision record, revision history, contents, numbered headings and
the register annex.

### 4. Claude checks the pages

The pages are rendered and checked against the focus points: every item mentioned, no
invented tag or number, no safety statement beyond the source, every stream described once.

## Outputs

```
<DocNo> Process Description Rev <X>.docx      the process description
<name> - internal gap register.docx           clean issue only: the gaps, for internal use
analysis.md / conversion.md                    what was read, and the findings to act on
```

The Word file uses Word's own heading styles and a live table of contents, so it can be
edited and restyled like any other document.

## Styles

Four built-in styles live in [`scripts/themes.json`](scripts/themes.json). Pick one with
`meta.style` or `--style`, or pass your own theme file with `--theme`. The logo is
optional and is only ever the file you supply.

![The four built-in styles: classic, modern, minimal and technical](docs/styles.jpg)

| Style | Look |
|---|---|
| `classic` (default) | navy and grey, Calibri, dark table headers |
| `modern` | teal accent, Segoe UI, light tables, sentence-case headings |
| `minimal` | black and grey, Arial, prints cleanly in black and white |
| `technical` | Cambria serif body, slate and copper |

## Tested on a drawn and read-back P&ID

[`tests/pidkg_c201/`](tests/pidkg_c201/) runs the whole chain on the C-201 depropanizer: a
30-tray column with overhead condenser, reflux drum, reflux pumps, kettle reboiler and
bottoms pumps on three P&ID sheets, drawn by the AI P&ID Generator and read back sheet by
sheet with PID-to-Knowledge-Graph.

| Check | Result |
|---|---|
| Equipment, control valves, relief valve and orifice carried from the readings | 15 of 15 |
| Control loops found, with their final elements | 6 of 6 (including the TIC-203 → FIC-202 cascade across sheets) |
| Off-page connectors paired across sheets (pipes and signals) | 7 of 7 pairs |
| PD issue variants that check clean and build | 4 of 4 |

The PD was then compared with `model.json`, the plant model the drawings were generated
from. The model confirms what the PD inferred (kettle reboiler, the RO-203 minimum-flow
line, the TIC-203 → FIC-202 cascade, the fail-open reflux valve, the spare pumps), and the
reflux, reboiler and minimum-flow lines the analyser called recycles were corrected in the
text. **This was not a clean test:** the published readings were made from an earlier
revision of the drawings. So the PD lacks the column pressure control, the reboiler
temperature cascade and the trips that the current drawings show, which sit in its HOLD
register; and it follows what the readings state where the model now differs: the bottoms
level control, the PSV-201 set pressure (the model says "pending relief study") and the
alarm on PT-201.

`npm test` runs every worked example, all four issue variants, every style and both PID
Knowledge Graph cases.

## Limitations

- **It writes what the source supports, and no more.** Capacity, operating window,
  compositions, relief cases and trip set points are HOLDs unless you supply them. Expect
  a first issue from a P&ID alone to carry 30 or more.
- **Sections are a starting point.** The analysers cluster equipment around major items;
  they don't know how the plant is operated. Claude re-sections by function.
- **Drawings read by a machine carry reading errors.** In PID Knowledge Graph mode a
  missing loop or an unmatched connector may be a reading gap, not a plant fact. It is
  raised as a HOLD to confirm against the drawing.
- **The Aspen analyser reads; it does not validate thermodynamics.** A converged case can
  still be physically wrong.
- **The rules are general practice, not your company's standard.** Edit
  `references/writing-rules.md` and `references/structure.md` to match it.

## Disclaimer

**Draft for engineering review only.** Every document this skill produces is a draft prepared with AI assistance. It must not be used for design, procurement, construction, operation, management of change or safety studies, and must not be handed over to a client or any other third party, until a qualified process engineer has reviewed, revised and approved it. The skill does no sizing, no relief case analysis and no hazard analysis, and its output can contain errors that read as fact.

The same notice is printed on the cover and in the footer of every Word file the skill
builds, and Claude restates it each time it hands a document over.

## Repository layout

```
SKILL.md              the instructions Claude follows: the entry point
references/           structure and depth, writing rules, the 15-PD survey,
                      graph reasoning, Aspen extraction, PID Knowledge Graph input
scripts/              analysers, the knowledge-graph converter, the marker numberer,
                      the checker, the Word builder and its styles (themes.json)
assets/               worked examples (they double as regression tests)
tests/                run_all.py and the PID Knowledge Graph test cases
examples/c201/        the C-201 process description, Word and PDF
docs/                 images for this README
HANDOFF.md            features, method, workflow, architecture, extension points
CLAUDE.md             working conventions for Claude Code in this repo
```

## Development

```bash
npm install                # the docx package for the Word builder
npm test                   # every worked example through the whole chain
python3 scripts/convert_pidkg.py tests/pidkg_c201 -o /tmp/g.json --md /tmp/g.md
node scripts/build_docx.js assets/example_content.json /tmp/out.docx --style modern
```

Read [`HANDOFF.md`](HANDOFF.md) before changing anything, in particular the data contracts
between the scripts and the extension points.

## License

MIT. See [LICENSE](LICENSE).

The PID Knowledge Graph test case in `tests/pidkg_c201/` (drawings, page readings and plant
model) is from the [AI P&ID Generator](https://github.com/ScottDuncanAI/AI-PID-Generator),
© 2026 Scott Duncan, MIT licence; see the `LICENSE-AI-PID-Generator` file beside it.
