#!/usr/bin/env python3
"""
convert_pidkg.py - turn a PID Knowledge Graph (from the pid-to-kg skill,
https://github.com/ScottDuncanAI/PID-to-Knowledge-Graph) into the process-graph JSON that
analyze_graph.py reads, so the rest of the chain is unchanged.

Usage:
    python convert_pidkg.py <kg> -o graph.json [--md conversion.md]

<kg> is one of:
    work/<plant>/kg/graph.json    the knowledge graph written by pid-to-kg's build_kg.py (preferred)
    work/<plant>                  a pid-to-kg work folder; kg/graph.json is used if present,
                                  otherwise the per-sheet readings in extract/page_*.json
    work/<plant>/extract          the per-sheet readings on their own

What it does:
  - keeps equipment, battery limits, and the tagged in-line items a PD talks about
    (control, on/off and relief valves, restriction orifices, tagged check valves);
  - walks the drawn flow through pipe segments, untagged valves, fittings, in-line
    instruments and paired off-page connectors, so each kept item is joined to the next
    kept item downstream by one line, carrying its line number and service code;
  - turns control loops into {tag, variable, measures, actsOn, type, resets}; a cascade
    master gets resets = the slave loop, ratio loops keep type "ratio";
  - carries interlocks, drawings, equipment data (size, design, material, driver ...),
    instrument alarms and the reader's QA issues through for the writer.

Nothing is invented. A value the graph does not hold is left out, so it becomes a HOLD
downstream. Standard library only.
"""
import argparse, glob, json, os, re, sys
from collections import defaultdict

# ---------- class / role mapping (pid-to-kg kind -> DEXPI-style class, analyze_graph role)
EQUIP = {
    "pump": ("CentrifugalPump", "pump"), "centrifugal_pump": ("CentrifugalPump", "pump"),
    "positive_displacement_pump": ("ReciprocatingPump", "pump"), "metering_pump": ("MeteringPump", "pump"),
    "slurry_pump": ("CentrifugalPump", "pump"), "sump_pump": ("CentrifugalPump", "pump"),
    "compressor": ("Compressor", "compressor"), "blower": ("Blower", "compressor"), "fan": ("Fan", "compressor"),
    "heat_exchanger": ("HeatExchanger", "exchanger"), "cooler": ("HeatExchanger", "exchanger"),
    "condenser": ("HeatExchanger", "exchanger"), "reboiler": ("HeatExchanger", "exchanger"),
    "exchanger": ("HeatExchanger", "exchanger"),
    "heater": ("Heater", "heater"), "boiler": ("Boiler", "heater"), "furnace": ("Furnace", "heater"),
    "column": ("ProcessColumn", "column"), "scrubber": ("ProcessColumn", "column"),
    "reactor": ("Reactor", "reactor"), "agitated_tank": ("StirredTankReactor", "reactor"), "kiln": ("Kiln", "reactor"),
    "tank": ("Tank", "tank"), "silo": ("Silo", "tank"), "bin": ("Bin", "tank"), "hopper": ("Hopper", "tank"),
    "sump": ("Sump", "tank"), "pond": ("Pond", "tank"), "box": ("Tank", "tank"),
    "vessel": ("Vessel", "vessel"), "pressure_vessel": ("Vessel", "vessel"), "drum": ("Drum", "vessel"),
    "separator": ("Separator", "vessel"), "clarifier": ("Clarifier", "vessel"), "thickener": ("Thickener", "vessel"),
    "filter": ("Filter", "filter"), "filter_press": ("FilterPress", "filter"), "membrane_filter": ("MembraneFilter", "filter"),
    "strainer_unit": ("Strainer", "filter"), "screen": ("Screen", "filter"), "cyclone": ("Cyclone", "filter"),
    "hydrocyclone": ("Hydrocyclone", "filter"), "centrifuge": ("Centrifuge", "filter"),
    "mixer": ("Mixer", "mixer"), "static_mixer": ("StaticMixer", "mixer"), "agitator": ("Agitator", "mixer"),
    "package_unit": ("PackageUnit", "package"), "package": ("PackageUnit", "package"),
}
COMP = {  # components kept as nodes when tagged
    "control_valve": ("OperatedValve", "control_valve"), "on_off_valve": ("OperatedValve", "control_valve"),
    "solenoid_valve": ("OperatedValve", "control_valve"), "motor_operated_valve": ("OperatedValve", "control_valve"),
    "three_way_valve": ("OperatedValve", "control_valve"), "pressure_regulator": ("SelfOperatedValve", "control_valve"),
    "relief_valve": ("SafetyValve", "relief"), "rupture_disc": ("RuptureDisc", "relief"),
    "vacuum_breaker": ("VacuumBreaker", "relief"), "check_valve": ("CheckValve", "check"),
    "restriction_orifice": ("RestrictionOrifice", "valve"), "flame_arrestor": ("FlameArrestor", "valve"),
}
ALWAYS_KEEP = {"control_valve", "on_off_valve", "motor_operated_valve", "three_way_valve", "relief_valve", "rupture_disc"}
LINE_SERVICE = re.compile(r'^[\d\-/\. ]+"?\s*-\s*([A-Z]{1,5})\s*-')


