# Process description — master structure and depth by stage

Use this structure for every PD. Keep every heading, even when the content is "Not applicable to this unit". A reader or reviewer can then see the topic was considered rather than forgotten. The depth of each section depends on the project stage.

## Stages
| Code | Stage | Typical inputs | Character |
|---|---|---|---|
| `CON` | Conceptual / TEA / licensor overview | BFD, block yields, chemistry | 3–8 pages. Function and rationale. Tags optional. |
| `BAS` | Basic engineering / BEP / FEED (default) | PFD, H&MB, equipment list, preliminary P&ID | 8–25 pages. Tags throughout, key operating conditions, main control loops, design cases. |
| `DET` | Detailed / IFC system description | IFC P&ID, line list, instrument index | Adds line numbers, valve and instrument tags, voting, PSV set points, drains and vents per equipment item. |
| `OPS` | Operating manual chapter | As DET plus vendor data | Adds process variables and their effect, trips and alarms, sequences, chemicals dosing. Procedures go in annexes. |

Legend for the matrix: ● required · ○ brief / optional · – omit

## Master table of contents

| # | Section | CON | BAS | DET | OPS | What it must contain |
|---|---|---|---|---|---|---|
| — | Cover, revision table, revision history | ● | ● | ● | ● | Doc no, rev, date, purpose of issue, prepared/checked/approved. History lists *what changed* per rev. |
| 1 | **Introduction** | ● | ● | ● | ● | Purpose of the unit (one sentence), scope and battery limits, licensor/technology, feeds and their sources (unit no.), products and their destinations, by-products and effluents. |
| 1.1 | Reference documents | ○ | ● | ● | ● | PFD/P&ID numbers **per design case**, H&MB, equipment list, control philosophy, vendor docs. |
| 1.2 | Abbreviations | ○ | ● | ● | ● | Only those used. |
| 2 | **Design basis summary** | ● | ● | ○ | ○ | Capacity (normal / design / turndown), on-stream hours, design cases, feed and product specifications, key battery-limit conditions. In DET/OPS, cross-reference the Basis of Design instead of repeating it. |
| 3 | **Process principles and chemistry** | ● | ● | ○ | ● | Reactions with balanced equations, heat of reaction sign, catalyst and its poisons, equilibrium/kinetic drivers (what P, T, ratio favour), side reactions and by-products. Physical separations: the separation principle (volatility, solubility, density, size). "Not applicable" for pure utility or storage systems. |
| 4 | **Process description by section** | ● | ● | ● | ● | Core of the document. One subsection per process section in material-flow order. Each subsection uses the paragraph pattern in `writing-rules.md`. |
| 4.x.0 | (per section) Section purpose | ● | ● | ● | ● | One or two sentences: what the section achieves, and its PFD/P&ID sheet. |
| 4.x.n | (per section) Flow narrative | ● | ● | ● | ● | Feed in → equipment → transformation → outlets, with tags and key conditions. |
| 4.x.n | (per section) Control | ○ | ● | ● | ● | Each control loop: controlled variable, manipulated stream, configuration (cascade/ratio/split-range/override). |
| 4.x.n | (per section) Equipment detail | – | ○ | ● | ● | DET: nozzles/lines, instruments, voting, PSV set pressure and discharge, drains and vents, blanketing. |
| 5 | **Control philosophy and key process variables** | ○ | ● | ● | ● | Plant-wide: throughput setter, inventory control direction, pressure control points, quality control (analysers, temperature inferentials). OPS: list the variables that affect performance and what happens when each moves. |
| 6 | **Operating modes** | ○ | ● | ● | ● | Normal; alternative design cases; turndown; start-up and initial fill; shutdown; regeneration/cleaning; emergency/high demand. Describe *what changes*, not step-by-step procedure (OPS may add sequences in an annex). |
| 7 | **Safeguarding and protective systems** | – | ○ | ● | ● | Overpressure protection (PSV, rupture disc, destination), key trips/interlocks and what they protect, blanketing/inerting, flame arresters, isolation (ESD/EIV). **Describe only what the source states.** Never invent a set point, cause or SIL. |
| 8 | **Utilities and chemicals** | ○ | ● | ● | ● | Each utility used and where (steam level, CW, IA, N₂, power for big drivers). Chemical injection: chemical, point, purpose, control. |
| 9 | **Effluents, emissions and wastes** | ○ | ● | ● | ● | Each liquid, gaseous and solid stream leaving the unit: source, treatment, destination (flare, scrubber, WWT, authorised waste contractor). |
| 10 | **Main equipment list** | ○ | ● | ● | ● | Table: tag, name, type, number operating/standby, key duty. |
| A | **HOLD and inference register** | ● | ● | ● | ● | Every `[HOLD-nn]` and `[INF-x]` in the text: statement, evidence/source, confidence, owner, status. Required whenever any exist. |
| B | Simplified sketch / block diagram | ○ | ○ | – | ○ | If available. |
| C | Sequences / procedures | – | – | ○ | ○ | Only on request. Keeps procedures out of the narrative. |

## Section breakdown rules
- Break the plant along **process function**, not drawing sheets: feed preparation, reaction, separation/recovery, purification, product handling, recycle/regeneration, off-gas treatment, utilities internal to the unit, storage, drains.
- A section is the right size when its narrative fits in ½ to 2 pages at BAS. Split anything longer.
- Recycle loops are described in the section where the recycle *originates* and cross-referenced where it re-enters.
- Packages (vendor skids): describe function, interfaces (inlet, outlet, utilities, signals) and what the main plant controls. Refer to the vendor document for internals.
- Shared systems (flare, drains, blowdown) get their own short section rather than being scattered.

## Process-type adaptations
| Plant type | Adjust |
|---|---|
| Solids / bulk handling (cement, fertiliser granulation, phosphate rock handling) | Add sequence groups per area: Composition → Pre-selection → Start/Stop order → Control. |
| Batch / campaign | Add a cycle description (step table with duration, state of each equipment) under §6. |
| Hydrometallurgy / wet-process acid | §3 must cover the main digestion/leach reactions, the solids phase formed (e.g. gypsum hydrate), and impurity behaviour (F, SiF₄, Fe/Al, heavy metals). §9 must cover solids residue and fluorine-bearing off-gas. |
| Fermentation / bio | §3 covers the organism, substrate, product pathway, aerobic or anaerobic, sterility. §6 covers sterilisation (SIP/CIP), seed train and batch/fed-batch cycle. |
| Utility systems | §3 is "Not applicable". §5 must state the header pressures and temperatures and how they are held. §6 covers peak/emergency demand. |
