# PID Knowledge Graph input

The [pid-to-kg](https://github.com/ScottDuncanAI/PID-to-Knowledge-Graph) skill reads P&ID
drawings (PDF, vector or scanned) and builds a typed property graph of what is drawn.
`scripts/convert_pidkg.py` turns that graph into the process-graph JSON that
`analyze_graph.py` reads, so everything after Step 2A is unchanged.

## What the converter accepts

| Input | What it is | Notes |
|---|---|---|
| `work/<plant>/kg/graph.json` | the knowledge graph from pid-to-kg's `build_kg.py` | preferred: loops, cascades, interlocks and QA issues come pre-derived |
| `work/<plant>/` | a pid-to-kg work folder | uses `kg/graph.json` if present, else `extract/` |
| `work/<plant>/extract/` | the per-sheet readings `page_NN.json` | used when the graph was never built; the converter pairs off-page connectors and derives loops from the drawn signal lines itself |

GraphML, Neo4j CSV and DuckDB exports are not read. Ask for `graph.json`, which every
pid-to-kg build writes.

## What it keeps and what it folds away

| Knowledge graph | Process graph | Notes |
|---|---|---|
| `Equipment` | a node, class and role from `kind` | `kind` vocabulary mapped in `EQUIP`; attributes (size, design, material, driver ...) kept |
| `Boundary` | a battery-limit terminal | name kept as drawn |
| `Component`, actuated or relief | a node (control valve, relief) | fail position, actuator, set pressure kept |
| `Component`, other tagged kinds | a node (check valve, restriction orifice, flame arrestor) | |
| `Component`, untagged | folded into the line | manual valves, reducers, strainers, blinds, traps |
| `PipeSegment`, `OffPageConnector` | folded into the line | a line crosses sheets through paired connectors |
| `Instrument` | an `instrument` node with `measures` | not on a line; lets the writer name PT-201, LG-201 ... |
| `ControlLoop` | a loop `{tag, variable, measures, actsOn, type, resets}` | cascade master gets `resets` = slave |
| interlocks / `TRIPS` | `interlocks` (top level) | the analyser ignores them; the writer uses them in the safeguarding section |
| `issues` | `readerIssues` | report to the user |

Each line joins one kept item to the next kept item downstream and carries the line
number of that run; `via` lists other line numbers it passes through. A direct line that
duplicates a route through a control valve is the valve's bypass: it is dropped and the
valve gets `attributes.bypass`.

## Corrections the writer must make

The analyser was written for clean P&ID-tool exports. On drawings read back into a graph,
expect these, and correct them in the text (never in the source):

- **Reflux, reboiler return and pump minimum-flow lines are reported as recycles** (M03).
  A reflux pump returning to the column top is reflux; a reboiler outlet to the column is the
  vapour return; a branch through a restriction orifice back to the suction vessel is a
  minimum-flow line.
- **Sections can be lumped or split oddly**: a reflux drum may get a section of its own while
  the pumps sit in the column section. Re-section by function (Step 2A, structure.md).
- **Spares are named on the drawing** ("REFLUX PUMP (SPARE)"): that is a stated sparing, not
  an M01 inference.
- **Reading gaps are not plant facts.** A loop with no final element, an unmatched
  off-page connector or a missing instrument may be a reading problem. Raise a HOLD to
  confirm against the drawing; do not write that the plant lacks it.
- **Signals that cross sheets** (a cascade set point or a final element on another sheet)
  are joined through paired signal connectors; when the reader did not pair them the loop
  loses its far member. Check `conversion.md` loops against the drawings.

## What a knowledge graph can never give

Everything a P&ID does not show stays a HOLD unless the user supplies it: design capacity
and operating window, compositions and product specifications, heat and material balance,
relief cases (a set pressure on the drawing is stated; the case is not), trip set points
and cause-and-effect logic beyond the drawn interlocks, start-up, shutdown and turndown.

## Test case

`tests/pidkg_c201/` runs the whole chain on the C-201 depropanizer drawn by the AI P&ID
Generator and read back by pid-to-kg. See its README.
