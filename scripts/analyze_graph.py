#!/usr/bin/env python3
"""
analyze_graph.py - deterministic pre-processing of a process graph (P&ID-tool export,
DEXPI-style class names) for writing a process description.

Usage:
    python analyze_graph.py graph.json -o analysis.json [--md outline.md]

Produces:
  findings   - graph-quality problems (dangling ports, untagged, loops w/o final element...)
  nodes      - each node with its role family and section
  sections   - ordered sections, each with equipment in material-flow order
  recycles   - edges that close cycles
  terminals  - feeds / products / utilities at battery limit
  inferences - candidate statements (motif id, text, confidence, evidence)
  loops      - control-loop interpretations
The writer (Claude) reviews every inference before using it; nothing here is final text.
"""
import json, re, sys, argparse
from collections import defaultdict, deque

ROLE_RULES = [  # (role, regex on class/name, regex on tag prefix)
    ("relief",      r"safety.?valve|relief|rupture|psv|prv|bursting", r"^(PSV|PRV|RD|BD)"),
    ("check",       r"check.?valve|non.?return", r"^(CV-?NR|NRV)"),
    ("control_valve", r"control.?valve|operated.?valve", r"^(FV|LV|PV|TV|HV|XV|AV|FCV|LCV|PCV|TCV)\b|^(FV|LV|PV|TV|HV|XV)-"),
    ("valve",       r"valve", r"^(V-?\d+[A-Z]?$)xx"),
    ("instrument",  r"transmitter|indicator|instrument|gauge|switch|element|analy", r"^(FT|LT|PT|TT|AT|FI|LI|PI|TI|FE|TE|LG|PG|TG)\b|^(FT|LT|PT|TT|AT|FI|LI|PI|TI)-"),
    ("offpage",     r"off.?page|offsheet|off.?sheet|connector", r"^(OPC|OPL)"),
    ("terminal",    r"battery|terminal|boundary|source|sink|header|b/?l", r"^(BL|TERM)"),
    ("pump",        r"pump", r"^P-?\d|^\d+-?P-"),
    ("compressor",  r"compressor|blower|fan", r"^(K|C|BL|FN)-?\d|^\d+-?K-"),
    ("column",      r"column|tower|absorber|stripper|scrubber|regenerator|splitter|stabili[sz]er", r"^(T|C)-?\d|^\d+-?(T|C)-"),
    ("reactor",     r"reactor|digester|fermenter|fermentor|autoclave|kiln", r"^R-?\d|^\d+-?R-"),
    ("air_cooler",  r"air.?cooler|fin.?fan|air.?cooled", r"^(EA|AC|AFC)-?\d"),
    ("heater",      r"fired.?heater|furnace|boiler|heater", r"^(F|H)-?\d"),
    ("exchanger",   r"exchanger|cooler|condenser|reboiler|vapori[sz]er|evaporator|chiller|heater", r"^E-?\d|^\d+-?E-"),
    ("filter",      r"filter|strainer|cyclone|centrifuge|separator.?mech", r"^(G|FL|FIL|S)-?\d"),
    ("tank",        r"tank|silo|bin|hopper|pond|sump|basin|pit", r"^(TK|T)-?\d|^\d+-?TK-"),
    ("vessel",      r"vessel|drum|separator|receiver|accumulator|knock.?out|kod|pot|settler|decanter", r"^(V|D)-?\d|^\d+-?(V|D)-"),
    ("mixer",       r"mixer|agitator|static", r"^(M|MX|A)-?\d"),
]
EQUIPMENT_ROLES = {"pump","compressor","column","reactor","air_cooler","heater","exchanger",
                   "filter","tank","vessel","mixer","package"}
INLINE_ROLES = {"valve","control_valve","check","instrument","offpage"}
MAJOR_ROLES = {"column","reactor","tank","vessel","heater"}
UTILITY_CODES = r"^(CW|CWS|CWR|SW|LPS|MPS|HPS|LS|MS|HS|STM|ST|N2|NI|IA|PA|FG|HTF|BFW|COND|LC|MC|HC|CHW|CHWS|CHWR|DW|DM|PW|UW|AIR|HO|TW)$"


