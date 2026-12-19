# From a JSON process graph to a process description

The graph tells you **what is connected to what**. Function can often be read from that. **Why** the plant is designed that way usually cannot, so the text keeps three levels of statement apart.

## 1. Statement levels (the HOLD policy)
| Level | Source | In text | Closed by |
|---|---|---|---|
| **Stated** | An attribute in the JSON (tag, service, fluid code, set point, design case, operating condition) or an attached document | Plain text | Nobody needs to close it |
| **Inferred** | A connectivity motif that points clearly to one function | Plain text + `[INF-H-nn]` or `[INF-M-nn]` | H: reviewer may accept. M: engineer confirms. |
| **HOLD** | Graph cannot support it, OR it is safety-critical and not stated | `[HOLD-nn: what is missing]` | Always the engineer |

Hard rules, and the reasons for them:
- **No invented numbers.** Flows, temperatures, pressures, conversions, residence times, set points and specs come from the JSON or an attached source, or become HOLDs. A plausible number in a PD gets copied into datasheets and becomes a design error.
- **Safety statements are never above HOLD unless stated.** For a PSV, rupture disc, trip, interlock, ESD valve or SIL function, describe the connection (e.g. "PSV-101 on V-101 discharges to the flare header"). Do not describe the relief case, the trip set point or the protected scenario unless the JSON states it. A wrong safety statement can survive into HAZOP and operation.
- **Two readings means HOLD.** When a motif has two credible interpretations, write a HOLD naming both. Do not pick one.
- **Chemistry, design capacity, operating window, product specs, choice rationale (why this route or material), start-up sequence and alternative modes** cannot be inferred from topology. They are HOLDs unless provided.

## 2. Expected input (export from the P&ID tool, DEXPI 2.0.1 naming)
`scripts/analyze_graph.py` accepts this shape. It is tolerant of extra fields and of DEXPI class names.

```json
{
  "meta":  {"project": "...", "unit": "...", "unitNo": "...", "docNo": "...", "rev": "A", "stage": "BAS"},
  "nodes": [ {"id": "N1", "class": "CentrifugalPump", "tag": "P-101A", "name": "Feed Pump",
              "area": "Feed section", "sheet": "PID-001", "attributes": {"spare": "P-101B"}} ],
  "lines": [ {"id": "L1", "tag": "2\"-P-1001-A1", "from": {"node": "N0", "port": "bottom"},
              "to": {"node": "N1", "port": "suction"}, "fluidCode": "P", "attributes": {"flow_kg_h": 1200}} ],
  "loops": [ {"id": "C1", "tag": "LIC-101", "measures": "N0", "variable": "L",
              "actsOn": "N7", "resets": null, "type": "simple"} ]
}
```
- `nodes` include equipment, valves, instruments, off-page connectors and battery-limit terminals.
- `port` names such as top, bottom, overhead, side, shell_in, tube_out, suction and discharge improve inference a lot. Without them, confidence drops one level.
- `loops[].resets` = id of the loop whose set point this loop sets (cascade). `type` ∈ simple, cascade, ratio, split_range, override.

## 3. Pipeline
1. **Validate**: dangling ports, nodes with no connection, loops with no final element, lines with no fluid code, tags duplicated, and node mass balance if flows exist. Output is *findings*. Do not write around graph errors.
2. **Classify** each node into a role family: pump, compressor, vessel/drum, tank, column, reactor, exchanger, heater, filter, separator, valve (control, check, relief, manual), instrument, terminal, off-page.
3. **Section**: use the `area` attribute. If absent, cluster around major equipment (columns, reactors, big vessels) and their auxiliaries (pumps, exchangers, drums within two edges).
4. **Order**: remove the edges that close cycles (these are the recycles), then do a topological sort from feed terminals to product terminals. The main path is the one carrying the largest flow, or if there are no flows, the longest feed → product path. Branches follow the main path in the text.
5. **Detect motifs** (table below). Each hit becomes a candidate statement with evidence (node and line ids) and confidence.
6. **Draft**: walk each section in order with the paragraph pattern. Stated attributes go in plain text, motif hits get INF markers, and the gaps get HOLDs.
7. **Register**: build Annex A from every marker.

## 4. Motif library
Confidence: H = one reading only; M = likely, but another reading exists. Downgrade one level if `port` information is missing.

