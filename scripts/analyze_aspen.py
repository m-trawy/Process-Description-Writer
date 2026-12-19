#!/usr/bin/env python3
"""
analyze_aspen.py - deterministic pre-processing of an Aspen Plus case for writing
a process description.  The Aspen counterpart of analyze_graph.py.

Usage:
    python analyze_aspen.py case.apwz -o analysis.json [--md analysis.md]
    python analyze_aspen.py case.bkp  -o analysis.json --md analysis.md

Accepts .bkp (plain text), .apwz / .zip (archive holding a .bkp), and .inp.
A .apw is a binary save file and cannot be read: export a .bkp from Aspen
(File > Save As > Aspen Plus Backup) or run, on the Aspen machine,
    python -c "import win32com.client as w; a=w.Dispatch('Apwn.Document'); \
               a.InitFromFile2(r'case.apw'); a.SaveAs(r'case.bkp', True); a.Quit()"

Produces, in the same shape as analyze_graph.py so the rest of the skill is unchanged:
  findings    - model-quality problems (open ends, deactivated specs, dead blocks...)
  nodes       - each block with its role family and section
  sections    - ordered sections, each with equipment in material-flow order
  order       - topological order of the blocks
  terminals   - feeds / products at battery limit
  recycles    - streams that close a loop
  inferences  - candidate statements (motif id, text, confidence, evidence)
plus data a graph cannot carry:
  streams     - converged results per stream (flow, T, P, vapour fraction, composition)
  duties      - utility and duty per block, in MW
  utilities   - utility definitions
  chemistry   - reactor stoichiometry and conversion
  run         - version, run time, status and error text

The writer (Claude) reviews every inference and every finding before using it;
nothing here is final text.
"""
import argparse
import json
import os
import re
import sys
import zipfile
from collections import defaultdict, deque

CAL_S_TO_MW = 4.184e-6          # Aspen stores duty in cal/s for kcal-based unit sets

# Aspen block type -> role family, display name.  Far more reliable than the
# name-regex classification a P&ID graph needs, because the type is explicit.
ROLE_BY_TYPE = {
    "RSTOIC": ("reactor", "stoichiometric reactor"),
    "RYIELD": ("reactor", "yield reactor"),
    "RGIBBS": ("reactor", "equilibrium reactor"),
    "REQUIL": ("reactor", "equilibrium reactor"),
    "RCSTR": ("reactor", "stirred tank reactor"),
    "RPLUG": ("reactor", "plug flow reactor"),
    "RBATCH": ("reactor", "batch reactor"),
    "RADFRAC": ("column", "rigorous distillation column"),
    "DISTL": ("column", "shortcut distillation column"),
    "DSTWU": ("column", "shortcut distillation column"),
    "EXTRACT": ("column", "extraction column"),
    "ABSBR": ("column", "absorber"),
    "HEATX": ("exchanger", "heat exchanger"),
    "MHEATX": ("exchanger", "multi-stream heat exchanger"),
    "HEATER": ("exchanger", "heater or cooler"),
    "HXFLUX": ("exchanger", "heat transfer block"),
    "FLASH2": ("vessel", "two-phase flash vessel"),
    "FLASH3": ("vessel", "three-phase flash vessel"),
    "DECANTER": ("vessel", "decanter"),
    "PUMP": ("pump", "pump"),
    "COMPR": ("compressor", "compressor"),
    "MCOMPR": ("compressor", "multistage compressor"),
    "VALVE": ("valve", "valve"),
    "PIPE": ("line", "pipe segment"),
    "PIPELINE": ("line", "pipeline"),
    "MIXER": ("mixer", "mixer"),
    "FSPLIT": ("splitter", "flow splitter"),
    "SSPLIT": ("splitter", "substream splitter"),
    "SEP": ("separator", "component separator"),
    "SEP2": ("separator", "two-outlet component separator"),
    "CFUGE": ("separator", "centrifuge"),
    "FILTER": ("separator", "filter"),
    "CYCLONE": ("separator", "cyclone"),
    "DRYER": ("separator", "dryer"),
    "CRYSTALLIZER": ("vessel", "crystalliser"),
    "CRUSHER": ("solids", "crusher"),
    "SCREEN": ("solids", "screen"),
    "DESIGN-SPEC": ("control", "design specification"),
    "CALCULATOR": ("control", "calculator"),
    "SENSITIVITY": ("control", "sensitivity study"),
    "OPTIMIZATION": ("control", "optimisation"),
    "TRANSFER": ("control", "transfer block"),
    "BALANCE": ("control", "balance block"),
}
EQUIPMENT_ROLES = {"reactor", "column", "exchanger", "vessel", "pump", "compressor",
                   "mixer", "splitter", "separator", "solids", "valve"}
MAJOR_ROLES = {"reactor", "column", "vessel", "separator"}
NON_FLOWSHEET = {"control"}

# light gases that need a Henry component declaration to flash correctly
HENRY_GASES = {"O2", "N2", "CO2", "H2", "CO", "CH4", "H2S", "NH3", "AR", "ARGON",
               "OXYGEN", "NITROGEN", "METHANE", "HYDROGEN"}
