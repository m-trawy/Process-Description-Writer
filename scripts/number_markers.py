#!/usr/bin/env python3
"""
number_markers.py - turn an authored content file into an issue-ready content.json.

One authored source, four issue variants:
    --markers show|hide        show = HOLD/TBC/INF tags in text + register annex (default)
                               hide = no tags, no annex; gaps are written around silently
    --scope   complete|available
                               complete  = full template, enrichment, added rationale (default)
                               available = only what the source data states; no expansion

AUTHORING SYNTAX (in "text", "items" and table cells)
    {HOLD: what is missing | Owner}             open point
    {TBC: why unconfirmed | Owner}              stated but unconfirmed value/statement
    {INF-H: statement || evidence}              inferred, single reading
    {INF-M: statement || evidence}              inferred, alternative reading possible
    {HOLD#key: ...} ... {@key}                  cite the same marker again
    << ... >>   GAP SPAN: text that only makes sense while the gap is shown,
                e.g. "Tank (<<10-XX-xxx {HOLD: tag}>>)" or "<<Hold-up time {HOLD: ...}.>>"
                -> kept (brackets stripped) with --markers show, removed with --markers hide
    [[ ... ]]   EXPANSION SPAN: content NOT in the source data - added rationale, chemistry
                knowledge, inferences, topics added to complete the template
                -> kept with --scope complete, removed with --scope available
    Block-level: "x": true  marks a whole block as expansion;  "gap": true marks a whole
                 block as gap-only (removed when markers are hidden).

After processing: blocks left empty are dropped, headings with no content under them are
dropped, table rows whose first cell is empty are dropped, other empty cells become "-",
and the register is rebuilt in document order. With --markers hide the register is written
to --register-out (internal gap list) instead of into the document.

Usage:
    python number_markers.py source.json content.json [--markers hide] [--scope available]
                             [--register-out gaps.json]
"""
import json, re, sys, argparse

ap = argparse.ArgumentParser()
ap.add_argument("src"); ap.add_argument("dst")
ap.add_argument("--markers", choices=["show", "hide"], default="show")
ap.add_argument("--scope", choices=["complete", "available"], default="complete")
ap.add_argument("--register-out", default=None)
ap.add_argument("--allow-inferred", action="store_true",
                help="with --markers hide, keep INF-M statements as plain text (normally refused)")
a = ap.parse_args()
HIDE, AVAIL = a.markers == "hide", a.scope == "available"

C = json.load(open(a.src, encoding="utf-8"))
blocks = C.get("blocks", [])

PAT = re.compile(r"\{(HOLD|TBC|INF-H|INF-M)(?:#(\w+))?:\s*(.+?)\}")
REF = re.compile(r"\{@(\w+)\}")
EXP = re.compile(r"\[\[(.*?)\]\]", re.S)
GAP = re.compile(r"<<(.*?)>>", re.S)


def fields(b):
    if "text" in b:
        yield b, "text"
    if "ref" in b:
        yield b, "ref"
    if "caption" in b:
        yield b, "caption"
    for i in range(len(b.get("items", []))):
        yield b["items"], i
    for r in b.get("rows", []):
        for j in range(len(r)):
            yield r, j


# ---- 1. scope and gap spans (block level, then inline)
kept = []
for b in blocks:
    if AVAIL and b.get("x"):
        continue
    kept.append(b)
blocks = kept

for b in blocks:
    for obj, k in fields(b):
        s = str(obj[k])
        obj[k] = EXP.sub("" if AVAIL else r"\1", s)

# ---- 2. guard: inferred statements in a clean issue
if HIDE and not a.allow_inferred:
    bad = [m.group(3)[:70] for b in blocks for o, k in fields(b) for m in PAT.finditer(GAP.sub("", str(o[k]))) if m.group(1) == "INF-M"]
    if bad:
        sys.exit("INF-M statements would appear as plain fact in a clean issue. Wrap them in [[...]] or << >>, "
                 "get them confirmed, or pass --allow-inferred:\n  - " + "\n  - ".join(bad))

# ---- 3. number markers in order of first appearance (definition or reference) and build
#         the register. Markers become sentinels first, so gaps inside << >> still reach the
#         register; spans are removed afterwards.
reg, seen, keys, n, shown = [], {}, {}, [0], {}
defs = {}
for b in blocks:                                  # where is each key defined?
    for obj, k in fields(b):
        for m in PAT.finditer(str(obj[k])):
            if m.group(2):
                defs[m.group(2)] = (m.group(1), m.group(3).strip())


