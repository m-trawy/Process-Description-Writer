# Survey basis — 15 reference process descriptions

The rules in this skill come from 15 real process descriptions (PDs) written by contractors, licensors and operators. This file records what was learned, so you can see why each rule exists. You don't need to read it to write a PD. Read it when a user asks why the skill does something a particular way.

## The documents, grouped by type

| Type | Examples in the set | What characterises them |
|---|---|---|
| **Licensor / conceptual overview** | Lurgi MTP generic PD; Shaw U-131 De-ethaniser BOD §1.4 | Short. Capacity and yields first, then chemistry with equations, then one paragraph per section. Few or no tags. Explains *why* (selectivity, heat sink, recycle purpose). Often has a simplified sketch. |
| **Basis-of-design PD** | Shaw Kirkuk CDU/SGP BOD (Rev D) | Section-by-section narrative with design rationale (cold rundown, sonic velocity at transfer line, overflash), main control loops, product destinations. Revision triangles mark changes. |
| **Basic engineering / BEP / FEED PD** | EIL/Toyo DHT; Jacobs ARU (MDEA); HDGSK Karbala Unit 03 (UOP Penex) | Cover and revision table, TOC, introduction (scope, licensor, products, PFD list by design case), chemistry, then PD by section in flow order. Full name plus tag on every equipment mention, operating P and T at key points, control described as "on flow control reset by level", reference to the PFD sheet per section. |
| **Detailed / system PD** | SENER HTF Expansion and HTF Ullage & Reclamation technical notes | General → System Functions → Main Equipment table → one subsection per equipment item describing every line number, valve, instrument, voting (2oo3), PSV set pressure and drain. Operating modes listed as functions. |
| **Operating manual chapter** | ERC Units 31/33/35/36/39 O&M manuals ch.3; BPCL Kochi CDU-2 ch.5 | Fixed sub-template: Introduction → Fundamental Reactions → Process Description per equipment or section → Chemicals & Additives → Process Variables. "Not applicable" is written rather than dropping a heading. Adds sparing (2 op + 1 standby), trips with tag numbers, step sequences, crude cases, design data tables, and sometimes line-up procedures. |
| **Control-philosophy PD (solids / sequence plant)** | Kawasaki Cam Pha cement plant | Process description per area, followed by sequence groups, each with Composition → Pre-selection → Start/Stop → Control. Start/stop order tables. |

## Common skeleton (present in ≥ 10 of 15)
1. Purpose and scope of the unit or system: what it does, feeds, products, capacity
2. Reference to drawings (PFD/P&ID numbers, by design case)
3. Narrative by section in material-flow order, from feed to product
4. Equipment named in full and followed by its tag
5. Control described for each loop: what is measured and what is moved
6. Destinations of products, off-gases, sour water and drains to named units or battery limits

## Present in the best documents, missing from weaker ones
- **Design rationale** ("to avoid ammonium salt deposits wash water is injected…", "lower column pressure reduces bottom temperature to avoid MDEA degradation"). This is what separates a PD from a P&ID read out loud.
- **Chemistry with equations** and the conditions that favour them (ARU, MTP).
- **Operating modes and cases** (SOR/EOR, crude cases, emergency demand, regeneration, filling, draining).
- **Sparing philosophy** stated explicitly (1 op + 1 standby, 2 × 50 %, lead/lag).
- **Quantified limits** (≤500 ppm oil to CPI, dew point −40 °C, freeze point −50 °C).

## Defects observed. The skill must avoid these.
| Defect | Seen in | Rule it produced |
|---|---|---|
| Equipment on the PFD not mentioned in the text (PMC comment: "makeup compressor discharge cooler is not mentioned") | Karbala U-03 | Completeness check: every equipment node or PFD item appears in the text at least once |
| Equipment referred to by name without its tag (PMC comment: "please use tags") | Karbala U-03 | Full name + (tag) on first mention in every section |
| Wrong or copied tag (makeup gas driers given the feed driers' tag 03-DR-001A/B) | Karbala U-03 | Tag cross-check against equipment list |
| Unquantified triggers ("when concentration exceeds a certain limit") | SENER Ullage | Quantify or raise a HOLD |
| The same passage repeated in two sections | EIL DHT (effluent cooling) | Each stream is described once, where it is produced; later sections cross-reference |
| Mixed tense and modal verbs (will / shall / is) | ERC manuals | One tense: present indicative |
| Procedures mixed into the PD | BPCL ch.5 §5.13 | Procedures go to the operating manual, or to an annex if the user wants them |
| Open items buried in the revision history ("PENDING ITEM: new crude assay…") | Karbala U-03 | HOLD register as its own section |
