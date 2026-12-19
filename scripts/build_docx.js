#!/usr/bin/env node
/*
 build_docx.js - render a process-description content JSON into a T-Labs Engineering Word file.

 Usage:  node build_docx.js content.json output.docx [--logo path/to/tl_logo_2024.png]

 content.json:
 {
   "meta": {"title": "Process Description", "unit": "...", "unitNo": "...", "project": "...", "client": "...",
            "docNo": "...", "rev": "A", "date": "2026-12-14", "stage": "BAS", "purpose": "Issued for Review"},
   "revisions": [{"rev":"A","date":"...","description":"Issued for review","prepared":"..","checked":"..","approved":".."}],
   "history":   [{"rev":"A","change":"First issue"}],
   "blocks": [
     {"type":"h1","text":"Introduction"},            // auto-numbered 1, 1.1, 1.1.1
     {"type":"h2","text":"Reference documents"},
     {"type":"p","text":"Text with **bold**, tags and markers [INF-H-03] [HOLD-04: design residence time]"},
     {"type":"bullets","items":["...","..."]},
     {"type":"numbered","items":["...","..."]},
     {"type":"table","columns":["Tag","Name"],"rows":[["P-101A/B","Feed Pump"]],"widths":[20,80]},
     {"type":"equation","text":"Ca10(PO4)6F2 + 10 H2SO4 + 20 H2O -> 6 H3PO4 + 10 CaSO4.2H2O + 2 HF"},
     {"type":"note","text":"..."},
     {"type":"pagebreak"}
   ],
   "register": [{"id":"HOLD-04","type":"HOLD","statement":"...","evidence":"...","owner":"Process","status":"Open"}]
 }
 Markers rendered: [HOLD-nn...] amber, [INF-H-nn] blue, [INF-M-nn] blue italic, [TBC-nn...] grey highlight.
*/
const fs = require("fs");
const path = require("path");
const D = require("docx");
const { Document, Packer, Paragraph, TextRun, Table, TableRow, TableCell, WidthType, ShadingType,
  AlignmentType, HeadingLevel, Header, Footer, PageNumber, ImageRun, BorderStyle, TableOfContents,
  LevelFormat, PageBreak, VerticalAlign } = D;

const args = process.argv.slice(2);
if (args.length < 2) { console.error("usage: node build_docx.js content.json out.docx [--logo file]"); process.exit(1); }
const C = JSON.parse(fs.readFileSync(args[0], "utf8"));
let logoPath = null;
const li = args.indexOf("--logo");
if (li >= 0) logoPath = args[li + 1];
if (!logoPath) {
  const def = path.join(__dirname, "..", "assets", "tl_logo_2024.png");
  if (fs.existsSync(def)) logoPath = def;
}

const BRAND = { dark: "131C28", blue: "1A5DC8", charcoal: "4A4A6A", surface: "F4F4F8", amber: "FFE3A3", line: "C9CCD6" };
const FONT = "Archivo";
const MONO = "Space Mono";
const M = C.meta || {};
const PAGE_W = 11906, MARGIN = 1134;               // A4, 2 cm margins
const CONTENT_W = PAGE_W - 2 * MARGIN;             // 9638 DXA

// ---------- inline parsing: **bold**, markers
function runs(text, base = {}) {
  const out = [];
  const re = /(\*\*[^*]+\*\*|\[HOLD-[^\]]+\]|\[INF-[HM]-\d+[^\]]*\]|\[TBC-[^\]]+\])/g;
  let last = 0, m;
  while ((m = re.exec(text)) !== null) {
    if (m.index > last) out.push(new TextRun({ text: text.slice(last, m.index), ...base }));
    const t = m[0];
    if (t.startsWith("**")) out.push(new TextRun({ text: t.slice(2, -2), bold: true, ...base }));
    else if (t.startsWith("[HOLD")) out.push(new TextRun({ text: t, bold: true, color: "7A4B00", shading: { type: ShadingType.CLEAR, fill: BRAND.amber, color: "auto" }, ...base }));
    else if (t.startsWith("[INF-H")) out.push(new TextRun({ text: t, color: BRAND.blue, size: 16, font: MONO }));
    else if (t.startsWith("[INF-M")) out.push(new TextRun({ text: t, color: BRAND.blue, italics: true, size: 16, font: MONO }));
    else if (t.startsWith("[TBC")) out.push(new TextRun({ text: t, bold: true, shading: { type: ShadingType.CLEAR, fill: "E4E6EE", color: "auto" }, ...base }));
    last = m.index + t.length;
  }
  if (last < text.length) out.push(new TextRun({ text: text.slice(last), ...base }));
  return out;
}

