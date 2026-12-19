# Writing rules and focus points

## 1. The paragraph pattern
Every flow paragraph answers the same six questions, in this order:

1. **From where** does the stream come (equipment tag, or source unit at battery limit)?
2. **Into what** does it go (full name + tag)?
3. **What happens** there (function: heat, separate, react, store, pressurise)?
4. **Why** (the design intent: protect catalyst, avoid salt deposition, keep above vapour pressure)?
5. **Under what conditions** (key P, T, ratio, concentration, only where the source gives them)?
6. **How is it controlled**, and **where does each outlet go**?

> *Example (BAS):* Rich amine from the Rich Amine Flash Drum (702-D-1001) is pumped by the Regenerator Feed Pumps (702-P-1001A/B, one operating, one standby) through the Lean/Rich Amine Exchanger (702-E-1001), where it is preheated to 111 °C by hot lean amine before entering the Amine Regenerator (702-T-1001). Preheating reduces the reboiler duty. Feed flow is set by the flash drum level controller acting on the feed flow controller (level-to-flow cascade).

## 2. Naming and tags
- First mention in each section: **Full Equipment Name (TAG)**, e.g. *Feed Surge Drum (03-V-001)*. After that, the name alone or the tag alone, used consistently.
- Spared equipment: *Charge Pumps (03-P-001A/B)*. State the sparing on first mention: "one operating, one standby", "2 × 50 %", "two operating, one standby", "lead/lag".
- Lines (DET only): size + line number, e.g. *24" line 2WTA10BR001*.
- Instruments: function tag (FIC-101, LT-7502A). Name the loop's action, not just the tag.
- Other units: name + unit number, e.g. *Sour Water Stripper (Unit 310)*.
- Never introduce a tag that is not in the source. If an item clearly exists but has no tag, write the name and add `[HOLD: tag]`.

## 3. Voice, tense and words
- **Present indicative, mostly passive-functional**: "is pumped", "is routed", "is cooled to 40 °C". Do not mix in *will* or *shall*. *Shall* belongs in specifications, not descriptions.
- Use active voice for control: "LIC-101 resets the set point of FIC-102."
- One idea per sentence. Sentences are usually 15–30 words.
- Prefer exact verbs: *routed, pumped, let down, flashed, preheated, quenched, refluxed, stripped, scrubbed, blanketed, vented, drained*.
- Avoid vague words: "certain limit", "suitable", "appropriate", "as required", "etc." Quantify them from the source or write a HOLD.
- Units: SI unless the source uses others. Keep the source's units and do not convert silently. Leave a space between number and unit (40 °C, 4.5 barg, 1 400 Nm³/h).
- Abbreviations: define on first use, and list them in §1.2.

## 4. Control phrasing (use these forms)
| Configuration | Phrase |
|---|---|
| Simple | "…on flow control (FIC-101)." / "Pressure is held by PIC-201 acting on the net-gas valve." |
| Cascade | "…on flow control reset by the drum level (LIC-101 → FIC-102)." |
| Ratio | "Wash water is added in ratio to the feed flow (FFIC-301)." |
| Split range | "PIC-401 operates in split range: on rising pressure it first closes the N₂ make-up valve (A), then opens the vent valve (B)." |
| Override / selector | "…the lower of the two signals is selected (low selector), so the spillback protects both suction pressures." |
| Bypass temperature | "The outlet temperature is controlled by bypassing part of the stream around the exchanger." |
| Spillback | "Compressor suction pressure is maintained by spillback from discharge to suction." |
| On/off level | "The pump starts on high level and stops on low level in the sump." |

Always state the **direction of inventory control**: is level held by adjusting the outlet (normal), or by adjusting the inlet (when the downstream unit sets the throughput)? It tells the reader where the throughput is set.

## 5. Focus points: what reviewers check first
1. **Completeness against the PFD/graph.** Every equipment item appears at least once, and every stream that crosses the battery limit has a source and a destination.
2. **Tag correctness.** Every tag in the text matches the equipment list. No copied tags.
3. **Design intent.** Each major item has a "why". A PD that only traces lines is a P&ID read out loud.
4. **Throughput and inventory control.** Where is feed rate set? How are levels and pressures held along the train?
5. **Design cases.** If there are several (feeds, SOR/EOR, summer/winter), say which equipment or routing changes between them.
6. **Recycles and purges.** What is recycled and why. What stops accumulation (purge, bleed, blowdown).
7. **Utilities, chemicals and effluents.** Nothing enters or leaves unexplained.
8. **Safety-relevant statements** are traceable to a source document. They are never inferred.
9. **No duplication.** Each stream is described once.
10. **Quantified limits** carry their units and their source.