def norm_tag(t):
    return re.sub(r"[\s_]+", "-", str(t).strip().upper()) if t else None


def service_of(line_no, service=None):
    if service:
        return str(service).upper()
    m = LINE_SERVICE.match(line_no or "")
    return m.group(1) if m else None


def isa_letters(tag):
    m = re.match(r"^([A-Z]+)-", tag or "")
    return m.group(1) if m else ""


def is_controller(tag):
    L = isa_letters(tag)
    return len(L) >= 2 and "C" in L[1:] and not L.endswith("V")


# ---------- reader 1: pid-to-kg graph.json
def read_graph_json(path):
    G = json.load(open(path, encoding="utf-8"))
    nodes = {n["id"]: n for n in G.get("nodes", [])}
    edges = G.get("edges", [])
    flows = [(e["source"], e["target"], (e.get("attributes") or {}).get("line_number")) for e in edges if e["type"] == "FLOWS_TO"]
    # a segment's own line number wins over the edge's
    for i, (s, t, ln) in enumerate(flows):
        for x in (s, t):
            n = nodes.get(x, {})
            if n.get("type") == "PipeSegment" and not ln:
                ln = (n.get("attributes") or {}).get("line_number") or n.get("tag")
        flows[i] = (s, t, ln)
    measures = defaultdict(list)
    for e in edges:
        if e["type"] == "MEASURES":
            measures[e["source"]].append(e["target"])
    loops, interlocks = [], []
    for n in nodes.values():
        if n.get("type") != "ControlLoop":
            continue
        a = n.get("attributes") or {}
        rec = {"id": n["id"], "key": n.get("label"), "type": a.get("loop_type") or n.get("kind"),
               "variable": a.get("variable"), "sensors": a.get("sensors", []), "controllers": a.get("controllers", []),
               "final": a.get("final_elements", []), "relays": a.get("relays", []),
               "master": a.get("cascade_master"), "slaves": a.get("cascade_slaves", []),
               "description": a.get("description")}
        (interlocks if rec["type"] == "interlock" else loops).append(rec)
    trips = [{"from": e["source"], "to": e["target"], "loop": (e.get("attributes") or {}).get("loop")} for e in edges if e["type"] == "TRIPS"]
    plant = G.get("plant") or {}
    sheets = [{"drawing": (n.get("attributes") or {}).get("drawing_number") or n.get("label"),
               "title": (n.get("attributes") or {}).get("title") or n.get("name"),
               "revision": (n.get("attributes") or {}).get("revision")} for n in nodes.values() if n.get("type") == "Sheet"]
    return {"source": "graph.json", "generator": G.get("generator"), "plant": plant.get("name") or plant.get("id"),
            "sheets": sheets, "nodes": nodes, "flows": flows, "measures": measures, "loops": loops,
            "interlocks": interlocks, "trips": trips, "issues": G.get("issues", [])}