const border = { style: BorderStyle.SINGLE, size: 4, color: BRAND.line };
const borders = { top: border, bottom: border, left: border, right: border };
function cell(text, w, opts = {}) {
  return new TableCell({
    borders, width: { size: w, type: WidthType.DXA },
    shading: opts.fill ? { fill: opts.fill, type: ShadingType.CLEAR, color: "auto" } : undefined,
    margins: { top: 60, bottom: 60, left: 100, right: 100 },
    verticalAlign: VerticalAlign.CENTER,
    columnSpan: opts.span,
    children: (Array.isArray(text) ? text : [text]).map(t => t instanceof Paragraph ? t : new Paragraph({
      alignment: opts.align, spacing: { before: 0, after: 0 },
      children: runs(String(t ?? ""), { bold: !!opts.bold, color: opts.color, size: opts.size || 18 }),
    })),
  });
}
function table(columns, rows, widthsPct) {
  const n = columns.length;
  const pct = widthsPct && widthsPct.length === n ? widthsPct : Array(n).fill(100 / n);
  const sum = pct.reduce((a, b) => a + b, 0);
  let w = pct.map(p => Math.floor(CONTENT_W * p / sum));
  w[n - 1] += CONTENT_W - w.reduce((a, b) => a + b, 0);
  return new Table({
    width: { size: CONTENT_W, type: WidthType.DXA }, columnWidths: w,
    rows: [
      new TableRow({ tableHeader: true, children: columns.map((c, i) => cell(c, w[i], { fill: BRAND.dark, color: "FFFFFF", bold: true })) }),
      ...rows.map((r, ri) => new TableRow({ children: r.map((c, i) => cell(c, w[i], { fill: ri % 2 ? BRAND.surface : undefined })) })),
    ],
  });
}

// ---------- header / footer
function headerTable() {
  const w = [2400, CONTENT_W - 2400 - 3000, 3000];
  const logoCell = new TableCell({
    borders, width: { size: w[0], type: WidthType.DXA },
    shading: { fill: "FFFFFF", type: ShadingType.CLEAR, color: "auto" },   // keeps transparent PNG clean
    verticalAlign: VerticalAlign.CENTER, margins: { top: 60, bottom: 60, left: 100, right: 100 },
    children: [new Paragraph({ children: logoPath
      ? [(() => { const buf = fs.readFileSync(logoPath); const pw = buf.readUInt32BE(16), ph = buf.readUInt32BE(20);
          const h = 44, w = Math.round(h * pw / ph); return new ImageRun({ type: "png", data: buf, transformation: { width: Math.min(w, 150), height: Math.round(Math.min(w, 150) * ph / pw) } }); })()]
      : [new TextRun({ text: "T-Labs Engineering", bold: true, color: BRAND.blue, size: 20, font: FONT })] })],
  });
  return new Table({
    width: { size: CONTENT_W, type: WidthType.DXA }, columnWidths: w,
    rows: [new TableRow({ children: [
      logoCell,
      cell([
        new Paragraph({ alignment: AlignmentType.CENTER, children: [new TextRun({ text: (M.title || "PROCESS DESCRIPTION").toUpperCase(), bold: true, color: BRAND.dark, size: 18 })] }),
        new Paragraph({ alignment: AlignmentType.CENTER, children: [new TextRun({ text: [M.unit, M.unitNo ? `Unit ${M.unitNo}` : null].filter(Boolean).join(" - "), color: BRAND.charcoal, size: 16 })] }),
      ], w[1]),
      cell([
        ...(M.docNo ? [new Paragraph({ children: [new TextRun({ text: `Doc. No.: ${M.docNo}`, size: 15, font: MONO })] })] : []),
        ...(M.rev ? [new Paragraph({ children: [new TextRun({ text: `Rev.: ${M.rev}`, size: 15, font: MONO })] })] : []),
        new Paragraph({ children: [new TextRun({ text: "Page ", size: 15, font: MONO }), new TextRun({ children: [PageNumber.CURRENT], size: 15, font: MONO }), new TextRun({ text: " of ", size: 15, font: MONO }), new TextRun({ children: [PageNumber.TOTAL_PAGES], size: 15, font: MONO })] }),
      ], w[2]),
    ] })],
  });
}
const footer = new Footer({ children: [new Paragraph({
  border: { top: { style: BorderStyle.SINGLE, size: 6, color: BRAND.blue, space: 4 } },
  children: [new TextRun({ text: "T-Labs Engineering  |  Alexandria  ·  Riyadh  ·  Dover", size: 14, color: BRAND.charcoal }),
    new TextRun({ text: "\tConfidential - prepared for " + (M.client || "the Client"), size: 14, color: BRAND.charcoal })],
  tabStops: [{ type: D.TabStopType.RIGHT, position: CONTENT_W }],
})] });