def register(kind, body):
    if kind.startswith("INF"):
        stmt, _, ev = body.partition("||"); owner = "Process"
    else:
        stmt, _, owner = body.partition("|")
        ev = "Not in source" if kind == "HOLD" else "Stated in source; unconfirmed"
    stmt, ev, owner = stmt.strip(), ev.strip(), (owner.strip() or "Process")
    k = (kind, stmt)
    if kind in ("HOLD", "TBC") and k in seen:
        return seen[k]
    n[0] += 1
    rid = f"{kind}-{n[0]:02d}"
    seen[k] = rid
    reg.append({"id": rid, "type": kind, "statement": stmt[:1].upper() + stmt[1:],
                "evidence": ev, "owner": owner, "status": "Open"})
    shown[rid] = f"[{rid}: {stmt}]" if kind == "HOLD" else f"[{rid}]"
    return rid


missing = set()
TOKEN = re.compile(PAT.pattern + "|" + REF.pattern)


def tok(m):
    if m.group(1):                                # a marker
        kind, key_name, body = m.group(1), m.group(2), m.group(3).strip()
        if key_name and key_name in keys:         # already numbered by an earlier reference
            return f"\x00{keys[key_name]}\x00"
        rid = register(kind, body)
        if key_name:
            keys[key_name] = rid
        return f"\x00{rid}\x00"
    key_name = m.group(4)                         # a reference
    if key_name not in keys:
        if key_name not in defs:
            missing.add(key_name); return ""
        keys[key_name] = register(*defs[key_name])
    rid = keys[key_name]
    shown.setdefault("ref:" + rid, f"[{rid}]")
    return f"\x00ref:{rid}\x00"


SENT = re.compile(r"\x00([^\x00]+)\x00")
for b in blocks:
    for obj, k in fields(b):
        v = TOKEN.sub(tok, str(obj[k]))
        v = GAP.sub("" if HIDE else r"\1", v)
        obj[k] = SENT.sub("" if HIDE else (lambda m: shown[m.group(1)]), v)
if missing and not AVAIL:            # refs into removed expansion spans are expected in 'available'
    sys.exit(f"undefined marker keys: {sorted(missing)}")


if HIDE:                                          # gap-only blocks go after numbering
    blocks = [b for b in blocks if not b.get("gap")]  # so their items still reach the register

# ---- 4. tidy text left behind by removed spans/markers
def tidy(s):
    s = re.sub(r"\(\s*\)", "", s)                 # empty brackets
    s = re.sub(r"[ \t]{2,}", " ", s)
    s = re.sub(r"\s+([.,;:)])", r"\1", s)
    s = re.sub(r"([(])\s+", r"\1", s)
    s = re.sub(r"\.\s*\.", ".", s)
    s = re.sub(r",\s*\.", ".", s)
    return s.strip()


for b in blocks:
    for obj, k in fields(b):
        obj[k] = tidy(str(obj[k]))
    if "items" in b:
        b["items"] = [i for i in b["items"] if i.strip(" .")]
    if "rows" in b:
        b["rows"] = [[c if c.strip() else "-" for c in r] for r in b["rows"] if r and r[0].strip() and r[0] != "-"]
for h in C.get("history", []) + C.get("revisions", []):   # spans are allowed in revision text too
    for k, v in list(h.items()):
        if isinstance(v, str):
            v = EXP.sub("" if AVAIL else r"\1", v)
            h[k] = tidy(GAP.sub("" if HIDE else r"\1", v))


def empty(b):
    t = b["type"]
    if t in ("p", "note", "equation"):
        return not b.get("text", "").strip(" .")
    if t in ("bullets", "numbered"):
        return not b.get("items")
    if t == "table":
        return not b.get("rows")
    return False


blocks = [b for b in blocks if not empty(b)]

# drop headings with nothing under them (deepest first)
LV = {"h1": 1, "h2": 2, "h3": 3}
changed = True
while changed:
    changed, out = False, []
    for i, b in enumerate(blocks):
        if b["type"] in LV:
            nxt = blocks[i + 1] if i + 1 < len(blocks) else None
            if nxt is None or (nxt["type"] in LV and LV[nxt["type"]] <= LV[b["type"]]):
                changed = True
                continue
        out.append(b)
    blocks = out

C["blocks"] = blocks
C.setdefault("meta", {})["issue"] = {"markers": a.markers, "scope": a.scope}
if HIDE:
    C["register"] = []
    C["meta"] = {k: v for k, v in C["meta"].items()
                 if not (isinstance(v, str) and v.strip().upper() in ("TBA", "TBC", "TBD", "XXX"))}
    if a.register_out:
        json.dump({"meta": {**C["meta"], "title": "Internal Gap Register - not for issue", "toc": False},
                   "history": [], "blocks": [{"type": "p", "text": "Items omitted from the issued document because the information is not yet available, plus unconfirmed and inferred statements. For internal use only."}],
                   "register": reg}, open(a.register_out, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
else:
    C["register"] = reg
json.dump(C, open(a.dst, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
cnt = "  ".join(f"{k}={sum(r['type'] == k for r in reg)}" for k in ("HOLD", "TBC", "INF-H", "INF-M"))
print(f"markers={a.markers} scope={a.scope}  blocks={len(blocks)}  {cnt}" +
      (f"  (register -> {a.register_out})" if HIDE and a.register_out else ""))
