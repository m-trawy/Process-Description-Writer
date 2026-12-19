#!/usr/bin/env node
/*
 build_docx.js - render a process-description content JSON into a Word file.

 Usage:  node build_docx.js content.json output.docx [--style classic|modern|minimal|technical]
                                                     [--theme my-theme.json] [--logo logo.png|.jpg]

 Styling is not tied to any company. The look comes from a named style in scripts/themes.json
 (meta.style or --style; default "classic"), or from a custom theme file with the same keys.
 The logo is optional and only ever the file the user supplied (meta.logo or --logo, path
 relative to content.json). Without a logo, the organisation name is shown as text; without
 either, the header shows the document title and number only.

 content.json:
 {
   "meta": {"title": "Process Description", "unit": "...", "unitNo": "...",
            "project": "...", "projectNo": "...", "client": "...", "site": "...",
            "company": "Organisation preparing the document", "companyLine": "Optional footer line, e.g. office locations",
            "logo": "path/to/logo.png", "style": "classic", "confidentiality": "Optional footer text",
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
 Markers rendered: [HOLD-nn...] highlighted, [INF-H-nn] accent, [INF-M-nn] accent italic, [TBC-nn...] grey highlight.
*/
const fs = require("fs");
const path = require("path");
const D = require("docx");
const { Document, Packer, Paragraph, TextRun, Table, TableRow, TableCell, WidthType, ShadingType,
  AlignmentType, HeadingLevel, Header, Footer, PageNumber, ImageRun, BorderStyle, TableOfContents,
  LevelFormat, PageBreak, VerticalAlign } = D;

const args = process.argv.slice(2);
const opt = name => { const i = args.indexOf(name); return i >= 0 ? args[i + 1] : null; };
const positional = args.filter((a, i) => !a.startsWith("--") && !(i > 0 && args[i - 1].startsWith("--")));
if (positional.length < 2) { console.error("usage: node build_docx.js content.json out.docx [--style name] [--theme file.json] [--logo file]"); process.exit(1); }
const [srcPath, outPath] = positional;
const C = JSON.parse(fs.readFileSync(srcPath, "utf8"));
const M = { ...(C.meta || {}) };
const isTBA = v => typeof v === "string" && /^(TBA|TBC|TBD|XXX)$/i.test(v.trim());

// ---------- style
const THEMES = JSON.parse(fs.readFileSync(path.join(__dirname, "themes.json"), "utf8"));
let T;
if (opt("--theme")) T = { ...THEMES.classic, ...JSON.parse(fs.readFileSync(opt("--theme"), "utf8")) };
else {
  const name = opt("--style") || M.style || "classic";
  if (!THEMES[name] || name.startsWith("_")) {
    console.error(`unknown style "${name}". Available: ${Object.keys(THEMES).filter(k => !k.startsWith("_")).join(", ")}`); process.exit(1);
  }
  T = THEMES[name];
}
const FONT = T.font, HFONT = T.headingFont || T.font, MONO = T.mono;

// ---------- logo: only a file the user supplied
let logoPath = opt("--logo") || (M.logo ? path.resolve(path.dirname(srcPath), M.logo) : null);
if (logoPath && !fs.existsSync(logoPath)) { console.error(`logo not found: ${logoPath} - building without it`); logoPath = null; }
function imageInfo(buf) {
  if (buf.readUInt32BE(0) === 0x89504e47) return { type: "png", w: buf.readUInt32BE(16), h: buf.readUInt32BE(20) };
  if (buf[0] === 0xff && buf[1] === 0xd8) {                    // JPEG: find a SOFn marker
    let i = 2;
    while (i < buf.length) {
      if (buf[i] !== 0xff) { i++; continue; }
      const mk = buf[i + 1], len = buf.readUInt16BE(i + 2);
      if (mk >= 0xc0 && mk <= 0xcf && ![0xc4, 0xc8, 0xcc].includes(mk)) return { type: "jpg", h: buf.readUInt16BE(i + 5), w: buf.readUInt16BE(i + 7) };
      i += 2 + len;
    }
  }
  return null;
}
let LOGO = null;
if (logoPath) {
  const buf = fs.readFileSync(logoPath), info = imageInfo(buf);
  if (info) LOGO = { buf, ...info }; else console.error(`logo must be PNG or JPEG: ${logoPath} - building without it`);
}
function logoRun(maxW, maxH) {
  const s = Math.min(maxW / LOGO.w, maxH / LOGO.h);
  return new ImageRun({ type: LOGO.type, data: LOGO.buf, transformation: { width: Math.round(LOGO.w * s), height: Math.round(LOGO.h * s) } });
}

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
    else if (t.startsWith("[HOLD")) out.push(new TextRun({ text: t, bold: true, color: T.holdText, shading: { type: ShadingType.CLEAR, fill: T.holdFill, color: "auto" }, ...base }));
    else if (t.startsWith("[INF-H")) out.push(new TextRun({ text: t, color: T.inf, size: 16, font: MONO }));
    else if (t.startsWith("[INF-M")) out.push(new TextRun({ text: t, color: T.inf, italics: true, size: 16, font: MONO }));
    else if (t.startsWith("[TBC")) out.push(new TextRun({ text: t, bold: true, shading: { type: ShadingType.CLEAR, fill: T.tbcFill, color: "auto" }, ...base }));
    last = m.index + t.length;
  }
  if (last < text.length) out.push(new TextRun({ text: text.slice(last), ...base }));
  return out;
}