// ---------- cover
function cover() {
  const out = [];
  out.push(new Paragraph({ spacing: { before: 1800, after: 120 }, children: [new TextRun({ text: (M.title || "Process Description").toUpperCase(), bold: true, size: 44, color: BRAND.dark, font: FONT })] }));
  out.push(new Paragraph({ spacing: { after: 80 }, children: [new TextRun({ text: [M.unit, M.unitNo ? `(Unit ${M.unitNo})` : null].filter(Boolean).join(" "), size: 30, color: BRAND.blue })] }));
  out.push(new Paragraph({ border: { bottom: { style: BorderStyle.SINGLE, size: 12, color: "A8C040", space: 6 } }, spacing: { after: 480 }, children: [] }));
  const info = [["Project", M.project], ["Client", M.client], ["Document No.", M.docNo], ["Revision", M.rev], ["Date", M.date],
    ["Project stage", { CON: "Conceptual", BAS: "Basic engineering / FEED", DET: "Detailed engineering", OPS: "Operating manual" }[M.stage] || M.stage], ["Purpose of issue", M.purpose]]
    .filter(r => r[1]);
  const w = [2800, CONTENT_W - 2800];
  out.push(new Table({ width: { size: CONTENT_W, type: WidthType.DXA }, columnWidths: w,
    rows: info.map(r => new TableRow({ children: [cell(r[0], w[0], { bold: true, fill: BRAND.surface }), cell(String(r[1]), w[1])] })) }));
  out.push(new Paragraph({ spacing: { before: 480, after: 120 }, children: [new TextRun({ text: "Revision record", bold: true, color: BRAND.dark, size: 22 })] }));
  const revs = (C.revisions && C.revisions.length) ? C.revisions : [{ rev: M.rev || "A", date: M.date || "", description: M.purpose || "Issued for review" }];
  out.push(table(["Rev", "Date", "Description", "Prepared", "Checked", "Approved"],
    revs.map(r => [r.rev, r.date, r.description, r.prepared || "", r.checked || "", r.approved || ""]), [7, 14, 37, 14, 14, 14]));
  const holds = (C.register || []).filter(r => r.type === "HOLD" && (r.status || "Open") !== "Closed").length;
  if (holds) out.push(new Paragraph({ spacing: { before: 240 }, children: runs(`This revision contains ${holds} open [HOLD] item(s), listed in Annex A.`, { size: 18, color: BRAND.charcoal }) }));
  out.push(new Paragraph({ children: [new PageBreak()] }));
  if (C.history && C.history.length) {
    out.push(new Paragraph({ spacing: { after: 120 }, children: [new TextRun({ text: "REVISION HISTORY", bold: true, color: BRAND.dark, size: 24 })] }));
    out.push(table(["Rev", "Changes"], C.history.map(h => [h.rev, h.change]), [10, 90]));
    out.push(new Paragraph({ spacing: { before: 360 }, children: [] }));
  }
  if (M.toc !== false) {
    out.push(new Paragraph({ spacing: { after: 120 }, children: [new TextRun({ text: "TABLE OF CONTENTS", bold: true, color: BRAND.dark, size: 24 })] }));
    out.push(new TableOfContents("Contents", { hyperlink: true, headingStyleRange: "1-3" }));
    out.push(new Paragraph({ children: [new PageBreak()] }));
  }
  return out;
}