WASTE_WORDS = r"vent|flare|stack|drain|waste|cake|residue|effluent|sewer|slop|purge|bleed|blowdown|off.?gas"


# ===========================================================================
# 1. loading
# ===========================================================================
def load_text(path):
    """Return the Aspen keyword text of a case, whatever container it arrived in."""
    ext = os.path.splitext(path)[1].lower()
    if ext in (".apwz", ".zip"):
        with zipfile.ZipFile(path) as z:
            names = z.namelist()
            cand = [n for n in names if ".bkp" in n.lower()]
            if not cand:
                cand = [n for n in names if n.lower().endswith(".inp")]
            if not cand:
                sys.exit(
                    "no .bkp inside {}.\nThe archive holds: {}\n"
                    "Open the case in Aspen Plus and save a backup "
                    "(File > Save As > Aspen Plus Backup), then run this on the .bkp."
                    .format(os.path.basename(path), ", ".join(names)))
            cand.sort(key=lambda n: (not n.lower().endswith(".bkp"), len(n)))
            raw = z.read(cand[0])
            print("reading {} from the archive".format(cand[0]))
    else:
        raw = open(path, "rb").read()

    if raw[:4] in (b"\xd0\xcf\x11\xe0", b"PK\x03\x04") or b"\x00\x00\x00" in raw[:400]:
        sys.exit(
            "{} looks like a binary Aspen save file (.apw).  It cannot be read "
            "directly.\nExport a backup from Aspen Plus (File > Save As > Aspen Plus "
            "Backup, .bkp) and run this on that file.".format(os.path.basename(path)))
    return raw.decode("latin-1").replace("\r\n", "\n")


def flat(s):
    return re.sub(r"\s+", " ", s)


# ===========================================================================
# 2. parsing
# ===========================================================================
def parse_run(t):
    run = {}
    m = re.search(r'MM\s+"([\d.]+)".*?DATETIME\s+"([^"]+)"', t)
    if m:
        run["version"], run["datetime"] = m.group(1), m.group(2)
    m = re.search(r'DSET RUN-STATUS VERS @VERS \(\s*"[^"]*"\s*"[^"]*"\s*"[^"]*"\s*"([^"]*)"', t)
    if m:
        run["user"] = m.group(1)
    m = re.search(r"DSET RUN-STATUS ERRTXT @\S+ \((.*?)\n \)", t, re.S)
    if m:
        run["errors"] = [x.strip().strip('"') for x in m.group(1).split("\n")
                         if x.strip().strip('"')]
    return run


def parse_blocklist(t):
    """The block library near the top: name, display type, MODEL keyword."""
    m = re.search(r"endlibrary\n;\s*\n(\d+)\n", t)
    if not m:
        return {}, 0
    seg = t[m.end():t.find("? SETUP MAIN")]
    out = {}
    for e in re.finditer(r">VERSION 0\n([^\n]+)\n([^\n]+)\n[^\n]*\n([^\n]+)\n", seg):
        out[e.group(1).strip()] = dict(display=e.group(2).strip(),
                                       model=e.group(3).strip())
    return out, int(m.group(1))


def parse_flowsheet(t):
    """Connectivity: every BLOCK line of the FLOWSHEET paragraph."""
    f = flat(t)
    blocks = {}
    for m in re.finditer(
            r'BLOCK BLKID = "?([\w+./-]+?)"? BLKTYPE = "([\w-]+)" MDLTYPE = "([\w-]+)" '
            r'IN = \(([^)]*)\) OUT = \(([^)]*)\)', f):
        bid, btype, mtype, ins, outs = m.groups()

        def ports(s):
            toks = s.split()
            return [toks[i] for i in range(0, len(toks), 2)]
        blocks[bid] = dict(type=btype.upper(), model=mtype,
                           ins=ports(ins), outs=ports(outs))
    return blocks


def parse_definitions(t):
    """Specification paragraph for every block, keyed by block id."""
    out = {}
    for m in re.finditer(
            r'\?\s+BLOCK\s+([\w-]+)\s+"?([\w+./-]+?)"?\s+\?\s+;(.*?)(?=\?\s+(?:BLOCK|STREAM|'
            r'CONVERGENCE|DESIGN-SPEC|SETUP|PROPERTIES|UTILITY|"DESIGN-SPEC"|STREAM-LIB)\s)',
            t, re.S):
        btype, bid, body = m.group(1).upper(), m.group(2), m.group(3)
        body = re.split(r'"SS-FLOWEMBED"', body)[0]
        body = flat(body)
        params = {}
        for p in re.finditer(r"([A-Z][\w-]*)\s*=\s*(\"[^\"]*\"|[-\w.+]+)", body):
            k, v = p.group(1), p.group(2).strip('"')
            if k in ("SUBSTREAM", "PARAM-STREAM", "COMPS", "SID"):
                continue
            params.setdefault(k, v)
        out[bid] = dict(type=btype, raw=body[:1200], params=params)
    return out


def num(tok):
    if tok in ("*", "?"):
        return float("nan")
    try:
        return float(tok.replace("D", "E"))
    except ValueError:
        return float("nan")


