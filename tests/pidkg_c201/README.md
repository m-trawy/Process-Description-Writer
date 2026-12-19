# Test case: C-201 depropanizer, from a PID Knowledge Graph

This folder tests the PID Knowledge Graph input mode end to end, on a P&ID set that was
drawn by one tool and read back by another:

1. **The drawings** (`C-201-set.pdf`) come from the
   [AI P&ID Generator](https://github.com/ScottDuncanAI/AI-PID-Generator) worked example
   `example outputs/c201`: a 30-tray depropanizer with its overhead condenser, reflux drum,
   reflux pumps, kettle reboiler and bottoms pumps, on three P&ID sheets.
2. **The readings** (`extract/page_02.json` to `page_04.json`) are the per-sheet readings of
   those drawings made with [PID-to-Knowledge-Graph](https://github.com/ScottDuncanAI/PID-to-Knowledge-Graph),
   as published in that example's `roundtrip/` folder.
3. **The answer key** (`model.json`) is the plant model the drawings were generated from.
   The process description is **not** written from it. Use it only to check what the PD says.

## Run it

```bash
python3 scripts/convert_pidkg.py tests/pidkg_c201 -o /tmp/c201_graph.json --md /tmp/c201_conv.md
diff <(python3 -m json.tool /tmp/c201_graph.json) <(python3 -m json.tool tests/pidkg_c201/expected_graph.json)
python3 scripts/analyze_graph.py /tmp/c201_graph.json -o /tmp/c201_a.json --md /tmp/c201_a.md
python3 scripts/number_markers.py tests/pidkg_c201/source.json /tmp/c201_c.json --register-out /tmp/c201_g.json
python3 scripts/check_pd.py /tmp/c201_c.json --analysis /tmp/c201_a.json
node    scripts/build_docx.js /tmp/c201_c.json "/tmp/C-201 Process Description.docx"
```

`expected_graph.json` is the converter output this test expects; a change to
`convert_pidkg.py` that alters it should be deliberate. `source.json` is the process
description authored from the converted graph, with spans, so all four issue variants build.

When pid-to-kg's own `build_kg.py` has been run, point the converter at the `kg/graph.json`
it writes instead; the result should match `expected_graph.json` apart from ids.

## Licence

The drawings, readings and model come from AI-PID-Generator, © 2026 Scott Duncan, MIT
licence: see `LICENSE-AI-PID-Generator`. They are conceptual example documents marked NOT
FOR CONSTRUCTION.
