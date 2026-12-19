# Reading an Aspen Plus case for a process description

`scripts/analyze_aspen.py` does the mechanical extraction. This file explains what it
reads, what it cannot know, and how to judge what it hands you.

## File formats

| Extension | What it is | Usable |
|---|---|---|
| `.bkp` | Aspen Plus backup. Plain text keyword language, carries input **and** the results of the last run if it was saved after running. | Yes, directly |
| `.apwz` | Compound archive. A zip holding the `.apw` and usually a `.bkp` copy. | Yes - the script reads the `.bkp` inside |
| `.inp` | Input file. Keyword language, **input only, no results**. | Partly: connectivity and specifications, no flows or duties |
| `.apw` | Binary save file. | No |

A `.apw` cannot be read. Ask for a `.bkp` (File > Save As > Aspen Plus Backup), or have
the user run, on the Aspen machine:

```
python -c "import win32com.client as w; a=w.Dispatch('Apwn.Document'); \
           a.InitFromFile2(r'case.apw'); a.SaveAs(r'case.bkp', True); a.Quit()"
```

If an `.apwz` holds no `.bkp`, the same applies.

**A `.bkp` saved before the case was run carries no results.** Check `run.datetime` and
whether `streams` came back populated. Without results you have a topology-only case: it
is the `.inp` situation, and every flow, temperature and duty in the PD becomes a HOLD.

## What the script reads

| Region of the file | What it yields |
|---|---|
| block library header | every block, its Aspen model type |
| `FLOWSHEET GLOBAL` | connectivity - this is the process graph |
| `? BLOCK <TYPE> <id> ?` paragraphs | the specifications: pressures, temperatures, vapour fractions, split fractions, stoichiometry, conversion |
| `DSET STREAM MATERIAL ... STR_MAIN` | converged stream results: flow, composition, T, P, vapour fraction |
| `DSET BLOCK ... FLWUTL` | utility assignment, utility flow and duty per block |
| `? UTILITY <id> ?` | utility definitions: supply and return temperatures |
| `? DISABLE ?` | objects deactivated in the run |
| `DSET RUN-STATUS ERRTXT` | the warnings and errors of the last run |
| `IDSET ID_NCC` | component list, in the order stream results are stored |

### Duty units
Aspen stores duty internally in **cal/s** for a kcal-based unit set. The script converts
with 4.184e-6 MW per cal/s. Always sanity-check one duty against its utility flow before
quoting any of them: a steam duty of Q MW should need roughly `Q x 3600 / 2.2` kg/h of
low pressure steam. If that does not come out, the unit set is different and every duty
in the analysis is wrong by the same factor.

### Component order
Stream results are stored as four blocks of `n` values (mole flows, mole fractions, mass
flows, mass fractions) followed by the scalars. Everything depends on getting `n` right.
Component names can contain brackets and quotes - `"NH4)2SO4"` is real - so the script
self-calibrates: it checks that the mass slice sums to the stored total flow and searches
for the `n` that works. If it prints a warning about the component count, stop and look.

## What a simulation can and cannot tell you

**It gives you what a P&ID graph cannot:** real flows, compositions, temperatures,
pressures, duties, utility consumption, reaction stoichiometry and conversion. A PD built
from a converged case carries numbers where a graph-built PD carries HOLDs.

**It cannot give you, and these stay HOLDs:**
plant tag numbers (block IDs are simulation identifiers, not plant tags), PFD and P&ID
sheet numbers, line numbers, instruments and control loops, relief and trip philosophy,
sparing, materials of construction, equipment sizing and type, residence times,
start-up, shutdown, turndown, SIP and CIP, and anything about the plant's operating modes.

Say so in the PD. Section 1 should state that equipment identifiers are the simulation
block identifiers and that plant tags are to be assigned.

**Watch the modelling shorthand.** Aspen models are built to close a balance, not to
describe a plant. A `Sep` block with fixed component splits may be a centrifuge, a
filter, a decanter or a crystalliser - the case does not say which. A `Heater` named
`ME-13` may be standing in for a crystalliser. A `Mixer` may be a tank. Describe the
function you can defend from the connectivity and the specification, and make the
equipment type a HOLD rather than inventing one. Where a split fraction is a specified
recovery rather than a calculated one, say so: "the centrifuge recovers 90 % of the acid
as cake" is honest; "90 % of the acid crystallises" is not.

## Reviewing the findings

The findings are ranked by how often they turn out to matter.

| Finding | What it usually means |
|---|---|
| `open_end` | A stream leaves a block and goes nowhere. Every one needs a destination in the PD, or an explicit statement that it leaves the unit. Open ends carrying product are yield losses and belong in the design basis. |
| `possible_crossed_outlets` | The outlet richest in product has no destination while a leaner one continues. Often a genuine wiring error; sometimes a legitimate waste stream. Always check. |
| `deactivated_design_spec` | A specification is present but not enforced, so the result does not meet it. The PD must not quote the spec's target as if it held. |
| `henry_components_not_declared` | Dissolved gases are being treated as ordinary condensables. Any vacuum, venting, degassing or stripping duty from this case is unreliable. |
| `inactive_block` | A block with a specification but zero duty, or whose outlet equals its inlet. It is in the flowsheet but doing nothing. |
| `mass_imbalance` | A block that does not close. Usually a convergence problem. |
| `utility_description_mismatch` | A utility whose description contradicts its own parameters. Quote the parameters. |
| `narrow_utility_temperature_rise` | A small permitted rise inflates every cooling water flow proportionally. Flag before quoting circulation rates. |
| `undefined_utility` | Referenced but never defined, so Aspen applies a default. |
| `run_warning` | Blocks that converged with warnings. Name them to the user. |
| `zero_flow_stream` | An inactive branch. Usually harmless, occasionally a disconnected feed. |

Report findings to the user in your reply. Do not write around them silently, and do not
"fix" the user's model by describing what it should have done.

## Sections

The script clusters equipment around the major items (reactors, columns, vessels,
separators) and orders them topologically along the path to the main products. That is a
starting point, not an answer: it knows nothing about how the plant is operated. Merge
sections that are one function (a sterilisation train is one section, not three), split
any whose narrative would run past two pages at BAS, and re-order so the narrative follows
the material rather than the solver.

Blocks marked off the main product path are usually media preparation, utilities or
recycle handling. They still need describing.