const border = { style: BorderStyle.SINGLE, size: 4, color: T.line };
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
      new TableRow({ tableHeader: true, children: columns.map((c, i) => cell(c, w[i], { fill: T.tableHeadFill, color: T.tableHeadText, bold: true })) }),
      ...rows.map((r, ri) => new TableRow({ children: r.map((c, i) => cell(c, w[i], { fill: ri % 2 ? T.zebra : undefined })) })),
    ],
  });
}

// ---------- draft notice: always printed, not configurable
const DRAFT_NOTICE = "This document was prepared with AI assistance. It must not be used for design, procurement, " +
  "construction, operation or safety studies, and must not be handed over to a client or any third party, " +
  "until a qualified process engineer has reviewed, revised and approved it.";
const noticeBorder = { style: BorderStyle.SINGLE, size: 6, color: T.holdText, space: 6 };

// ---------- header / footer
const docTitle = (M.title || "Process Description");
const unitLine = [M.unit, M.unitNo ? `Unit ${M.unitNo}` : null].filter(Boolean).join(" - ");
function headerTable() {
  const infoCell = (w) => cell([
    ...(M.docNo ? [new Paragraph({ children: [new TextRun({ text: `Doc. No.: ${M.docNo}`, size: 15, font: MONO })] })] : []),
    ...(M.rev ? [new Paragraph({ children: [new TextRun({ text: `Rev.: ${M.rev}`, size: 15, font: MONO })] })] : []),
    new Paragraph({ children: [new TextRun({ text: "Page ", size: 15, font: MONO }), new TextRun({ children: [PageNumber.CURRENT], size: 15, font: MONO }), new TextRun({ text: " of ", size: 15, font: MONO }), new TextRun({ children: [PageNumber.TOTAL_PAGES], size: 15, font: MONO })] }),
  ], w);
  const titleCell = (w) => cell([
    new Paragraph({ alignment: AlignmentType.CENTER, children: [new TextRun({ text: docTitle.toUpperCase(), bold: true, color: T.heading1, size: 18, font: HFONT })] }),
    ...(M.project ? [new Paragraph({ alignment: AlignmentType.CENTER, children: [new TextRun({ text: M.project, color: T.muted, size: 15 })] })] : []),
    ...(unitLine ? [new Paragraph({ alignment: AlignmentType.CENTER, children: [new TextRun({ text: unitLine, color: T.muted, size: 15 })] })] : []),
  ], w);
  const hasLeft = LOGO || M.company;
  const w = hasLeft ? [2400, CONTENT_W - 2400 - 3000, 3000] : [CONTENT_W - 3000, 3000];
  const cells = [];
  if (hasLeft) cells.push(new TableCell({
    borders, width: { size: w[0], type: WidthType.DXA },
    shading: { fill: "FFFFFF", type: ShadingType.CLEAR, color: "auto" },   // keeps transparent PNG clean
    verticalAlign: VerticalAlign.CENTER, margins: { top: 60, bottom: 60, left: 100, right: 100 },
    children: [new Paragraph({ alignment: AlignmentType.CENTER, children: LOGO
      ? [logoRun(150, 44)]
      : [new TextRun({ text: M.company, bold: true, color: T.heading1, size: 18, font: HFONT })] })],
  }));
  cells.push(titleCell(w[w.length - 2]), infoCell(w[w.length - 1]));
  return new Table({ width: { size: CONTENT_W, type: WidthType.DXA }, columnWidths: w, rows: [new TableRow({ children: cells })] });
}
const footLeft = [M.company, M.companyLine].filter(Boolean).join("  |  ");
const footRight = M.confidentiality != null ? M.confidentiality : (M.client && !isTBA(M.client) ? `Confidential - prepared for ${M.client}` : "");
const footer = new Footer({ children: [new Paragraph({
  border: { top: { style: BorderStyle.SINGLE, size: 6, color: T.accent, space: 4 } },
  children: [new TextRun({ text: footLeft, size: 14, color: T.muted }),
    new TextRun({ text: "\t" + footRight, size: 14, color: T.muted })],
  tabStops: [{ type: D.TabStopType.RIGHT, position: CONTENT_W }],
}), new Paragraph({ alignment: AlignmentType.CENTER, spacing: { before: 40 }, children: [
  new TextRun({ text: "DRAFT - AI-assisted. Not for use or client issue until reviewed and approved by a qualified engineer.", size: 13, bold: true, color: T.holdText })] })] });