// ---------- body
const num = [0, 0, 0];
let annex = 0;
function body() {
  const out = [];
  for (const b of C.blocks || []) {
    if (/^h[123]$/.test(b.type)) {
      const lv = +b.type[1];
      let label;
      if (b.annex) { annex++; label = `Annex ${String.fromCharCode(64 + annex)}`; }
      else { num[lv - 1]++; for (let i = lv; i < 3; i++) num[i] = 0; label = num.slice(0, lv).join("."); }
      out.push(new Paragraph({ heading: [HeadingLevel.HEADING_1, HeadingLevel.HEADING_2, HeadingLevel.HEADING_3][lv - 1],
        children: [new TextRun({ text: `${label}${b.annex ? " - " : "  "}${lv === 1 ? b.text.toUpperCase() : b.text}` })] }));
      if (b.ref && b.ref.trim() && b.ref !== "-") out.push(new Paragraph({ spacing: { after: 80 }, children: [new TextRun({ text: `Ref.: ${b.ref}`, italics: true, size: 18, color: BRAND.charcoal })] }));
    } else if (b.type === "p") {
      out.push(new Paragraph({ spacing: { after: 120, line: 276 }, alignment: AlignmentType.JUSTIFIED, children: runs(b.text) }));
    } else if (b.type === "bullets" || b.type === "numbered") {
      for (const it of b.items) out.push(new Paragraph({ numbering: { reference: b.type, level: 0 }, spacing: { after: 60 }, children: runs(it) }));
    } else if (b.type === "table") {
      out.push(table(b.columns, b.rows, b.widths));
      if (b.caption) out.push(new Paragraph({ spacing: { before: 60, after: 160 }, children: [new TextRun({ text: b.caption, italics: true, size: 18, color: BRAND.charcoal })] }));
      else out.push(new Paragraph({ spacing: { after: 120 }, children: [] }));
    } else if (b.type === "equation") {
      out.push(new Paragraph({ alignment: AlignmentType.CENTER, spacing: { before: 80, after: 120 }, children: [new TextRun({ text: b.text, font: "Cambria Math", size: 21 })] }));
    } else if (b.type === "note") {
      out.push(new Paragraph({ spacing: { before: 60, after: 120 }, indent: { left: 284 },
        border: { left: { style: BorderStyle.SINGLE, size: 18, color: BRAND.blue, space: 8 } },
        children: runs("Note: " + b.text, { size: 19, color: BRAND.charcoal }) }));
    } else if (b.type === "pagebreak") {
      out.push(new Paragraph({ children: [new PageBreak()] }));
    }
  }
  if (C.register && C.register.length) {
    annex++;
    out.push(new Paragraph({ heading: HeadingLevel.HEADING_1, pageBreakBefore: true, children: [new TextRun({ text: `Annex ${String.fromCharCode(64 + annex)} - HOLD AND INFERENCE REGISTER` })] }));
    out.push(new Paragraph({ spacing: { after: 120 }, children: runs("HOLD = information required from the engineer. INF-H = inferred from P&ID connectivity, single reading. INF-M = inferred, alternative reading possible; requires confirmation. Safety-related items are never closed by inference.", { size: 18, color: BRAND.charcoal }) }));
    out.push(table(["ID", "Type", "Statement / missing information", "Evidence / basis", "Owner", "Status"],
      C.register.map(r => [r.id, r.type, r.statement, r.evidence || "", r.owner || "", r.status || "Open"]), [12, 8, 34, 25, 13, 8]));
  }
  return out;
}

const doc = new Document({
  creator: "T-Labs Engineering", title: `${M.title || "Process Description"} - ${M.unit || ""}`,
  styles: {
    default: { document: { run: { font: FONT, size: 21, color: "1E2430" } } },
    paragraphStyles: [
      { id: "Heading1", name: "Heading 1", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { font: FONT, size: 26, bold: true, color: BRAND.dark },
        paragraph: { spacing: { before: 360, after: 160 }, keepNext: true, outlineLevel: 0,
          border: { bottom: { style: BorderStyle.SINGLE, size: 6, color: BRAND.blue, space: 2 } } } },
      { id: "Heading2", name: "Heading 2", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { font: FONT, size: 23, bold: true, color: BRAND.blue },
        paragraph: { spacing: { before: 240, after: 100 }, keepNext: true, outlineLevel: 1 } },
      { id: "Heading3", name: "Heading 3", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { font: FONT, size: 21, bold: true, color: BRAND.charcoal },
        paragraph: { spacing: { before: 180, after: 80 }, keepNext: true, outlineLevel: 2 } },
    ],
  },
  numbering: { config: [
    { reference: "bullets", levels: [{ level: 0, format: LevelFormat.BULLET, text: "•", alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 567, hanging: 283 } } } }] },
    { reference: "numbered", levels: [{ level: 0, format: LevelFormat.DECIMAL, text: "%1.", alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 567, hanging: 283 } } } }] },
  ] },
  features: { updateFields: true },
  sections: [{
    properties: { page: { size: { width: PAGE_W, height: 16838 }, margin: { top: MARGIN + 600, bottom: MARGIN, left: MARGIN, right: MARGIN, header: 500, footer: 400 } } },
    headers: { default: new Header({ children: [headerTable(), new Paragraph({ children: [] })] }) },
    footers: { default: footer },
    children: [...cover(), ...body()],
  }],
});
Packer.toBuffer(doc).then(buf => { fs.writeFileSync(args[1], buf); console.log("written", args[1]); });