def _balanced(t, start):
    """Read a parenthesised list from `start`, honouring quoted names that may
    themselves contain parentheses - e.g. "NH4)2SO4"."""
    depth, i, q, out = 0, start, False, []
    while i < len(t):
        c = t[i]
        if c == '"':
            q = not q
        elif not q and c == "(":
            depth += 1
            if depth == 1:
                out = []
                i += 1
                continue
        elif not q and c == ")":
            depth -= 1
            if depth == 0:
                return "".join(out)
        if depth >= 1:
            out.append(c)
        i += 1
    return "".join(out)


def _tokens(s):
    return [x.strip('"') for x in re.findall(r'"[^"]*"|\S+', s)]


def parse_components(t):
    """Component list, in the order Aspen stores stream results."""
    ids = []
    m = re.search(r"IDSET ID_NCC \(COMPONENTS\)\s*\(", t)
    if m:
        ids = _tokens(_balanced(t, m.end() - 1))
    if not ids:
        seen, ids = set(), []
        for c in re.findall(r'COMPONENTS CID = ("[^"]+"|\S+)', t):
            c = c.strip('"')
            if c not in seen:
                seen.add(c)
                ids.append(c)
    method = None
    m = re.search(r"GPROPERTIES GBASEOPSET = (\S+)", t)
    if m:
        method = m.group(1)
    henry = bool(re.search(r"HENRY-COMPS|COMP-GROUP\s|\bHC-\d", t))
    return ids, method, henry


def parse_streams(t, comps):
    """Converged stream results from the STR_MAIN records."""
    n = len(comps)
    calib = [None]
    out = {}
    pat = re.compile(
        r'DSET STREAM MATERIAL ("[^"]*"|\S+) STR_MAIN @\S+ \((.*?)\)\s*\n (?=DSET|IDSET|LSET)',
        re.S)
    for m in pat.finditer(t):
        name = m.group(1).strip('"')
        toks = re.sub(r"<\d+>", " ", m.group(2)).split()
        hdr, i = [], 0
        while len(hdr) < 4 and i < len(toks):
            tok = toks[i]
            if tok.startswith('"') and not tok.endswith('"'):
                j = i
                while j + 1 < len(toks) and not toks[j].endswith('"'):
                    j += 1
                tok = " ".join(toks[i:j + 1])
                i = j
            hdr.append(tok.strip('"'))
            i += 1
        vals = [num(x) for x in toks[i:]]
        if len(vals) < 4 * n + 6:
            continue
        nn = calib[0] or n
        mass = vals[2 * nn:3 * nn]
        rest = vals[4 * nn:]
        if calib[0] is None:
            # the component count must reproduce the stored total mass flow;
            # if it does not, the component list was mis-read - find the n that works
            for cand in [n] + list(range(max(1, n - 6), n + 7)):
                if len(vals) < 4 * cand + 6:
                    continue
                tot = vals[4 * cand + 1]
                if tot and tot == tot and abs(sum(vals[2 * cand:3 * cand]) - tot) < max(1e-3, 1e-4 * abs(tot)):
                    calib[0] = cand
                    break
            if calib[0] and calib[0] != n:
                print("WARNING: component list has {} entries but the stream records hold "
                      "{}; using {}.".format(n, calib[0], calib[0]))
            nn = calib[0] or n
            mass = vals[2 * nn:3 * nn]
            rest = vals[4 * nn:]
        out[name] = dict(
            source=hdr[0] if hdr[0] != "*" else None,
            dest=hdr[1] if hdr[1] != "*" else None,
            phase=hdr[2],
            kmol_h=round(rest[0], 4), kg_h=round(rest[1], 3),
            T_C=round(rest[3], 2), P_bar=round(rest[4], 4), vfrac=round(rest[5], 4),
            mass={c: round(v, 3) for c, v in zip(comps, mass) if abs(v) > 1e-9},
        )
    return out


def parse_duties(t):
    """Utility assignment and duty per block, converted to MW."""
    out = {}
    for m in re.finditer(r'DSET BLOCK (\S+) ("[^"]*"|\S+) FLWUTL @\S+ \((.*?)\)', t, re.S):
        bid = m.group(2).strip('"')
        f = re.sub(r"<\d+>", " ", m.group(3)).split()
        if not f:
            continue
        util = f[0]
        v = [None if x == "*" else num(x) for x in f[1:]]
        duty = v[2] if len(v) > 2 and v[2] is not None else None
        out[bid] = dict(utility=util,
                        utility_flow=v[0] if v else None,
                        duty_MW=round(duty * CAL_S_TO_MW, 4) if duty else 0.0)
    for m in re.finditer(r'DSET BLOCK (\S+) ("[^"]*"|\S+) RES_W @\S+ \((.*?)\)', t, re.S):
        bid = m.group(2).strip('"')
        out.setdefault(bid, {})["has_shaft_work"] = True
    return out


