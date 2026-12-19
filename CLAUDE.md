# Working on this repo

This repo **is** the skill: `SKILL.md` at the root, with `references/`, `scripts/` and
`assets/` beside it. There is no build step. A change to a file here is a change to the
skill.

Read `HANDOFF.md` before changing anything — particularly §5 (architecture and data
contracts) and §9 (extension points).

## What this skill is for

Writing process descriptions that an experienced reviewer — PMC, licensor, client process
lead — would accept. The rules exist to prevent specific, recurring failures: missing
equipment, missing or wrong tags, vague limits, invented numbers, and safety statements
nobody can trace.

## Rules that are not style preferences

These are load-bearing. Breaking one produces a document that reads fine and is wrong.

- **Never invent a number, a tag or a safety statement.** If the source does not state it,
  it is a HOLD. A clean issue hides gaps; it never fills them.
- **Every sentence must read correctly with and without its spans.** `<< >>` is removed in
  hide mode, `[[ ]]` in available-data mode. A sentence that becomes ungrammatical or
  untrue when a span is removed is a bug.
- **Report model findings to the user, not only in the document.** Open ends, deactivated
  design specs, inactive blocks and the like change what the model means.
- **Never silently correct the user's model or their numbers.** Report the discrepancy.
  The user owns the source.
- **Specified is not calculated.** A fixed split fraction is a specified recovery. Say so.
- **Block IDs from a simulation are not plant tags.** Say so once in Section 1 and carry a
  HOLD for tag assignment.
- **The skill is company-neutral.** No organisation name, logo, address or house style is
  built in. Project and organisation details come from the user (SKILL.md Step 0B) and
  are spelled exactly as given. Never invent them or carry them over from another job.
- **Every output carries the draft-for-review notice.** `build_docx.js` prints it on the cover
  and in the footer; SKILL.md restates it in every reply. Do not add an option to remove it.
- **A logo is only ever the file the user supplied.** Never draw, recreate or fetch one.
- **Styles live in `scripts/themes.json`.** Add a style there rather than hard-coding
  colours or fonts in `build_docx.js`; every key must exist in every theme.

## Testing a change

Run `npm test` (`python3 tests/run_all.py`): it runs every worked example below, all four
issue variants, every style, and the PID Knowledge Graph cases. By hand:

```bash
python3 scripts/analyze_graph.py assets/sample_graph.json -o /tmp/a.json --md /tmp/a.md
python3 scripts/number_markers.py assets/example_source_with_spans.json /tmp/c.json \
        --register-out /tmp/g.json
python3 scripts/check_pd.py /tmp/c.json
node    scripts/build_docx.js /tmp/c.json /tmp/out.docx
```

Then repeat with `--markers hide` and with `--scope available`. Span resolution is where
regressions hide, and both variants must still build clean.

For `analyze_aspen.py`, run it against a real case and confirm three things:

1. no component-count warning is printed
2. one steam duty reconciles against its utility flow
   (`Q MW ≈ utility kg/h × 2.2 / 3600`)
3. the findings list contains nothing obviously absurd

## Conventions

- Python: standard library only. Do not add a dependency to the analysers.
- Node: `docx` is the single third-party package. Keep it that way.
- Both analysers must emit the same `analysis.json` shape. That contract is what lets the
  rest of the chain ignore which mode produced it.
- New inference motifs need an ID, a confidence level and evidence. Never emit high
  confidence for something a stated attribute does not settle.
- Phrase findings as observations with their evidence, never as corrections.
- When changing a writing rule, update `references/survey.md` so the next person knows
  why the rule exists.

## Do not commit

Working output: `*.docx`, `analysis.json`, `content.json`, `gaps.json`, `source.json` at
the repo root. See `.gitignore`.