| # | Motif in the graph | Inference | Conf. |
|---|---|---|---|
| M01 | Two or more pumps (or compressors), tags ending A/B/C, shared suction and discharge headers | Duty/standby (or n+1) set. Sparing configuration from count. | H |
| M02 | Pump suction from a vessel/tank bottom port; discharge leaves the section | Transfer/charge pump for the downstream section | H |
| M03 | Edge that closes a cycle | Recycle stream | H |
| M04 | M03 with a reactor in the cycle | Recycle of unconverted reactant or diluent | M |
| M05 | A branch leaving a recycle cycle to a terminal or flare | Purge to limit inert/by-product build-up | M |
| M06 | Control valve with upstream and downstream block valves plus a bypass with a manual valve | Control valve station with maintenance bypass | H |
| M07 | Exchanger with a utility on one side (CW, SW, steam, HTF, refrigerant, air) | Cooler / heater / condenser / reboiler, named by position (see M10, M11) | H |
| M08 | Exchanger with process streams on both sides | Heat recovery / integration (feed-effluent, lean-rich) | H if both from same section, else M |
| M09 | Air cooler (fin-fan) | Air cooling: cooler or condenser by position | H |
| M10 | Column overhead → exchanger → drum → pump splitting to column top and onward | Overhead condensing system with reflux; distillate = the onward branch | H |
| M11 | Column bottom → exchanger → back to column lower section | Reboiler loop (thermosyphon if no pump in the loop) | H |
| M12 | Column side draw → small column/stripper → vapour back to main column | Side stripper | H |
| M13 | Column draw → exchanger(s) → back to column higher up | Pumparound / circulating reflux (heat removal) | H |
| M14 | Reactor beds or reactors in series with injection between them | Staged reaction with interbed quench or feed split | M |
| M15 | Vessel with three outlets: top gas, liquid, boot/bottom water | Three-phase separator (gas / organic / aqueous) | H |
| M16 | Vessel gas outlet → scrubber / absorber / flare / vent header | Off-gas collection and treatment | H (destination type) |
| M17 | Absorber fed with liquid at top and gas at bottom, rich liquid to a regenerator | Absorption / regeneration loop (e.g. amine, scrubbing liquor) | M |
| M18 | Filter stages with wash liquid routed counter to the cake | Counter-current washing | M |
| M19 | Gas line into a vessel's vapour space from an N₂ / fuel gas / inert header with a PCV | Blanketing / inerting | H |
| M20 | PSV / rupture disc on equipment | Overpressure protection exists: **connection only**, destination stated. Case is a HOLD. | H (existence only) |
| M21 | Check valve on pump discharge or at a header junction | Backflow prevention | H |
| M22 | Node with no upstream connection, classed as terminal | Feed / utility supply at battery limit, classified by fluid code | H |
| M23 | Node with no downstream connection | Product / effluent / vent, classified by fluid code and destination name | H |
| M24 | Overflow line from a vessel to another vessel, no pump | Gravity overflow / surge, series cascade by gravity | M |
| M25 | Chemical dosing pump (metering) into a line | Chemical injection. Chemical from fluid code or name, purpose is a HOLD unless stated. | H (existence) |
| M26 | Minimum-flow line from pump discharge back to suction vessel with orifice or valve | Minimum-flow protection | H |
| M27 | Compressor discharge → cooler → drum → next stage | Interstage cooling and knock-out | H |
| M28 | Two parallel units with tags A/B and switching valves, one on regeneration utility | Lead/regenerate pair (driers, adsorbers, filters) | M |

## 5. Control-loop inference
| Loop pattern | Inference | Conf. |
|---|---|---|
| L on vessel; final element on that vessel's outlet | Level held by adjusting the outlet flow (normal inventory direction) | H |
| L on vessel; final element on inlet | Level held by adjusting the inlet; throughput is set downstream | H |
| P on column/drum; final element on vent/net gas | Pressure held by venting | H |
| P on column; final element on condenser bypass or coolant | Pressure held by condenser duty (flooded or hot-vapour bypass) | M |
| T on column tray; final element on reboiler heating medium | Tray temperature (composition) held by reboiler duty | H |
| T on exchanger outlet; final element on bypass | Outlet temperature by bypass | H |
| F loop whose set point comes from a L loop (`resets`) | Level-to-flow cascade | H |
| Two F measurements into one controller (`type: ratio`) | Ratio control | H |
| Loop of `type: split_range` | Split range. Describe the order of the valves only if it is stated. | H (existence) |
| Loop whose final element is a pump/compressor speed | Variable-speed flow/pressure control | H |

Throughput setter: find the flow loop nearest the feed terminal that no level loop resets. That is the unit throughput controller (`[INF-M]` unless stated).

## 6. What a section draft looks like
```
4.2 Reaction Section  (P&ID PID-002)
Purpose: [stated area description or HOLD]
Feed from the Feed Surge Drum (V-101) is pumped by the Charge Pumps (P-101A/B, one operating,
one standby) [INF-H-03] on flow control (FIC-101) to the first Reactor (R-201). The feed rate set
by FIC-101 is the unit throughput [INF-M-04]. R-201 overflows by gravity to R-202, so the two
reactors operate in series [INF-M-05]. Reaction chemistry and residence time [HOLD-06: chemistry,
design residence time]. Vapour from R-202 is sent to the Scrubber (SC-301) for off-gas treatment
[INF-H-07]. R-202 is protected by PSV-202, which discharges to the vent header; relief case
[HOLD-08: relief case and set pressure].
```