# ---------- reader 2: pid-to-kg per-sheet readings (extract/page_*.json)
def read_extract(folder):
    files = sorted(glob.glob(os.path.join(folder, "page_*.json")))
    if not files:
        sys.exit(f"no page_*.json in {folder}")
    pages = [json.load(open(f, encoding="utf-8")) for f in files]
    nodes, flows, measures, signals, issues, sheets = {}, [], defaultdict(list), [], [], []
    opcs = []                                   # (gid, page drawing, record)
    gid_of = {}                                 # (page, local id) -> global id

    def gid(pg, local):
        return gid_of.get((pg, local)) or f"P{pg:02d}.{local}"

    for P in pages:
        pg, sh = P["page"], P.get("sheet") or {}
        dwg = sh.get("drawing_number") or f"P{pg:02d}"
        sheets.append({"drawing": dwg, "title": sh.get("title"), "revision": sh.get("revision")})
        for kind, items in (("Equipment", P.get("equipment", [])), ("Component", P.get("components", [])),
                            ("Instrument", P.get("instruments", []))):
            for it in items:
                tag = norm_tag(it.get("tag"))
                g = tag or f"P{pg:02d}.{it['id']}"
                gid_of[(pg, it["id"])] = g
                attrs = dict(it.get("attributes") or {})
                for k in ("size", "actuator", "fail_position", "normal_position", "location", "notes"):
                    if it.get(k):
                        attrs[k] = it[k]
                n = nodes.setdefault(g, {"id": g, "type": kind, "tag": tag, "kind": it.get("kind"),
                                         "name": it.get("name"), "label": tag or it.get("kind"), "attributes": {}, "sheets": []})
                n["attributes"].update(attrs)
                n["sheets"].append(dwg)
                if kind == "Instrument" and it.get("measures"):
                    n["_measures"] = (pg, it["measures"])
        for b in P.get("boundaries", []):
            g = "BOUNDARY:" + norm_tag(b["name"])
            gid_of[(pg, b["id"])] = g
            nodes.setdefault(g, {"id": g, "type": "Boundary", "label": b["name"], "name": b["name"],
                                 "attributes": {"direction": b.get("direction")}})
        for o in P.get("off_page_connectors", []):
            g = f"P{pg:02d}.{o['id']}"
            gid_of[(pg, o["id"])] = g
            nodes[g] = {"id": g, "type": "OffPageConnector", "label": o.get("name"), "attributes": dict(o)}
            opcs.append((g, dwg, o))
        # lines -> FLOWS_TO chains
        L = {l["id"]: l for l in P.get("lines", [])}

        def endpoint(e):
            if isinstance(e, str):
                return gid(pg, e)
            ln = L.get(e.get("line"))
            if not ln:
                issues.append({"severity": "warning", "code": "bad_tee", "message": f"page {pg}: tee on unknown line {e}"})
                return None
            if e.get("after"):
                return gid(pg, e["after"])
            if ln.get("path"):                  # tee position not given: take the line's first in-line item
                return gid(pg, ln["path"][0])
            return gid(pg, ln["from"]) if isinstance(ln["from"], str) else None
        for l in P.get("lines", []):
            ln = l.get("line_number")
            chain = [endpoint(l["from"])] + [gid(pg, x) for x in l.get("path", [])] + [endpoint(l["to"])]
            chain = [c for c in chain if c]
            for a, b in zip(chain, chain[1:]):
                flows.append((a, b, ln))
        for s in P.get("signals", []):
            signals.append((gid(pg, s["from"]), gid(pg, s["to"]), s.get("purpose"), s.get("notes")))
        # resolve instrument measurement points now that the page's lines are known
        for it in P.get("instruments", []):
            m = it.get("measures")
            if not m:
                continue
            g = gid_of[(pg, it["id"])]
            if m.get("item"):
                measures[g].append(gid(pg, m["item"]))
            elif m.get("line") in L:
                l = L[m["line"]]
                seq = [l["from"] if isinstance(l["from"], str) else None] + l.get("path", []) + [l["to"] if isinstance(l["to"], str) else None]
                head = seq[0]
                if m.get("after") and m["after"] in seq:
                    seq = seq[seq.index(m["after"]):]
                measures[g].append(("LINE", [gid(pg, x) for x in seq if x], gid(pg, head) if head else None))

    # pair off-page connectors: pipes by line number (then by named item); signals by the tag they carry
    feeders = defaultdict(set)                  # signal connector -> tags of the items sending into it
    for x, y, _, _ in signals:
        feeders[y].add(nodes.get(x, {}).get("tag"))
    used = set()
    for g, dwg, o in opcs:
        if o.get("direction") != "out":
            continue
        cands = [(g2, o2) for g2, dwg2, o2 in opcs
                 if g2 not in used and o2.get("direction") == "in" and dwg2 == o.get("other_drawing")
                 and o2.get("other_drawing") in (None, dwg) and bool(o2.get("line_number")) == bool(o.get("line_number"))]
        best = None
        if o.get("line_number"):
            best = next((g2 for g2, o2 in cands if o2.get("line_number") == o["line_number"]), None)
            best = best or next((g2 for g2, o2 in cands if norm_tag(o2.get("other_item")) and
                                 norm_tag(o2.get("other_item")) in {n.get("tag") for n in nodes.values()}), None) if not best and len(cands) == 1 else best
        else:
            want = {norm_tag(t) for t in feeders.get(g, set()) if t}
            best = next((g2 for g2, o2 in cands if {norm_tag(o2.get("name")), norm_tag(o2.get("other_item"))} & want), None)
            best = best or (cands[0][0] if len(cands) == 1 else None)
        if best:
            used.add(best)
            if o.get("line_number"):
                flows.append((g, best, o.get("line_number")))
            else:
                signals.append((g, best, "link", None))
        else:
            issues.append({"severity": "warning", "code": "unmatched_off_page", "message": f"{dwg} {o.get('name')} -> {o.get('other_drawing')}"})
    for g, dwg, o in opcs:
        if o.get("direction") == "in" and g not in used:
            issues.append({"severity": "warning", "code": "unmatched_off_page", "message": f"{dwg} {o.get('name')} <- {o.get('other_drawing')}"})

    # loops from signals: sensor -> controller -> (relay/connector) -> final element or slave controller
    out_sig = defaultdict(list)
    for a, b, purpose, _ in signals:
        out_sig[a].append(b)

    def reach(x, seen=None):
        """follow signal connectors and relays to the receiving items"""
        seen = seen or set()
        res = []
        for y in out_sig.get(x, []):
            if y in seen:
                continue
            seen.add(y)
            t = nodes.get(y, {})
            if t.get("type") == "OffPageConnector" or (t.get("type") == "Instrument" and isa_letters(t.get("tag")).endswith("Y")):
                res += reach(y, seen)
            else:
                res.append(y)
        return res
    loops = []
    ctrls = [n for n in nodes.values() if n.get("type") == "Instrument" and is_controller(n.get("tag"))]
    sensors_of = defaultdict(list)
    for a, b, purpose, _ in signals:
        if purpose == "measurement":
            sensors_of[b].append(a)
    for c in ctrls:
        tgt = reach(c["id"])
        final = [t for t in tgt if not (nodes.get(t, {}).get("type") == "Instrument" and is_controller(t))]
        slaves = [t for t in tgt if t not in final]
        L = isa_letters(c["tag"])
        loops.append({"id": "LOOP:" + c["tag"], "key": c["tag"], "type": "control", "variable": L[0],
                      "sensors": sensors_of.get(c["id"], []), "controllers": [c["id"]], "final": final,
                      "slaves": ["LOOP:" + s for s in slaves], "master": None, "ratio": L.startswith("FF")})
    for lp in loops:
        for s in lp["slaves"]:
            for l2 in loops:
                if l2["id"] == s:
                    l2["master"] = lp["id"]
    plant = os.path.basename(os.path.dirname(os.path.abspath(folder))) if os.path.basename(folder.rstrip("/")) == "extract" else os.path.basename(os.path.abspath(folder))
    return {"source": "extract", "generator": "pid-to-kg page readings", "plant": plant, "sheets": sheets,
            "nodes": nodes, "flows": flows, "measures": measures, "loops": loops, "interlocks": [], "trips": [], "issues": issues}