## 6. Markers used in the text
| Marker | Meaning | Rendering in Word |
|---|---|---|
| `[HOLD-nn: what is missing]` | Information not available. Engineer must supply it. | Bold, amber highlight |
| `[INF-H-nn]` | Inferred from connectivity, high confidence | Blue, superscript-style tag |
| `[INF-M-nn]` | Inferred, medium confidence. Needs reviewer acceptance. | Blue italic |
| `[TBC-nn: value]` | Value given in source but flagged as preliminary or unconfirmed | Bold, light highlight |

Every marker has a row in Annex A. Numbering is sequential across the document.

## 7. Enriching a draft: what "enrich" means
Enriching never silently rewrites the user's facts. In order:
1. **Restructure** into the master TOC. Map each existing paragraph to its section, and keep it.
2. **Normalise** style: tense, tag on first mention, units, abbreviations.
3. **Fill gaps** from evidence available in this session (attached PFD/H&MB/equipment list/JSON). Mark each addition `[INF-…]` if inferred.
4. **Add missing topics** required at the stage (from structure.md). Where there is no evidence, insert the heading and a HOLD, not invented text.
5. **Flag problems** in the draft: contradictions, vague limits, duplicated passages, tag mismatches. List them in a "Review findings" table at the end of your reply, and as Word comments if the output is an edit of the user's .docx.
6. Keep the user's technical claims even if you would have designed differently. Raise disagreement as a finding, not an edit.

## 8. Authoring for the issue options (clean issue / available data only)
Write **one** source. Mark text by where it comes from, so the script can produce every variant:

| Span | Meaning | `--markers hide` | `--scope available` |
|---|---|---|---|
| plain text | Stated in the source (draft, graph attributes, attached documents) | kept | kept |
| `{HOLD: …}` `{TBC: …}` `{INF-x: …}` | Markers | removed (tag only) | kept |
| `<< … >>` | **Gap span**: text that exists only to point at a gap | removed | kept |
| `[[ … ]]` | **Expansion span**: content you added that the source does not give (rationale, chemistry knowledge, inferences, template topics) | kept | removed |
| `"gap": true` / `"x": true` on a block | The same, for a whole paragraph, table or list | removed | removed |

`<<[[ … ]]>>` = an added statement that may appear only while gaps are shown. Use it for every INF-M statement.

### How to write so that hiding a gap leaves a correct sentence
Read each sentence twice: once with the spans and once without them. Both versions must be grammatical, true and complete.

| Gap | Write | Clean issue reads |
|---|---|---|
| Missing tag | `Cooling Crystallizers<< (10-XX-xxx {@tags})>>` | "Cooling Crystallizers" |
| Missing value in a sentence that stays true without it | `…to the concentration needed for crystallization {HOLD: outlet concentration}` | "…to the concentration needed for crystallization." |
| Missing value the sentence depends on | `<<Hold-up time is {HOLD: value}.>>` (the whole sentence in the span) | sentence absent |
| Missing topic inside a section | `<< Start-up, shutdown … {HOLD: …}.>>` | sentence absent |
| Section with nothing stated | blocks with `"gap": true` (and `"x": true` if you added the section) | heading dropped automatically |
| Table cell holding only a gap | `<<…>>` in a non-first column → shows "-". In the first column → the row is dropped. Put the column that must survive first (e.g. Description before Tag). | |
| Doc number, rev or date unknown | leave as "TBA" in meta | removed from cover and header |

Never let a hidden gap change the meaning of what remains. If "X is controlled by LIC-101 {HOLD: set point}" reads fine, use it. If a sentence would imply something false once the gap is gone (for example "Both pumps operate" when the sparing is the gap), rewrite it or put it in a gap span.

### What counts as expansion (`[[ ]]`) for the `available` scope
- Design rationale the source does not state ("…which reduces evaporation duty")
- Chemistry or property knowledge you bring (reactions, solubility behaviour, degradation)
- Any INF-H or INF-M statement, and inferred utilities or controls
- Template topics added only to complete the structure (control philosophy, safeguarding, effluent items the source never mentions)

Reorganising stated data, normalising names and units, and combining stated numbers into tables is **not** expansion.
