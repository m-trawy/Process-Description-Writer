# Test case: a synthetic pid-to-kg graph.json

`graph.json` is a small hand-written knowledge graph in the exact shape pid-to-kg's
`build_kg.py` writes (schema 1.0: `Plant`, `Sheet`, `Boundary`, `Equipment`, `Component`,
`PipeSegment`, `Instrument` and `ControlLoop` nodes; `FLOWS_TO`, `MEASURES` and `TRIPS`
edges). It is not tool output. It exists so the `graph.json` reader of
`convert_pidkg.py` is exercised even where no real build is to hand: raw water to a tank,
a transfer pump on flow control, a low-low level trip of the pump.

```bash
python3 scripts/convert_pidkg.py tests/pidkg_synthetic/graph.json -o /tmp/syn.json
diff <(python3 -m json.tool /tmp/syn.json) <(python3 -m json.tool tests/pidkg_synthetic/expected_graph.json)
```