# ---------- shared: reduce to the process graph analyze_graph.py reads
def keep(n):
    t = n.get("type")
    if t in ("Equipment", "Boundary"):
        return True
    if t == "Component":
        k = n.get("kind") or ""
        return k in ALWAYS_KEEP or (n.get("tag") and k in COMP)
    return False


def convert(K):
    nodes = K["nodes"]
    kept = {i for i, n in nodes.items() if keep(n)}
    succ = defaultdict(list)
    for s, t, ln in K["flows"]:
        succ[s].append((t, ln))

    out_nodes, idmap, used = [], {}, set()
    for i in sorted(kept, key=lambda x: (nodes[x].get("type") != "Boundary", x)):
        n = nodes[i]
        a = n.get("attributes") or {}
        sid = re.sub(r"[^A-Za-z0-9]", "", (n.get("tag") or n.get("label") or i)) or "N"
        if n["type"] == "Boundary":
            sid = "BL" + str(len([x for x in out_nodes if x.get("role") == "terminal"]) + 1)
        while sid in used:
            sid += "_"
        used.add(sid)
        idmap[i] = sid
        if n["type"] == "Boundary":
            rec = {"id": sid, "class": "BatteryLimit", "name": n.get("name") or n.get("label"), "role": "terminal"}
        elif n["type"] == "Equipment":
            cls, role = EQUIP.get(n.get("kind") or "", ("Equipment", None))
            rec = {"id": sid, "class": cls, "tag": n.get("tag"), "name": n.get("name")}
            if role:
                rec["role"] = role
        else:
            cls, role = COMP.get(n.get("kind") or "", ("Valve", "valve"))
            rec = {"id": sid, "class": cls, "tag": n.get("tag"), "role": role}
        attrs = {k: v for k, v in a.items() if k not in ("direction", "untagged", "source_file") and v not in (None, "", [])}
        if n.get("status"):
            attrs["status"] = n["status"]
        if n.get("sheets"):
            attrs["drawings"] = sorted(set(n["sheets"]))
        if attrs:
            rec["attributes"] = attrs
        out_nodes.append({k: v for k, v in rec.items() if v is not None})

    # walk from each kept item through pass-through items to the next kept items
    lines, seen = [], set()
    for start in sorted(kept):
        stack = [(t, ln, ln, [ln]) for t, ln in succ.get(start, [])]
        visited, found = set(), []
        while stack:
            x, first, last, via = stack.pop()
            if x in visited:
                continue
            visited.add(x)
            if x in kept:
                if x != start:
                    found.append((x, first, last, via))
                continue
            for t, ln2 in succ.get(x, []):
                stack.append((t, first or ln2, ln2 or last, via + ([ln2] if ln2 and ln2 not in via else [])))
        # one header splitting to several items: each branch is named by its own (last) line
        split = len({f for _, f, _, _ in found}) == 1 and len(found) > 1
        for x, first, last, via in found:
            ln = (last if split else first) or first or last
            if (start, x) in seen:
                continue
            seen.add((start, x))
            rec = {"id": "", "tag": ln, "from": {"node": idmap[start]}, "to": {"node": idmap[x]},
                   "fluidCode": service_of(ln), "via": [v for v in via if v and v != ln] or None}
            lines.append({k: v for k, v in rec.items() if v})

    # a direct a -> c next to a -> valve -> c is the valve's bypass, not a second route
    pairs = {(l["from"]["node"], l["to"]["node"]) for l in lines}
    roles = {n["id"]: n.get("role") for n in out_nodes}
    byp = set()
    for (a_, c_) in sorted(pairs):
        for v in sorted(v for v, r in roles.items() if r == "control_valve"):
            if v not in (a_, c_) and (a_, v) in pairs and (v, c_) in pairs:
                byp.add((a_, c_))
                for n in out_nodes:
                    if n["id"] == v:
                        n.setdefault("attributes", {})["bypass"] = "bypass line drawn around this valve"
    lines = [l for l in lines if (l["from"]["node"], l["to"]["node"]) not in byp]
    for i, l in enumerate(lines):
        l["id"] = f"L{i + 1:02d}"

    def nearest_kept(target):
        """map a measurement point to the kept item it belongs to"""
        if isinstance(target, tuple) and target[0] == "LINE":
            seq, head = target[1], target[2]
            for x in seq[1:] + seq[:1]:            # a kept item on the same line, downstream of the tap
                if x in kept:
                    return x
            if head in kept:                       # else the item the line leaves (e.g. a pump discharge gauge)
                return head
            target = seq[-1] if seq else None
        if target in kept:
            return target
        stack, seen2 = [target], set()
        while stack:                         # downstream first
            x = stack.pop(0)
            if x in seen2:
                continue
            seen2.add(x)
            if x in kept:
                return x
            stack += [t for t, _ in succ.get(x, [])]
        return None

    loops_out, loop_ids = [], {}
    for lp in K["loops"]:
        loop_ids[lp["id"]] = f"C{len(loop_ids) + 1}"
    for lp in K["loops"]:
        ctrl = next((nodes.get(c, {}).get("tag") or c for c in lp["controllers"]), None) or lp.get("key")
        meas = None
        for s in lp["sensors"]:
            for t in K["measures"].get(s, []):
                meas = meas or nearest_kept(t)
        final = [f for f in lp["final"] if f in nodes]
        acts = next((idmap[f] for f in final if f in idmap), None)
        if not acts and lp.get("slaves"):
            sl = next((l for l in K["loops"] if l["id"] in lp["slaves"]), None)
            acts = next((idmap[f] for f in (sl or {}).get("final", []) if f in idmap), None)
        var = (lp.get("variable") or isa_letters(ctrl) or "?")
        var = {"flow": "F", "level": "L", "pressure": "P", "temperature": "T", "differential pressure": "P"}.get(str(var).lower(), str(var)[:1].upper())
        typ = "ratio" if lp.get("ratio") or isa_letters(ctrl).startswith("FF") else ("cascade" if lp.get("slaves") or lp.get("master") else "simple")
        rec = {"id": loop_ids[lp["id"]], "tag": ctrl, "variable": var, "measures": idmap.get(meas) if meas else None,
               "actsOn": acts, "type": typ}
        if lp.get("slaves"):
            rec["resets"] = loop_ids.get(lp["slaves"][0])
        if lp.get("description"):
            rec["description"] = lp["description"]
        loops_out.append({k: v for k, v in rec.items() if v is not None})

    # every tagged instrument, so the writer may name it; it is attached to what it measures, not to a line
    for i, n in sorted(nodes.items()):
        if n.get("type") != "Instrument" or not n.get("tag"):
            continue
        a = {k: v for k, v in (n.get("attributes") or {}).items() if k in ("location", "alarm", "alarms", "variable", "functions", "notes", "loop_key")}
        meas = None
        for t in K["measures"].get(i, []):
            # a pressure tap on a line reads the item the line leaves (pump discharge, vessel outlet)
            if isa_letters(n["tag"]).startswith("P") and isinstance(t, tuple) and len(t) > 2 and t[2] in kept:
                meas = meas or t[2]
            meas = meas or nearest_kept(t)
        if meas:
            a["measures"] = idmap[meas]
        sid = re.sub(r"[^A-Za-z0-9]", "", n["tag"])
        while sid in used:
            sid += "_"
        used.add(sid)
        rec = {"id": sid, "class": "Instrument", "tag": n["tag"], "role": "instrument"}
        if a:
            rec["attributes"] = a
        out_nodes.append(rec)

    meta = {"source": f"PID Knowledge Graph ({K['generator'] or 'pid-to-kg'}, {K['source']})"}
    if K.get("plant"):
        meta["plantId"] = K["plant"]
    if K["sheets"]:
        meta["drawings"] = [s for s in K["sheets"] if s.get("drawing")]
    G = {"meta": meta, "nodes": out_nodes, "lines": lines, "loops": loops_out}
    if K["interlocks"] or K["trips"]:
        tg = lambda ids: [nodes.get(x, {}).get("tag") or x for x in ids]
        G["interlocks"] = [{k: v for k, v in {"id": i["key"], "initiators": tg(i["sensors"] + i["controllers"]), "trips": tg(i["final"]),
                            "description": i.get("description")}.items() if v} for i in K["interlocks"]] or \
                          [{"initiator": tg([t["from"]])[0], "trips": tg([t["to"]]), "loop": t.get("loop")} for t in K["trips"]]
    G["readerIssues"] = [{k: i.get(k) for k in ("severity", "code", "message") if i.get(k)} for i in K["issues"]]
    return G


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("kg")
    ap.add_argument("-o", "--out", required=True)
    ap.add_argument("--md")
    a = ap.parse_args()
    p = a.kg
    if os.path.isdir(p):
        if os.path.isfile(os.path.join(p, "kg", "graph.json")):
            p = os.path.join(p, "kg", "graph.json")
        elif os.path.isfile(os.path.join(p, "graph.json")):
            p = os.path.join(p, "graph.json")
        elif os.path.isdir(os.path.join(p, "extract")):
            p = os.path.join(p, "extract")
    K = read_graph_json(p) if os.path.isfile(p) else read_extract(p)
    G = convert(K)
    json.dump(G, open(a.out, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    roles = defaultdict(int)
    for n in G["nodes"]:
        roles[n.get("role") or n["class"]] += 1
    summary = (f"source={K['source']} nodes={len(G['nodes'])} lines={len(G['lines'])} loops={len(G['loops'])} "
               f"interlocks={len(G.get('interlocks', []))} reader_issues={len(G['readerIssues'])} -> {a.out}")
    print(summary)
    if a.md:
        L = [f"# PID Knowledge Graph conversion - {K.get('plant') or ''}", "", summary, "",
             "## Drawings", *[f"- {s['drawing']}: {s.get('title') or ''} (rev {s.get('revision') or '-'})" for s in K["sheets"]], "",
             "## Kept items by role", *[f"- {k}: {v}" for k, v in sorted(roles.items())], "",
             "## Loops", *[f"- {l['tag']}: {l['type']}, measures {l.get('measures', '?')}, acts on {l.get('actsOn', '?')}"
                           + (f", resets {l['resets']}" if l.get("resets") else "") for l in G["loops"]], "",
             "## Reader issues (report these to the user)", *([f"- {i.get('severity')}: {i.get('code')} - {i.get('message')}" for i in G["readerIssues"]] or ["- none"])]
        open(a.md, "w", encoding="utf-8").write("\n".join(L) + "\n")


if __name__ == "__main__":
    main()
