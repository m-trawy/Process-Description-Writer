#!/usr/bin/env python3
"""run_all.py - run every worked example through the whole chain and stop at the first failure.

Usage:  python3 tests/run_all.py          (from the repo root; needs `npm install` done)

Covers: the sample graph, the draft-enrichment source in all four issue variants, every
built-in style, and both PID Knowledge Graph cases (converter output must match the
expected graph exactly). Writes only to a temporary folder.
"""
import json, os, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TMP = tempfile.mkdtemp(prefix="pd-tests-")
VARIANTS = [[], ["--markers", "hide"], ["--scope", "available"], ["--markers", "hide", "--scope", "available"]]


def run(*cmd):
    r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    out = (r.stdout + r.stderr).strip()
    if r.returncode != 0 or "problem" in out.lower() and "no consistency problems" not in out.lower():
        print("FAIL:", " ".join(cmd), "\n", out)
        sys.exit(1)
    return out


def t(name):
    return os.path.join(TMP, name)


def chain(source, analysis=None, label=""):
    for v in VARIANTS:
        run(sys.executable, "scripts/number_markers.py", source, t("c.json"), "--register-out", t("g.json"), *v)
        run(sys.executable, "scripts/check_pd.py", t("c.json"), *(["--analysis", analysis] if analysis else []))
        run("node", "scripts/build_docx.js", t("c.json"), t("out.docx"))
        print(f"ok  {label} {' '.join(v) or '(default)'}")


run(sys.executable, "scripts/analyze_graph.py", "assets/sample_graph.json", "-o", t("a.json"), "--md", t("a.md"))
run(sys.executable, "scripts/check_pd.py", "assets/example_content.json", "--analysis", t("a.json"))
print("ok  sample graph + example_content")
chain("assets/example_source_with_spans.json", label="draft-enrichment example")

themes = [k for k in json.load(open(os.path.join(ROOT, "scripts", "themes.json"))) if not k.startswith("_")]
for th in themes:
    run("node", "scripts/build_docx.js", "assets/example_content.json", t(f"{th}.docx"), "--style", th)
print("ok  styles:", ", ".join(themes))

for case, src in (("tests/pidkg_c201", "tests/pidkg_c201"), ("tests/pidkg_synthetic", "tests/pidkg_synthetic/graph.json")):
    run(sys.executable, "scripts/convert_pidkg.py", src, "-o", t("kg.json"), "--md", t("kg.md"))
    got = json.load(open(t("kg.json")))
    want = json.load(open(os.path.join(ROOT, case, "expected_graph.json")))
    if got != want:
        print(f"FAIL: {case}: converter output differs from expected_graph.json")
        sys.exit(1)
    run(sys.executable, "scripts/analyze_graph.py", t("kg.json"), "-o", t("kga.json"))
    print(f"ok  {case} conversion")
    if os.path.exists(os.path.join(ROOT, case, "source.json")):
        chain(os.path.join(case, "source.json"), t("kga.json"), label=case)

print(f"all passed  (outputs in {TMP})")