def parse_utilities(t):
    out = {}
    chunks = re.split(r"\?\s+UTILITY\s+", t)[1:]
    for ch in chunks:
        m = re.match(r"(\w+)\s+\?", ch)
        if not m:
            continue
        uid = m.group(1)
        body = flat(re.split(r"\?\s+(?:UTILITY|BLOCK|STREAM|PROPERTIES|SETUP)\s", ch)[0])
        d = {}
        for k in ("TIN", "TOUT", "PRES", "UTILITY-TYPE", "MIN-TAPP", "VFRAC"):
            mm = re.search(k + r"\s*=\s*([-\w.+]+)", body)
            if mm:
                d[k] = mm.group(1)
        mm = re.search(r'DESCRIPTION\s*=\s*"([^"]*)"', body)
        if mm:
            d["description"] = mm.group(1)
        out[uid] = d
    return out


def parse_chemistry(t):
    """Stoichiometry and conversion of every stoichiometric reactor."""
    out = {}
    for m in re.finditer(r"BLOCK RSTOIC\s+\"?([\w-]+)\"?\s+\?(.*?)(?=\?\s+BLOCK|\Z)", t, re.S):
        bid, body = m.group(1), flat(m.group(2))
        body = re.split(r'"SS-FLOWEMBED"', body)[0]
        reac, prod = [], []
        for s in re.finditer(r'STOIC REACNO = (\d+) STOIC-CID = ("[^"]+"|\S+).*?COEF = ([-\d.]+)', body):
            reac.append((s.group(2).strip('"'), float(s.group(3))))
        for s in re.finditer(r'STOIC1 REACNO1 = (\d+) STOIC-CID1 = ("[^"]+"|\S+).*?COEF1 = ([-\d.]+)', body):
            prod.append((s.group(2).strip('"'), float(s.group(3))))
        conv = re.search(r"CONVEX.*?KEY-CID = (\"[^\"]+\"|\S+) CONV = ([\d.]+)", body)
        temp = re.search(r"PARAM TEMP = ([-\d.]+)", body)
        pres = re.search(r"PRES = ([-\d.]+)", body)
        out[bid] = dict(reactants=reac, products=prod,
                        key=conv.group(1).strip('"') if conv else None,
                        conversion=float(conv.group(2)) if conv else None,
                        T_C=float(temp.group(1)) if temp else None,
                        P=float(pres.group(1)) if pres else None)
    return out


def parse_disabled(t):
    """Objects Aspen is told to ignore - a silent source of wrong results."""
    m = re.search(r"\?\s+DISABLE\s+\?(.{0,600}?)(?=GRAPHICS_BACKUP|\?\s+[A-Z])", t, re.S)
    if not m:
        return {}
    body, out = flat(m.group(1)), {}
    for kind in ("STREAM", "DESIGN-SPEC", "BLOCK", "CONSTRAINT", "CALCULATOR", "SENSITIVITY"):
        mm = re.search(kind + r"\s+LIST\s*=\s*\(([^)]*)\)", body)
        if mm:
            out[kind] = mm.group(1).split()
    return out