def role_of(n):
    cls = (n.get("class") or "") + " " + (n.get("name") or "")
    tag = n.get("tag") or ""
    if n.get("role"):
        return n["role"]
    if re.search(r"package|skid", cls, re.I):
        return "package"
    for role, rc, rt in ROLE_RULES:
        if re.search(rc, cls, re.I):
            return role
    for role, rc, rt in ROLE_RULES:
        if rt and re.search(rt, tag, re.I):
            return role
    return "unknown"


UTILITY_WORDS = r"cooling water|steam|condensate|nitrogen|instrument air|plant air|utility|fuel gas|boiler feed|chilled|demin|hot oil|htf|service water"
PRODUCT_WORDS = r"product|to storage|to unit|rundown|export"


def is_utility(code):
    return bool(code) and bool(re.match(UTILITY_CODES, str(code).upper()))


def terminal_is_utility(n, codes):
    name = (n.get("name") or "") + " " + (n.get("tag") or "")
    if re.search(PRODUCT_WORDS, name, re.I) and not re.search(UTILITY_WORDS, name, re.I):
        return False
    if re.search(UTILITY_WORDS, name, re.I):
        return True
    codes = {c for c in codes if c}
    return bool(codes) and all(is_utility(c) for c in codes)


def label(n):
    if not n:
        return "?"
    name, tag = n.get("name"), n.get("tag")
    if name and tag:
        return f"{name} ({tag})"
    return name or tag or n["id"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("graph")
    ap.add_argument("-o", "--out", default="analysis.json")
    ap.add_argument("--md", default=None, help="write a human-readable outline")
    a = ap.parse_args()
    g = json.load(open(a.graph, encoding="utf-8"))

    nodes = {n["id"]: dict(n) for n in g.get("nodes", [])}
    lines = g.get("lines", g.get("edges", []))
    loops = g.get("loops", [])
    findings, inferences = [], []
    counter = {"n": 0}

    def infer(motif, text, conf, evidence, section=None, safety=False):
        counter["n"] += 1
        inferences.append({"id": f"INF-{counter['n']:02d}", "motif": motif, "text": text,
                           "confidence": conf, "evidence": evidence, "section": section,
                           "safety_related": safety})

    for n in nodes.values():
        n["role"] = role_of(n)
        if not n.get("tag") and n["role"] in EQUIPMENT_ROLES:
            findings.append({"type": "untagged_equipment", "node": n["id"], "detail": label(n)})
        if n["role"] == "unknown":
            findings.append({"type": "unclassified_node", "node": n["id"],
                             "detail": f"class '{n.get('class')}' not recognised - set 'role' explicitly"})

    tags = defaultdict(list)
    for n in nodes.values():
        if n.get("tag"):
            tags[n["tag"]].append(n["id"])
    for t, ids in tags.items():
        if len(ids) > 1:
            findings.append({"type": "duplicate_tag", "tag": t, "nodes": ids})

    # ---------- raw directed graph
    out_e, in_e = defaultdict(list), defaultdict(list)
    for l in lines:
        f, t = l.get("from", {}), l.get("to", {})
        fn, tn = f.get("node") if isinstance(f, dict) else f, t.get("node") if isinstance(t, dict) else t
        if fn not in nodes or tn not in nodes:
            findings.append({"type": "dangling_line", "line": l.get("id"), "detail": f"{fn} -> {tn}"})
            continue
        l["_f"], l["_t"] = fn, tn
        l["_fp"] = (f.get("port") if isinstance(f, dict) else None) or ""
        l["_tp"] = (t.get("port") if isinstance(t, dict) else None) or ""
        out_e[fn].append(l); in_e[tn].append(l)
        if not l.get("fluidCode"):
            findings.append({"type": "line_without_fluid_code", "line": l.get("id") or l.get("tag")})

    for nid, n in nodes.items():
        if n["role"] in EQUIPMENT_ROLES and not out_e[nid] and not in_e[nid]:
            findings.append({"type": "isolated_equipment", "node": nid, "detail": label(n)})

    # ---------- contracted equipment graph (walk through inline items)
    def downstream_equipment(nid, seen=None):
        seen = seen or set()
        res = []
        for l in out_e[nid]:
            t = l["_t"]
            if t in seen:
                continue
            seen.add(t)
            if nodes[t]["role"] in INLINE_ROLES:
                for (e, path) in downstream_equipment(t, seen):
                    res.append((e, [l] + path))
            else:
                res.append((t, [l]))
        return res

    PROC = {nid for nid, n in nodes.items() if n["role"] not in INLINE_ROLES}
    E = defaultdict(list)          # u -> [(v, first_line, last_line)]
    for u in PROC:
        for v, path in downstream_equipment(u):
            if v in PROC and v != u:
                E[u].append((v, path[0], path[-1]))
    Ein = defaultdict(list)
    for u, lst in E.items():
        for v, fl, ll in lst:
            Ein[v].append((u, fl, ll))

    def fluid(edge_line):
        return (edge_line.get("fluidCode") or "").upper()

    # ---------- terminals
    terminals = {"feeds": [], "products": [], "utilities_in": [], "utilities_out": []}
    for nid in PROC:
        n = nodes[nid]
        if n["role"] not in ("terminal", "unknown") and (E[nid] or Ein[nid]):
            continue
        if not Ein[nid] and E[nid]:
            codes = {fluid(fl) for _, fl, _ in E[nid]}
            key = "utilities_in" if terminal_is_utility(n, codes) else "feeds"
            terminals[key].append(nid)
        elif Ein[nid] and not E[nid]:
            codes = {fluid(ll) for _, _, ll in Ein[nid]}
            key = "utilities_out" if terminal_is_utility(n, codes) else "products"
            terminals[key].append(nid)
    for k, lst in terminals.items():
        for nid in lst:
            m = {"feeds": "M22", "utilities_in": "M22", "products": "M23", "utilities_out": "M23"}[k]
            what = {"feeds": "process feed at battery limit", "utilities_in": "utility supply",
                    "products": "product / effluent leaving the unit", "utilities_out": "utility return"}[k]
            infer(m, f"{label(nodes[nid])} is a {what}.", "H", [nid])

    # ---------- recycles: DFS from feeds, back edges
    color, back = {}, []
    def dfs(u):
        color[u] = 1
        for v, fl, ll in E[u]:
            if color.get(v) == 1:
                back.append((u, v, fl))
            elif v not in color:
                dfs(v)
        color[u] = 2
    sys.setrecursionlimit(10000)
    starts = terminals["feeds"] + terminals["utilities_in"] + sorted(PROC)
    for s in starts:
        if s not in color:
            dfs(s)
    back_set = {(u, v) for u, v, _ in back}
    recycles = []
    for u, v, fl in back:
        # nodes on the cycle: v ... u
        cyc = find_path(E, v, u, back_set) or [v, u]
        roles = {nodes[x]["role"] for x in cyc}
        rec = {"from": u, "to": v, "line": fl.get("tag") or fl.get("id"), "cycle": cyc}
        recycles.append(rec)
        infer("M03", f"The stream from {label(nodes[u])} back to {label(nodes[v])} is a recycle.",
              "H", [u, v, fl.get("id")])
        util_cooler = [x for x in cyc if nodes[x]["role"] in ("exchanger", "air_cooler") and
                       (nodes[x]["role"] == "air_cooler" or any(is_utility(fluid(ll)) for _, _, ll in Ein[x]))]
        if "reactor" in roles and util_cooler:
            infer("M04b", f"Slurry/liquid is circulated from the reactor train through {label(nodes[util_cooler[0]])} and "
                          f"back to {label(nodes[v])}: an external cooling (or heating) loop that removes reaction heat "
                          f"and holds reactor temperature.", "M", cyc)
        elif "reactor" in roles:
            infer("M04", f"The recycle through {label(nodes[v])} returns material to the reaction step "
                         f"(unconverted reactant, diluent or catalyst carrier - confirm which).", "M", cyc)
        # purge (only for reaction / compression loops)
        for x in cyc if roles & {"reactor", "compressor"} else []:
            for w, fl2, _ in E[x]:
                if w not in cyc and nodes[w]["role"] in ("terminal", "unknown") and not E[w]:
                    if re.search(r"purge|bleed|blowdown", (fl2.get("tag") or "") + (nodes[w].get("name") or ""), re.I):
                        infer("M05", f"Stream from {label(nodes[x])} to {label(nodes[w])} purges the recycle loop "
                                     f"to limit accumulation of inerts/by-products.", "M", [x, w])

    # ---------- topological order on DAG (without back edges)
    indeg = defaultdict(int)
    for u in PROC:
        for v, _, _ in E[u]:
            if (u, v) not in back_set:
                indeg[v] += 1
    q = deque(sorted([n for n in PROC if indeg[n] == 0],
                     key=lambda x: (0 if x in terminals["feeds"] else 1, x)))
    order = []
    while q:
        u = q.popleft(); order.append(u)
        for v, _, _ in E[u]:
            if (u, v) in back_set:
                continue
            indeg[v] -= 1
            if indeg[v] == 0:
                q.append(v)
    rank = {n: i for i, n in enumerate(order)}

    # ---------- sections
    equip = [n for n in PROC if nodes[n]["role"] in EQUIPMENT_ROLES]
    if any(nodes[n].get("area") for n in equip):
        for n in equip:
            nodes[n]["section"] = nodes[n].get("area") or "Unassigned"
    else:
        majors = [n for n in equip if nodes[n]["role"] in MAJOR_ROLES]
        und = defaultdict(set)
        for u in PROC:
            for v, _, _ in E[u]:
                und[u].add(v); und[v].add(u)
        for n in equip:
            if n in majors:
                nodes[n]["section"] = f"{label(nodes[n])} section"; continue
            best, dq, seen = None, deque([(n, 0)]), {n}
            while dq:
                x, d = dq.popleft()
                if x in majors:
                    best = x; break
                for y in und[x]:
                    if y not in seen and nodes[y]["role"] not in ("terminal",):
                        seen.add(y); dq.append((y, d + 1))
            nodes[n]["section"] = f"{label(nodes[best])} section" if best else "Unassigned"
    sec_items = defaultdict(list)
    for n in equip:
        sec_items[nodes[n]["section"]].append(n)
    sections = []
    for s, items in sec_items.items():
        items.sort(key=lambda x: rank.get(x, 10**6))
        sections.append({"name": s, "equipment": items,
                         "first_rank": min(rank.get(x, 10**6) for x in items)})
    main_products = [t for t in terminals["products"] if not re.search(
        r"vent|flare|stack|drain|waste|cake|residue|effluent|sewer|slop", nodes[t].get("name") or "", re.I)]
    main_set = set()
    for t in main_products:
        dq, seen = deque([t]), {t}
        while dq:
            x = dq.popleft(); main_set.add(x)
            for u, _, _ in Ein[x]:
                if u not in seen:
                    seen.add(u); dq.append(u)
    for s_ in sections:
        s_["main_path"] = any(x in main_set for x in s_["equipment"])
    sections.sort(key=lambda s: (0 if s["main_path"] else 1, s["first_rank"]))
    for s in sections:
        s.pop("first_rank")

    def sec(nid):
        return nodes.get(nid, {}).get("section")

    # ---------- motifs on equipment
    # M01 sparing
    groups = defaultdict(list)
    for n in equip:
        t = nodes[n].get("tag") or ""
        m = re.match(r"^(.*\d)([A-Z])$", t)
        if m and nodes[n]["role"] in ("pump", "compressor", "filter", "exchanger", "vessel", "reactor"):
            groups[(m.group(1), nodes[n]["role"])].append(n)
    for (base, role), ids in groups.items():
        if len(ids) >= 2:
            ups = [{u for u, _, _ in Ein[i]} for i in ids]
            dns = [{v for v, _, _ in E[i]} for i in ids]
            shared = bool(set.intersection(*ups)) and bool(set.intersection(*dns))
            letters = "/".join(sorted((nodes[i].get("tag") or "")[-1] for i in ids))
            spare = nodes[ids[0]].get("attributes", {}).get("sparing")
            txt = (f"{base}{letters} form a parallel set; " +
                   (f"sparing stated as {spare}." if spare else
                    "one operating / one standby assumed for 2 items, n+1 for more - confirm sparing philosophy."))
            infer("M01", txt, "H" if (shared and spare) else "M", ids, sec(ids[0]))

    for n in equip:
        N, r = nodes[n], nodes[n]["role"]
        ins, outs = Ein[n], E[n]
        if r == "pump":
            src = [u for u, fl, _ in ins if nodes[u]["role"] in ("vessel", "tank", "column")]
            for u in src:
                dst = [v for v, _, _ in outs if v != u]
                if dst:
                    infer("M02", f"{label(N)} takes suction from {label(nodes[u])} and delivers to "
                                 f"{', '.join(label(nodes[v]) for v in dst)}.", "H", [u, n] + dst, sec(n))
            # min flow
            srcs = [u for u, _, _ in ins]
            for v, fl, ll in outs:
                if v in srcs:
                    if len(outs) > 1:
                        infer("M26", f"Line from {label(N)} discharge back to {label(nodes[v])} is a minimum-flow "
                                     f"line protecting the pump.", "M", [n, v], sec(n))
                    else:
                        infer("M26b", f"{label(N)} circulates liquid from the bottom of {label(nodes[v])} back to its top "
                                      f"(circulation loop, e.g. scrubbing liquor or mixing).", "H", [n, v], sec(n))
        if r in ("exchanger", "air_cooler"):
            sides = [(u, fluid(ll)) for u, _, ll in ins]
            util = [c for _, c in sides if is_utility(c)]
            proc = [u for u, c in sides if not is_utility(c)]
            if r == "air_cooler":
                infer("M09", f"{label(N)} is air-cooled; it cools or condenses the stream from "
                             f"{', '.join(label(nodes[u]) for u in proc) or '?'}.", "H", [n], sec(n))
            elif util:
                kind = "heater" if any(re.match(r"^(LPS|MPS|HPS|LS|MS|HS|STM|ST|HTF|HO)$", c) for c in util) else "cooler"
                infer("M07", f"{label(N)} is a utility {kind} using {', '.join(sorted(set(util)))} "
                             f"on the stream from {', '.join(label(nodes[u]) for u in proc) or '?'}.", "H", [n], sec(n))
            elif len(proc) >= 2:
                same = len({sec(u) for u in proc}) == 1
                infer("M08", f"{label(N)} recovers heat between {label(nodes[proc[0]])} and "
                             f"{label(nodes[proc[1]])} streams (process/process exchange).",
                      "H" if same else "M", [n] + proc, sec(n))
        if r == "column":
            for v, fl, _ in outs:
                if re.search(r"top|overhead|ovhd|vapou?r", fl.get("_fp", ""), re.I) and nodes[v]["role"] in ("exchanger", "air_cooler"):
                    for d, _, _ in E[v]:
                        if nodes[d]["role"] == "vessel":
                            back_to_col = any(any(w == n for w, _, _ in E[p]) for p, _, _ in E[d]) or any(w == n for w, _, _ in E[d])
                            if back_to_col:
                                infer("M10", f"{label(N)} overhead is condensed in {label(nodes[v])} and collected in "
                                             f"{label(nodes[d])}; part of the liquid returns to the column as reflux.",
                                      "H", [n, v, d], sec(n))
                if re.search(r"bottom|btm|sump", fl.get("_fp", ""), re.I) and nodes[v]["role"] == "exchanger":
                    if any(w == n for w, _, _ in E[v]):
                        pump_in_loop = False
                        infer("M11", f"{label(nodes[v])} is the reboiler of {label(N)} "
                                     f"(loop from column bottom back to the column).", "H", [n, v], sec(n))
                if re.search(r"side|draw|tray", fl.get("_fp", ""), re.I):
                    # pumparound or side stripper
                    path_back = find_path(E, v, n, set())
                    if path_back and any(nodes[x]["role"] == "column" for x in path_back[:-1]):
                        infer("M12", f"Side draw from {label(N)} feeds a side stripper; stripped vapour returns to the column.",
                              "H", path_back, sec(n))
                    elif path_back and any(nodes[x]["role"] in ("exchanger", "air_cooler") for x in path_back):
                        infer("M13", f"Side draw from {label(N)} is cooled and returned to the column as a "
                                     f"pumparound / circulating reflux (heat removal).", "H", [n] + path_back, sec(n))
        if r == "vessel":
            ports = [fl.get("_fp", "").lower() for _, fl, _ in outs]
            if any(re.search(r"boot|water|aqueous", p) for p in ports) and any(re.search(r"top|gas|vap", p) for p in ports):
                infer("M15", f"{label(N)} is a three-phase separator (gas / hydrocarbon or organic liquid / aqueous).",
                      "H", [n], sec(n))
        if r in ("vessel", "tank", "column", "reactor"):
            for v, fl, _ in outs:
                dn = nodes[v]
                if re.search(r"top|vent|gas|vap|overhead", fl.get("_fp", ""), re.I) and \
                        (dn["role"] == "column" and re.search(r"scrub|absorb", (dn.get("name") or "") + (dn.get("class") or ""), re.I)
                         or re.search(r"flare|vent|scrub|thermal oxid", (dn.get("name") or "") + (dn.get("tag") or ""), re.I)):
                    infer("M16", (f"Vapour/off-gas from {label(N)} is sent to {label(dn)} for treatment." if dn["role"] == "column"
                           else f"Treated gas / vapour from {label(N)} is discharged to {label(dn)}."),
                          "H", [n, v], sec(n))
            for u, fl, ll in ins:
                c = fluid(ll)
                if c in ("N2", "NI", "FG") and re.search(r"top|vap|blanket|gas", ll.get("_tp", ""), re.I):
                    infer("M19", f"{label(N)} is blanketed with {c} to keep air out and hold pressure.", "H", [u, n], sec(n))
                if nodes[u]["role"] in ("vessel", "reactor", "tank") and re.search(r"overflow", ll.get("_fp", "") + (ll.get("tag") or ""), re.I):
                    infer("M24", f"{label(nodes[u])} overflows by gravity to {label(N)} (series arrangement).", "M", [u, n], sec(n))
            if r == "reactor":
                for u, fl, ll in ins:
                    if nodes[u]["role"] == "reactor" and not re.search(r"overflow", ll.get("_fp", "") + (ll.get("tag") or ""), re.I):
                        infer("M24", f"{label(nodes[u])} and {label(N)} operate in series.", "M", [u, n], sec(n))
        if r == "filter" and len(outs) >= 2:
            infer("M29", f"{label(N)} separates the feed into " +
                  " and ".join(f"{(fl.get('_fp') or 'outlet')} to {label(nodes[v])}" for v, fl, _ in outs) + ".",
                  "H" if all(fl.get("_fp") for _, fl, _ in outs) else "M", [n] + [v for v, _, _ in outs], sec(n))
        if r == "compressor":
            for v, _, _ in outs:
                if nodes[v]["role"] in ("exchanger", "air_cooler"):
                    for d, _, _ in E[v]:
                        if nodes[d]["role"] == "vessel" and any(nodes[w]["role"] == "compressor" for w, _, _ in E[d]):
                            infer("M27", f"{label(nodes[v])} and {label(nodes[d])} provide interstage cooling and "
                                         f"liquid knock-out after {label(N)}.", "H", [n, v, d], sec(n))
        if r == "pump" and re.search(r"dosing|metering|injection|chemical", (N.get("name") or "") + (N.get("class") or ""), re.I):
            infer("M25", f"{label(N)} injects a chemical; purpose and dose rate must be stated by the engineer.",
                  "H", [n], sec(n))

    # relief and check valves (raw graph)
    for nid, n in nodes.items():
        if n["role"] == "relief":
            prot = [l["_f"] for l in in_e[nid]]
            dest = [l["_t"] for l in out_e[nid]]
            infer("M20", f"{label(n)} protects {', '.join(label(nodes[p]) for p in prot) or '?'} against overpressure and "
                         f"discharges to {', '.join(label(nodes[d]) for d in dest) or 'atmosphere/unspecified'}. "
                         f"Relief case and set pressure are not inferable.", "H", [nid] + prot + dest,
                  sec(prot[0]) if prot else None, safety=True)
        if n["role"] == "check":
            up = [l["_f"] for l in in_e[nid]]
            infer("M21", f"{label(n)} prevents reverse flow from downstream into {', '.join(label(nodes[u]) for u in up) or '?'}.",
                  "H", [nid] + up, sec(up[0]) if up else None)
        if n["role"] == "control_valve":
            ins_ = [l["_f"] for l in in_e[nid]]; outs_ = [l["_t"] for l in out_e[nid]]
            blocks = [x for x in ins_ + outs_ if nodes[x]["role"] == "valve"]
            if len(blocks) >= 2:
                # bypass: a manual valve whose ends touch the block valves' far sides
                infer("M06", f"{label(n)} is installed in a control-valve station with block valves "
                             f"(bypass to be confirmed on P&ID).", "M", [nid] + blocks)

    # ---------- loops
    loop_out = []
    loops_by_id = {l.get("id"): l for l in loops}
    for lp in loops:
        meas, act = lp.get("measures"), lp.get("actsOn")
        var = (lp.get("variable") or (lp.get("tag") or "?")[0]).upper()
        if not act:
            findings.append({"type": "loop_without_final_element", "loop": lp.get("tag") or lp.get("id")})
        rec = {"tag": lp.get("tag"), "variable": var, "measures": meas, "actsOn": act, "type": lp.get("type", "simple")}
        mN, aN = nodes.get(meas), nodes.get(act)
        txt, conf = None, "H"
        if var == "L" and mN and aN:
            # is actuator on outlet or inlet of measured vessel?
            on_out = act_on_side(act, meas, out_e, in_e, nodes, "out")
            on_in = act_on_side(act, meas, out_e, in_e, nodes, "in")
            if on_out:
                txt = f"{lp.get('tag')} holds the level in {label(mN)} by adjusting the outlet flow ({label(aN)})."
            elif on_in:
                txt = (f"{lp.get('tag')} holds the level in {label(mN)} by adjusting the inlet flow ({label(aN)}); "
                       f"throughput is therefore set downstream.")
            else:
                txt, conf = f"{lp.get('tag')} controls the level in {label(mN)} acting on {label(aN)}.", "M"
        elif var == "P" and mN and aN:
            txt = f"{lp.get('tag')} holds the pressure in {label(mN)} acting on {label(aN)}."
            conf = "H" if re.search(r"vent|gas|flare|spill", (aN.get("name") or "") + (aN.get("tag") or ""), re.I) else "M"
        elif var == "T" and mN and aN:
            txt = f"{lp.get('tag')} controls the temperature at {label(mN)} by acting on {label(aN)}."
        elif var == "F":
            txt = f"{lp.get('tag')} controls flow" + (f" through {label(aN)}." if aN else ".")
        elif var == "A":
            txt = f"{lp.get('tag')} controls a composition/quality variable" + (f" acting on {label(aN)}." if aN else ".")
        if lp.get("resets"):
            up = loops_by_id.get(lp["resets"]) or {}
            txt = (txt or "") + f" Its output resets the set point of {up.get('tag', lp['resets'])} (cascade)."
        if lp.get("type") == "ratio":
            txt = (txt or "") + " Configured as ratio control."
        if lp.get("type") == "split_range":
            txt = (txt or "") + " Split-range: valve sequence must be stated by the engineer."
        if txt:
            rec["inference"] = txt; rec["confidence"] = conf
            infer("LOOP", txt, conf, [x for x in (meas, act) if x],
                  sec(meas) or sec(act) or sec(nearest_proc(act, in_e, nodes)) or sec(nearest_proc(meas, in_e, nodes)))
        loop_out.append(rec)
    # throughput setter
    reset_targets = {l.get("resets") for l in loops if l.get("resets")}
    f_loops = [l for l in loops if (l.get("variable") or (l.get("tag") or " ")[0]).upper() == "F"
               and l.get("id") not in reset_targets and l.get("type") not in ("ratio",)]
    if f_loops:
        f_loops.sort(key=lambda l: rank.get(l.get("actsOn"), rank.get(nearest_proc(l.get("actsOn"), in_e, nodes), 10**6)))
        infer("LOOP", f"{f_loops[0].get('tag')} is the most upstream independent flow controller and likely sets "
                      f"the unit throughput.", "M", [f_loops[0].get("actsOn")])

    # ---------- completeness
    mentioned_by_inference = {e for i in inferences for e in i["evidence"] if e}
    for n in equip:
        if n not in mentioned_by_inference:
            findings.append({"type": "no_motif_for_equipment", "node": n,
                             "detail": f"{label(nodes[n])}: no motif matched - describe from attributes, function is a HOLD if not stated"})

    result = {
        "meta": g.get("meta", {}),
        "findings": findings,
        "nodes": {k: {"tag": v.get("tag"), "name": v.get("name"), "role": v["role"],
                      "section": v.get("section"), "attributes": v.get("attributes", {})} for k, v in nodes.items()},
        "sections": sections,
        "order": order,
        "terminals": terminals,
        "recycles": recycles,
        "loops": loop_out,
        "inferences": inferences,
    }
    json.dump(result, open(a.out, "w", encoding="utf-8"), indent=2)
    if a.md:
        write_md(result, nodes, a.md)
    print(f"nodes={len(nodes)} lines={len(lines)} sections={len(sections)} recycles={len(recycles)} "
          f"inferences={len(inferences)} findings={len(findings)} -> {a.out}")


def nearest_proc(nid, in_e, nodes):
    seen = set()
    while nid and nid not in seen:
        seen.add(nid)
        if nodes[nid]["role"] not in INLINE_ROLES:
            return nid
        ins = in_e.get(nid) or []
        nid = ins[0]["_f"] if ins else None
    return nid


def act_on_side(act, vessel, out_e, in_e, nodes, side):
    """Is actuator `act` on a line path leaving (side='out') or entering (side='in') `vessel`?"""
    frontier, seen = [vessel], {vessel}
    for _ in range(6):
        nxt = []
        for x in frontier:
            edges = out_e[x] if side == "out" else in_e[x]
            for l in edges:
                y = l["_t"] if side == "out" else l["_f"]
                if y == act:
                    return True
                if y not in seen and (nodes[y]["role"] in INLINE_ROLES or nodes[y]["role"] == "pump"):
                    seen.add(y); nxt.append(y)
        frontier = nxt
    return False


def find_path(E, s, t, banned):
    prev, dq = {s: None}, deque([s])
    while dq:
        u = dq.popleft()
        if u == t:
            p = []
            while u is not None:
                p.append(u); u = prev[u]
            return p[::-1]
        for v, _, _ in E[u]:
            if v not in prev and (u, v) not in banned:
                prev[v] = u; dq.append(v)
    return None


def write_md(r, nodes, path):
    L = [f"# Graph analysis - {r['meta'].get('unit') or r['meta'].get('plantId', '')}", ""]
    L.append("## Findings (fix in the model or raise as HOLD)")
    L += [f"- **{f['type']}**: {json.dumps({k: v for k, v in f.items() if k != 'type'})}" for f in r["findings"]] or ["- none"]
    L += ["", "## Battery limits"]
    for k, v in r["terminals"].items():
        L.append(f"- {k}: " + ", ".join((nodes[x].get('name') or nodes[x].get('tag') or x) for x in v))
    L += ["", "## Sections in flow order"]
    for i, s in enumerate(r["sections"], 1):
        L.append(f"{i}. **{s['name']}**: " + " → ".join(
            f"{nodes[x].get('name') or ''} ({nodes[x].get('tag') or x})" for x in s["equipment"]))
    L += ["", "## Recycles"] + [f"- {nodes[x['from']].get('tag')} → {nodes[x['to']].get('tag')} (line {x['line']})" for x in r["recycles"]] or ["- none"]
    L += ["", "## Candidate inferences (review each before use)", "| ID | Motif | Conf | Section | Statement |", "|---|---|---|---|---|"]
    for i in r["inferences"]:
        L.append(f"| {i['id']} | {i['motif']} | {i['confidence']}{' ⚠safety' if i['safety_related'] else ''} | {i['section'] or ''} | {i['text']} |")
    open(path, "w", encoding="utf-8").write("\n".join(L) + "\n")


if __name__ == "__main__":
    main()