// ---------- cover
function cover() {
  const out = [];
  if (LOGO) out.push(new Paragraph({ spacing: { before: 600, after: 0 }, children: [logoRun(220, 80)] }));
  out.push(new Paragraph({ spacing: { before: LOGO ? 1000 : 1800, after: 120 }, children: [new TextRun({ text: docTitle.toUpperCase(), bold: true, size: 44, color: T.heading1, font: HFONT })] }));
  if (M.unit || M.unitNo) out.push(new Paragraph({ spacing: { after: 80 }, children: [new TextRun({ text: [M.unit, M.unitNo ? `(Unit ${M.unitNo})` : null].filter(Boolean).join(" "), size: 30, color: T.heading2, font: HFONT })] }));
  out.push(new Paragraph({ border: { bottom: { style: BorderStyle.SINGLE, size: 12, color: T.coverRule, space: 6 } }, spacing: { after: 480 }, children: [] }));
  const info = [["Project", M.project], ["Project No.", M.projectNo], ["Client", M.client], ["Site / location", M.site],
    ["Prepared by", M.company], ["Document No.", M.docNo], ["Revision", M.rev], ["Date", M.date],
    ["Project stage", { CON: "Conceptual", BAS: "Basic engineering / FEED", DET: "Detailed engineering", OPS: "Operating manual" }[M.stage] || M.stage], ["Purpose of issue", M.purpose]]
    .filter(r => r[1]);
  const w = [2800, CONTENT_W - 2800];
  out.push(new Table({ width: { size: CONTENT_W, type: WidthType.DXA }, columnWidths: w,
    rows: info.map(r => new TableRow({ children: [cell(r[0], w[0], { bold: true, fill: T.labelFill }), cell(String(r[1]), w[1])] })) }));
  out.push(new Paragraph({ spacing: { before: 480, after: 120 }, children: [new TextRun({ text: "Revision record", bold: true, color: T.heading1, size: 22, font: HFONT })] }));
  const revs = (C.revisions && C.revisions.length) ? C.revisions : [{ rev: M.rev || "A", date: M.date || "", description: M.purpose || "Issued for review" }];
  out.push(table(["Rev", "Date", "Description", "Prepared", "Checked", "Approved"],
    revs.map(r => [r.rev, r.date, r.description, r.prepared || "", r.checked || "", r.approved || ""]), [7, 14, 37, 14, 14, 14]));
  const holds = (C.register || []).filter(r => r.type === "HOLD" && (r.status || "Open") !== "Closed").length;
  if (holds) out.push(new Paragraph({ spacing: { before: 240 }, children: runs(`This revision contains ${holds} open [HOLD] item(s), listed in Annex A.`, { size: 18, color: T.muted }) }));
  out.push(new Paragraph({ spacing: { before: 360 }, shading: { type: ShadingType.CLEAR, fill: T.holdFill, color: "auto" },
    border: { top: noticeBorder, bottom: noticeBorder, left: noticeBorder, right: noticeBorder },
    children: [new TextRun({ text: "DRAFT FOR ENGINEERING REVIEW ONLY. ", bold: true, size: 18, color: T.holdText }),
      new TextRun({ text: DRAFT_NOTICE, size: 18, color: T.holdText })] }));
  out.push(new Paragraph({ children: [new PageBreak()] }));
  if (C.history && C.history.length) {
    out.push(new Paragraph({ spacing: { after: 120 }, children: [new TextRun({ text: "REVISION HISTORY", bold: true, color: T.heading1, size: 24, font: HFONT })] }));
    out.push(table(["Rev", "Changes"], C.history.map(h => [h.rev, h.change]), [10, 90]));
    out.push(new Paragraph({ spacing: { before: 360 }, children: [] }));
  }
  if (M.toc !== false) {
    out.push(new Paragraph({ spacing: { after: 120 }, children: [new TextRun({ text: "TABLE OF CONTENTS", bold: true, color: T.heading1, size: 24, font: HFONT })] }));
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
        children: [new TextRun({ text: `${label}${b.annex ? " - " : "  "}${lv === 1 && T.h1Upper ? b.text.toUpperCase() : b.text}` })] }));
      if (b.ref && b.ref.trim() && b.ref !== "-") out.push(new Paragraph({ spacing: { after: 80 }, children: [new TextRun({ text: `Ref.: ${b.ref}`, italics: true, size: 18, color: T.muted })] }));
    } else if (b.type === "p") {
      out.push(new Paragraph({ spacing: { after: 120, line: 276 }, alignment: AlignmentType.JUSTIFIED, children: runs(b.text) }));
    } else if (b.type === "bullets" || b.type === "numbered") {
      for (const it of b.items) out.push(new Paragraph({ numbering: { reference: b.type, level: 0 }, spacing: { after: 60 }, children: runs(it) }));
    } else if (b.type === "table") {
      out.push(table(b.columns, b.rows, b.widths));
      if (b.caption) out.push(new Paragraph({ spacing: { before: 60, after: 160 }, children: [new TextRun({ text: b.caption, italics: true, size: 18, color: T.muted })] }));
      else out.push(new Paragraph({ spacing: { after: 120 }, children: [] }));
    } else if (b.type === "equation") {
      out.push(new Paragraph({ alignment: AlignmentType.CENTER, spacing: { before: 80, after: 120 }, children: [new TextRun({ text: b.text, font: "Cambria Math", size: 21 })] }));
    } else if (b.type === "note") {
      out.push(new Paragraph({ spacing: { before: 60, after: 120 }, indent: { left: 284 },
        border: { left: { style: BorderStyle.SINGLE, size: 18, color: T.accent, space: 8 } },
        children: runs("Note: " + b.text, { size: 19, color: T.muted }) }));
    } else if (b.type === "pagebreak") {
      out.push(new Paragraph({ children: [new PageBreak()] }));
    }
  }
  if (C.register && C.register.length) {
    annex++;
    out.push(new Paragraph({ heading: HeadingLevel.HEADING_1, pageBreakBefore: true, children: [new TextRun({ text: `Annex ${String.fromCharCode(64 + annex)} - ${T.h1Upper ? "HOLD AND INFERENCE REGISTER" : "Hold and inference register"}` })] }));
    out.push(new Paragraph({ spacing: { after: 120 }, children: runs("HOLD = information required from the engineer. INF-H = inferred from P&ID connectivity, single reading. INF-M = inferred, alternative reading possible; requires confirmation. Safety-related items are never closed by inference.", { size: 18, color: T.muted }) }));
    out.push(table(["ID", "Type", "Statement / missing information", "Evidence / basis", "Owner", "Status"],
      C.register.map(r => [r.id, r.type, r.statement, r.evidence || "", r.owner || "", r.status || "Open"]), [12, 8, 34, 25, 13, 8]));
  }
  return out;
}

const doc = new Document({
  creator: M.company || "Process Description skill", title: [docTitle, M.unit].filter(Boolean).join(" - "),
  styles: {
    default: { document: { run: { font: FONT, size: 21, color: T.text } } },
    paragraphStyles: [
      { id: "Heading1", name: "Heading 1", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { font: HFONT, size: 26, bold: true, color: T.heading1 },
        paragraph: { spacing: { before: 360, after: 160 }, keepNext: true, outlineLevel: 0,
          ...(T.h1Rule ? { border: { bottom: { style: BorderStyle.SINGLE, size: 6, color: T.accent, space: 2 } } } : {}) } },
      { id: "Heading2", name: "Heading 2", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { font: HFONT, size: 23, bold: true, color: T.heading2 },
        paragraph: { spacing: { before: 240, after: 100 }, keepNext: true, outlineLevel: 1 } },
      { id: "Heading3", name: "Heading 3", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { font: FONT, size: 21, bold: true, color: T.muted },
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
Packer.toBuffer(doc).then(buf => { fs.writeFileSync(outPath, buf); console.log("written", outPath); });