# ===========================================================================
# 3. analysis
# ===========================================================================
def analyse(t, path):
    comps, method, henry_declared = parse_components(t)
    blocklist, listed_count = parse_blocklist(t)
    fs = parse_flowsheet(t)
    defs = parse_definitions(t)
    streams = parse_streams(t, comps)
    duties = parse_duties(t)
    utils = parse_utilities(t)
    chem = parse_chemistry(t)
    disabled = parse_disabled(t)
    run = parse_run(t)

    findings, inferences = [], []
    seq = [0]

    def infer(motif, text, conf, evidence, section=None, safety=False):
        seq[0] += 1
        inferences.append(dict(id="INF-{:03d}".format(seq[0]), motif=motif, text=text,
                               confidence=conf, evidence=evidence, section=section,
                               safety_related=safety))

    def find(kind, detail, **kw):
        d = dict(type=kind, detail=detail)
        d.update(kw)
        findings.append(d)

    # ---------- nodes
    nodes = {}
    for bid, b in fs.items():
        role, disp = ROLE_BY_TYPE.get(b["type"], ("unknown", b["model"]))
        nodes[bid] = dict(tag=bid, name=disp, role=role, aspen_type=b["type"],
                          model=b["model"], ins=b["ins"], outs=b["outs"],
                          params=defs.get(bid, {}).get("params", {}),
                          duty=duties.get(bid, {}))
    for bid, meta in blocklist.items():
        if bid not in nodes:
            role, disp = ROLE_BY_TYPE.get(meta["model"].upper(), ("control", meta["display"]))
            nodes[bid] = dict(tag=bid, name=disp, role=role, aspen_type=meta["model"],
                              model=meta["display"], ins=[], outs=[], params={}, duty={})

    PROC = [b for b in fs]
    E, Ein = defaultdict(list), defaultdict(list)
    producer, consumer = {}, {}
    for bid, b in fs.items():
        for s in b["outs"]:
            producer[s] = bid
        for s in b["ins"]:
            consumer[s] = bid
    for bid, b in fs.items():
        for s in b["outs"]:
            if s in consumer:
                E[bid].append((consumer[s], s))
                Ein[consumer[s]].append((bid, s))

    # ---------- terminals
    feeds = sorted(s for s in consumer if s not in producer)
    products = sorted(s for s in producer if s not in consumer)
    terminals = dict(feeds=feeds, products=products)

    # ---------- open ends and dead streams (the commonest Aspen PD problem)
    for s in products:
        r = streams.get(s, {})
        kg = r.get("kg_h")
        if kg is not None and kg == kg and kg > 0:
            bearing = sorted(((c, v) for c, v in (r.get("mass") or {}).items() if v > 0.01),
                             key=lambda x: -x[1])[:3]
            find("open_end", "{} ({:.0f} kg/h from {}) has no destination block. "
                             "Main components: {}.".format(
                                 s, kg, producer.get(s), ", ".join(c for c, _ in bearing)),
                 stream=s, block=producer.get(s), kg_h=kg)
    for s, r in streams.items():
        if r.get("kg_h") == 0 and s in producer:
            find("zero_flow_stream",
                 "{} carries no flow; the branch from {} is inactive.".format(s, producer.get(s)),
                 stream=s, block=producer.get(s))

    # ---------- deactivated objects
    for kind, items in disabled.items():
        if items:
            find("deactivated_" + kind.lower().replace("-", "_"),
                 "{} {} {} deactivated in this run, so {} not enforced.".format(
                     kind.title(), ", ".join(items), "is" if len(items) == 1 else "are",
                     "its specification is" if len(items) == 1 else "their specifications are"),
                 items=items)

    # ---------- run warnings
    for e in run.get("errors", []):
        find("run_warning", e)

    # ---------- blocks that do nothing
    for bid, b in fs.items():
        p = nodes[bid]["params"]
        d = duties.get(bid, {})
        if b["type"] in ("HEATER", "HEATX") and p.get("SPEC-OPT") == "PD" and \
                p.get("DUTY") in ("0.", "0", "0.0") and "TEMP" in p:
            find("inactive_block",
                 "{} carries a temperature specification of {} C but is configured with a "
                 "fixed zero duty, so it transfers no heat.".format(bid, p.get("TEMP")),
                 block=bid)
        elif b["type"] == "HEATER" and d.get("duty_MW") == 0.0 and d.get("utility"):
            ins = [streams.get(s, {}) for s in b["ins"]]
            outs = [streams.get(s, {}) for s in b["outs"]]
            if ins and outs and ins[0].get("T_C") == outs[0].get("T_C"):
                find("inactive_block",
                     "{} has zero duty and its outlet temperature equals its inlet; "
                     "it has no effect on the flowsheet.".format(bid), block=bid)

    # ---------- utilities referenced but never defined
    used = {d.get("utility") for d in duties.values() if d.get("utility")}
    for u in sorted(used - set(utils) - {"ELECTR"}):
        find("undefined_utility",
             "Utility {} is referenced by {} block(s) but has no utility definition in the "
             "case, so Aspen is applying a default supply and return condition.".format(
                 u, sum(1 for d in duties.values() if d.get("utility") == u)),
             utility=u)

    # ---------- utility definitions that contradict their own description
    for uid, d in utils.items():
        desc = d.get("description") or ""
        nums = re.findall(r"(-?\d+(?:\.\d+)?)\s*(?:C|degC)\b", desc)
        have = [d.get("TIN"), d.get("TOUT")]
        if len(nums) >= 2 and all(have):
            try:
                if abs(float(nums[0]) - float(have[0])) > 0.5 or \
                        abs(float(nums[1]) - float(have[1])) > 0.5:
                    find("utility_description_mismatch",
                         "Utility {} is defined with inlet {} C and outlet {} C, but its "
                         "description reads \"{}\". The description is not what the case "
                         "uses; quote the parameters, not the description."
                         .format(uid, have[0], have[1], desc), utility=uid)
            except ValueError:
                pass
    for uid, d in utils.items():
        if d.get("UTILITY-TYPE") == "WATER" and d.get("TIN") and d.get("TOUT"):
            try:
                rise = float(d["TOUT"]) - float(d["TIN"])
                if rise and rise < 6:
                    find("narrow_utility_temperature_rise",
                         "Utility {} is defined with a {:.0f} K rise ({} to {} C). A narrow "
                         "rise inflates every cooling water flow in the case in direct "
                         "proportion; reconcile it with the plant utility basis before "
                         "quoting circulation rates.".format(
                             uid, rise, d["TIN"], d["TOUT"]), utility=uid)
            except ValueError:
                pass

    # ---------- dissolved gases without a Henry declaration
    gases = [c for c in comps if c.upper().split("-")[0] in HENRY_GASES]
    if gases and not henry_declared:
        liq = []
        for s, r in streams.items():
            if r.get("vfrac", 1) < 0.02 and r.get("kg_h", 0) > 0:
                g = sum(v for c, v in (r.get("mass") or {}).items()
                        if c.upper().split("-")[0] in HENRY_GASES)
                if g > 0.01 * max(r.get("kg_h", 1), 1):
                    liq.append((s, g, r["kg_h"]))
        if liq:
            liq.sort(key=lambda x: -x[1])
            find("henry_components_not_declared",
                 "{} are present but no Henry component group is declared, so they are "
                 "treated as ordinary condensable components. {} liquid stream(s) carry more "
                 "than 1 wt% dissolved gas, the largest being {} with {:.0f} kg/h. Any vacuum, "
                 "venting or degassing duty derived from this case rests on that assumption."
                 .format(", ".join(gases), len(liq), liq[0][0], liq[0][1]),
                 components=gases, streams=[x[0] for x in liq[:5]])

    # ---------- separator outlets that may be crossed
    for bid, b in fs.items():
        if b["type"] not in ("SEP", "SEP2", "FLASH2", "SSPLIT", "CFUGE", "FILTER"):
            continue
        outs = [(s, streams.get(s, {})) for s in b["outs"]]
        outs = [(s, r) for s, r in outs if r.get("kg_h")]
        if len(outs) < 2:
            continue
        # the outlet richest in the heaviest non-water component is the "valuable" one
        def richness(r):
            m = r.get("mass") or {}
            tot = sum(m.values()) or 1
            return max(((v / tot, c) for c, v in m.items()
                        if c.upper() not in ("WATER", "H2O")), default=(0, None))
        ranked = sorted(((richness(r)[0], s, r) for s, r in outs), reverse=True)
        rich_s = ranked[0][1]
        if rich_s in products and any(s not in products for s, _ in outs):
            find("possible_crossed_outlets",
                 "{}: the outlet richest in product, {}, has no destination while a leaner "
                 "outlet continues downstream. Check the two outlets are not transposed."
                 .format(bid, rich_s), block=bid, stream=rich_s)

    # ---------- block mass balance
    for bid, b in fs.items():
        if b["type"] in ("DESIGN-SPEC", "CALCULATOR"):
            continue
        si = [streams.get(s, {}).get("kg_h") for s in b["ins"]]
        so = [streams.get(s, {}).get("kg_h") for s in b["outs"]]
        if any(v is None for v in si + so) or not si or not so:
            continue
        ti, to = sum(si), sum(so)
        if ti > 1 and abs(ti - to) / ti > 0.001:
            find("mass_imbalance",
                 "{}: {:.1f} kg/h in against {:.1f} kg/h out ({:+.2%}).".format(
                     bid, ti, to, (to - ti) / ti), block=bid)

    # ---------- recycles
    color, back = {}, []

    def dfs(u):
        color[u] = 1
        for v, s in E[u]:
            if color.get(v) == 1:
                back.append((u, v, s))
            elif v not in color:
                dfs(v)
        color[u] = 2
    sys.setrecursionlimit(10000)
    for b in PROC:
        if b not in color:
            dfs(b)
    back_set = {(u, v) for u, v, _ in back}
    recycles = [dict(**{"from": u, "to": v, "stream": s}) for u, v, s in back]
    for u, v, s in back:
        infer("A03", "Stream {} returns material from {} to {}: a recycle.".format(s, u, v),
              "H", [u, v, s])

    # ---------- topological order
    indeg = defaultdict(int)
    for u in PROC:
        for v, _ in E[u]:
            if (u, v) not in back_set:
                indeg[v] += 1
    q = deque(sorted(b for b in PROC if indeg[b] == 0))
    order = []
    while q:
        u = q.popleft()
        order.append(u)
        for v, _ in E[u]:
            if (u, v) in back_set:
                continue
            indeg[v] -= 1
            if indeg[v] == 0:
                q.append(v)
    order += [b for b in PROC if b not in order]
    rank = {b: i for i, b in enumerate(order)}

    # ---------- sections: cluster the train around its major equipment
    equip = [b for b in PROC if nodes[b]["role"] in EQUIPMENT_ROLES]
    majors = [b for b in equip if nodes[b]["role"] in MAJOR_ROLES]
    und = defaultdict(set)
    for u in PROC:
        for v, _ in E[u]:
            und[u].add(v)
            und[v].add(u)
    for b in equip:
        if b in majors:
            nodes[b]["section"] = "{} section".format(b)
            continue
        best, dq, seen = None, deque([b]), {b}
        while dq:
            x = dq.popleft()
            if x in majors:
                best = x
                break
            for y in sorted(und[x]):
                if y not in seen:
                    seen.add(y)
                    dq.append(y)
        nodes[b]["section"] = "{} section".format(best) if best else "Unassigned"
    sec_items = defaultdict(list)
    for b in equip:
        sec_items[nodes[b]["section"]].append(b)
    sections = []
    for s, items in sec_items.items():
        items.sort(key=lambda x: rank.get(x, 10 ** 6))
        sections.append(dict(name=s, equipment=items,
                             first_rank=min(rank.get(x, 10 ** 6) for x in items)))
    main_products = [s for s in products
                     if not re.search(WASTE_WORDS, s, re.I)
                     and (streams.get(s, {}).get("kg_h") or 0) > 0]
    main_set = set()
    for s in main_products:
        b = producer.get(s)
        dq, seen = deque([b]), {b}
        while dq:
            x = dq.popleft()
            main_set.add(x)
            for u, _ in Ein[x]:
                if u not in seen:
                    seen.add(u)
                    dq.append(u)
    for s_ in sections:
        s_["main_path"] = any(x in main_set for x in s_["equipment"])
    sections.sort(key=lambda s: (0 if s["main_path"] else 1, s["first_rank"]))
    for s_ in sections:
        s_.pop("first_rank")

    def sec_of(b):
        return nodes.get(b, {}).get("section")

    # ---------- motifs
    for bid, c in chem.items():
        if c.get("conversion") is not None:
            lhs = " + ".join("{:g} {}".format(abs(v), k) for k, v in c["reactants"])
            rhs = " + ".join("{:g} {}".format(v, k) for k, v in c["products"])
            infer("A10", "{} converts {:.1%} of {} at {} C following {} -> {}.".format(
                bid, c["conversion"], c["key"], c["T_C"], lhs, rhs),
                "H", [bid], sec_of(bid))

    for bid, b in fs.items():
        role, p, d = nodes[bid]["role"], nodes[bid]["params"], duties.get(bid, {})
        ins = [(s, streams.get(s, {})) for s in b["ins"]]
        outs = [(s, streams.get(s, {})) for s in b["outs"]]
        if role == "exchanger" and d.get("duty_MW"):
            direction = "heats" if d["duty_MW"] > 0 else "cools"
            if outs and outs[0][1].get("T_C") is not None:
                infer("A20", "{} {} its stream to {:.1f} C using {:.2f} MW of {}.".format(
                    bid, direction, outs[0][1]["T_C"], abs(d["duty_MW"]), d.get("utility", "utility")),
                    "H", [bid], sec_of(bid))
        if b["type"] in ("FLASH2", "FLASH3") and len(outs) >= 2:
            if p.get("DUTY") in ("0.", "0.0", "0") :
                infer("A21", "{} operates adiabatically at {} bar, separating the vapour "
                             "raised upstream from the liquid.".format(bid, p.get("PRES")),
                      "H", [bid], sec_of(bid))
        if role == "pump":
            if p.get("PRES"):
                infer("A22", "{} raises its stream to {} bar.".format(bid, p.get("PRES")),
                      "H", [bid], sec_of(bid))
            elif p.get("DELP"):
                infer("A22", "{} develops {} bar differential.".format(bid, p.get("DELP")),
                      "H", [bid], sec_of(bid))
        if role == "mixer" and len(b["ins"]) >= 2:
            infer("A24", "{} combines {} into a single stream ({}).".format(
                bid, ", ".join(b["ins"]), b["outs"][0] if b["outs"] else "-"),
                "H", [bid], sec_of(bid))
        elif role == "mixer":
            infer("A24", "{} is a single-inlet vessel holding inventory between {} and {}."
                  .format(bid, b["ins"][0] if b["ins"] else "-",
                          b["outs"][0] if b["outs"] else "-"),
                  "M", [bid], sec_of(bid))
        if role == "splitter" and len(outs) >= 2:
            tot = sum(x[1].get("kg_h", 0) or 0 for x in outs) or 1
            parts = ", ".join("{} {:.1%}".format(s_, (r_.get("kg_h", 0) or 0) / tot)
                              for s_, r_ in outs)
            small = [s_ for s_, r_ in outs if 0 < (r_.get("kg_h", 0) or 0) / tot < 0.05]
            txt = "{} divides its feed: {}.".format(bid, parts)
            if small:
                txt += (" The small fraction to {} has the character of a bleed or purge; "
                        "confirm its purpose.".format(", ".join(small)))
            infer("A25", txt, "H" if not small else "M", [bid], sec_of(bid))
        if b["type"] in ("SEP", "SEP2", "CFUGE", "FILTER") and len(outs) == 2:
            a, bb = outs[0], outs[1]
            if a[1].get("kg_h") and bb[1].get("kg_h"):
                infer("A23", "{} splits {:.0f} kg/h into {:.0f} kg/h ({}) and {:.0f} kg/h "
                             "({}).".format(bid, sum(x[1].get("kg_h", 0) for x in ins),
                                            a[1]["kg_h"], a[0], bb[1]["kg_h"], bb[0]),
                      "H", [bid], sec_of(bid))
        if role == "compressor" and outs and outs[0][1].get("T_C", 0) > 150:
            infer("A30", "{} discharges at {:.0f} C; confirm the machine type and whether "
                         "hot surface protection is required.".format(bid, outs[0][1]["T_C"]),
                  "M", [bid], sec_of(bid), safety=True)
        if role == "vessel" and (outs and (outs[0][1].get("P_bar") or 1) < 0.9):
            infer("A31", "{} operates below atmospheric pressure at {:.3f} bara and requires "
                         "external pressure design.".format(bid, outs[0][1]["P_bar"]),
                  "H", [bid], sec_of(bid), safety=True)

    # equipment with no motif at all
    covered = {e for i in inferences for e in i["evidence"]}
    for b in equip:
        if b not in covered and not nodes[b]["params"] and not duties.get(b):
            find("no_motif_for_equipment",
                 "{} ({}): no motif matched; describe from its specification, and treat its "
                 "function as a HOLD if the case does not state it.".format(b, nodes[b]["name"]),
                 block=b)

    return dict(
        meta=dict(source=os.path.basename(path), blocks=len(fs), listed=listed_count,
                  streams=len(streams), property_method=method, components=comps,
                  henry_declared=henry_declared),
        run=run, findings=findings,
        nodes={k: {kk: vv for kk, vv in v.items() if kk != "params"} for k, v in nodes.items()},
        sections=sections, order=order, terminals=terminals, recycles=recycles,
        inferences=inferences, streams=streams, duties=duties, utilities=utils,
        chemistry=chem, disabled=disabled)


