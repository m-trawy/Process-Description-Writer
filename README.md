# Process Description skill

A Claude skill that writes **process descriptions** — the narrative document in a basic
engineering, FEED or BEP package that explains how a plant works, section by section, from
feed to product. Output is a T-Labs Engineering branded Word document.

Built and maintained by T-Labs Engineering.

## Three input modes

1. **Enrich a draft** the user already has (docx, pdf, text) — restructure, normalise
   style, fill gaps from evidence, flag problems.
2. **Generate from a process graph** — DEXPI-style JSON exported from the P&ID /
   Plant-as-Code tool.
3. **Generate from an Aspen Plus case** — reads `.bkp`, `.apwz` and `.inp` directly:
   connectivity, block specifications, converged stream results, duties, utilities and
   reaction stoichiometry.

## Quick start

```bash
npm install          # the only install step; the Python side is stdlib only
```

Make the skill visible to Claude Code:

```bash
mkdir -p ~/.claude/skills
ln -s "$(pwd)" ~/.claude/skills/process-description
```

The repo root is the skill folder, so the same checkout is both the development repo and
the installed skill. No build step.

### Run the chain by hand

```bash
# 1. analyse the source
python3 scripts/analyze_aspen.py case.apwz -o analysis.json --md analysis.md
#   or
python3 scripts/analyze_graph.py graph.json -o analysis.json --md analysis.md

# 2. author source.json  (Claude does this; see HANDOFF.md §3.6 for the span syntax)

# 3. number the markers and resolve the spans
python3 scripts/number_markers.py source.json content.json --register-out gaps.json

# 4. check, then build
python3 scripts/check_pd.py content.json
node    scripts/build_docx.js content.json "Process Description Rev A.docx"
```

## Layout

```
SKILL.md          the instructions Claude follows — the entry point
references/       method: structure and depth, writing rules, the PD survey,
                  graph reasoning, Aspen extraction
scripts/          the analysers, the marker numberer, the checker, the Word builder
assets/           the T-Labs logo and worked examples
HANDOFF.md        full handoff: features, methodology, workflow, architecture
CLAUDE.md         working conventions for Claude Code in this repo
```

## Requirements

| Runtime | Version | For |
|---|---|---|
| Python | 3.8+ | analysers, numbering, checking — standard library only |
| Node.js | 18+ | the Word builder |
| npm `docx` | latest | the only third-party dependency |

Optional: LibreOffice and `pdftoppm` for rendering pages to review; `pandoc` and
`pdftotext` for draft enrichment.

## Where to start reading

`HANDOFF.md` — it covers what the skill does, the method behind it, the data contracts
between the scripts, and how to extend it without breaking the chain.
