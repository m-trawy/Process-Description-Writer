#!/usr/bin/env python3
"""check_pd.py - consistency checks on a process-description content.json before building.

Usage: python check_pd.py content.json [--analysis analysis.json]
Checks: every marker in the text has a register row and vice versa; marker ids are sequential;
equipment tags in the text exist in the graph (if analysis given); every graph equipment tag is
mentioned; HOLD/INF counts.
"""
import json, re, sys, argparse
ap = argparse.ArgumentParser(); ap.add_argument("content"); ap.add_argument("--analysis")
a = ap.parse_args()
C = json.load(open(a.content, encoding="utf-8"))
texts = []
for b in C.get("blocks", []):
    if "text" in b: texts.append(b["text"])
    for it in b.get("items", []): texts.append(it)
    for r in b.get("rows", []): texts.extend(map(str, r))
body = "\n".join(texts)
marks = re.findall(r"\[(HOLD-\d+|INF-[HM]-\d+|TBC-\d+)", body)
reg = [r["id"] for r in C.get("register", [])]
problems = []
for m in sorted(set(marks) - set(reg)): problems.append(f"marker {m} has no register row")
for r in sorted(set(reg) - set(marks)): problems.append(f"register row {r} not referenced in text")
nums = [int(re.search(r"(\d+)$", m).group(1)) for m in dict.fromkeys(marks)]
if nums != sorted(nums): problems.append("marker numbers are not in document order - renumber")
if a.analysis:
    A = json.load(open(a.analysis, encoding="utf-8"))
    tags = {n["tag"] for n in A["nodes"].values() if n.get("tag")}
    eq = {n["tag"] for n in A["nodes"].values() if n.get("tag") and n["role"] not in ("valve","control_valve","check","instrument","relief","offpage","terminal","unknown")}
    clean = re.sub(r"\[(HOLD|INF-[HM]|TBC)-[^\]]*\]", " ", body)
    clean = re.sub(r"P&ID-?\s?\d+", " ", clean)          # drawing numbers are not tags
    found = set(re.findall(r"\b[A-Z]{1,4}-\d{2,4}[A-Z]?(?:/[A-Z])*\b", clean))
    def expand(t):
        m = re.match(r"^(.*\d)([A-Z])((?:/[A-Z])+)$", t)
        return [m.group(1)+x for x in [m.group(2)]+m.group(3).split("/")[1:]] if m else [t]
    found_exp = {x for t in found for x in expand(t)}
    loop_tags = {l.get("tag") for l in A.get("loops", [])}
    for t in sorted(found_exp - tags - loop_tags):
        problems.append(f"tag {t} in text not found in graph")
    for t in sorted(eq - found_exp):
        problems.append(f"equipment {t} from graph not mentioned in text")
holds = len({m for m in marks if m.startswith("HOLD")}); infm = len({m for m in marks if m.startswith("INF-M")})
print(f"HOLD={holds} INF-M={infm} INF-H={len({m for m in marks if m.startswith('INF-H')})}")
print("\n".join(problems) if problems else "OK - no consistency problems")
sys.exit(1 if problems else 0)