# ===========================================================================
# 4. markdown
# ===========================================================================
def write_md(r, path):
    m, L = r["meta"], []
    L += ["# Aspen case analysis - {}".format(m["source"]), ""]
    L += ["Aspen version {} | run {} | {} blocks, {} streams | property method {}".format(
        r["run"].get("version", "?"), r["run"].get("datetime", "?"),
        m["blocks"], m["streams"], m["property_method"] or "?"), ""]

    L += ["## Findings (fix in the model, or raise as a HOLD)", ""]
    if r["findings"]:
        by = defaultdict(list)
        for f in r["findings"]:
            by[f["type"]].append(f)
        for kind in sorted(by):
            L.append("**{}**".format(kind.replace("_", " ")))
            L += ["- " + f["detail"] for f in by[kind]]
            L.append("")
    else:
        L += ["- none", ""]

    L += ["## Battery limits", "", "| Stream | Direction | kg/h | T C | P bara | Block |",
          "|---|---|---|---|---|---|"]
    for kind, key in (("feeds", "to"), ("products", "from")):
        for s in r["terminals"][kind]:
            st = r["streams"].get(s, {})
            blk = st.get("dest") if kind == "feeds" else st.get("source")
            L.append("| {} | {} | {} | {} | {} | {} |".format(
                s, kind[:-1], st.get("kg_h", "-"), st.get("T_C", "-"),
                st.get("P_bar", "-"), blk or "-"))
    L.append("")

    L += ["## Sections in material-flow order", ""]
    for i, s in enumerate(r["sections"], 1):
        tail = "" if s["main_path"] else "  _(off the main product path)_"
        L.append("{}. **{}**{}".format(i, s["name"], tail))
        L.append("   " + " -> ".join(s["equipment"]))
    L.append("")

    if r["chemistry"]:
        L += ["## Chemistry", ""]
        for bid, c in r["chemistry"].items():
            if not c["reactants"]:
                continue
            lhs = " + ".join("{:g} {}".format(abs(v), k) for k, v in c["reactants"])
            rhs = " + ".join("{:g} {}".format(v, k) for k, v in c["products"])
            L.append("- **{}** at {} C: `{} -> {}`, {} conversion of {}".format(
                bid, c["T_C"], lhs, rhs,
                "{:.1%}".format(c["conversion"]) if c["conversion"] else "?", c["key"]))
        L.append("")

    duties = [(b, d) for b, d in r["duties"].items() if d.get("duty_MW")]
    if duties:
        L += ["## Duties", "", "| Block | Utility | Duty MW | Utility flow kg/h |",
              "|---|---|---|---|"]
        for b, d in sorted(duties, key=lambda x: -abs(x[1].get("duty_MW") or 0)):
            L.append("| {} | {} | {:.3f} | {} |".format(
                b, d.get("utility", "-"), d.get("duty_MW", 0),
                "{:,.0f}".format(d["utility_flow"]) if d.get("utility_flow") else "-"))
        L.append("")

    if r["utilities"]:
        L += ["## Utility definitions", ""]
        for u, d in r["utilities"].items():
            L.append("- **{}**: {}".format(u, ", ".join(
                "{} {}".format(k, v) for k, v in d.items() if k != "description")))
        L.append("")

    L += ["## Recycles", ""]
    L += ["- {} -> {} via {}".format(x["from"], x["to"], x["stream"])
          for x in r["recycles"]] or ["- none"]
    L += ["", "## Candidate inferences (review every one before use)", "",
          "| ID | Motif | Conf | Section | Statement |", "|---|---|---|---|---|"]
    for i in r["inferences"]:
        L.append("| {} | {} | {}{} | {} | {} |".format(
            i["id"], i["motif"], i["confidence"],
            " SAFETY" if i["safety_related"] else "", i["section"] or "", i["text"]))
    open(path, "w", encoding="utf-8").write("\n".join(L) + "\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("case", help=".bkp, .apwz, .zip or .inp")
    ap.add_argument("-o", "--out", default="analysis.json")
    ap.add_argument("--md", help="also write a readable markdown summary")
    a = ap.parse_args()

    t = load_text(a.case)
    r = analyse(t, a.case)
    json.dump(r, open(a.out, "w", encoding="utf-8"), indent=1)
    if a.md:
        write_md(r, a.md)
    print("blocks={} streams={} sections={} recycles={} inferences={} findings={} -> {}"
          .format(r["meta"]["blocks"], r["meta"]["streams"], len(r["sections"]),
                  len(r["recycles"]), len(r["inferences"]), len(r["findings"]), a.out))
    bad = defaultdict(int)
    for f in r["findings"]:
        bad[f["type"]] += 1
    for k, v in sorted(bad.items(), key=lambda x: -x[1]):
        print("  {:<34} {}".format(k, v))


if __name__ == "__main__":
    main()
