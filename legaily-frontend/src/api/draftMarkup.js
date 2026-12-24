// Drafts are stored as text with three markers (**bold**, __underline__,
// ==centred line==), which the PDF and Word exports read. The editor shows
// real formatting instead; these two functions convert between them.
//
// The rules must match _parse_formatted_content and _split_at_gap in
// legaily-backend-fastapi/app/drafts/service.py, or the page would show one
// thing and the download another.

// "______" is a blank to fill in and "=====" a ruled line, not markers.
const MARKERS = /_{3,}|={3,}|\*\*|__|==/g;
// What follows a long run of spaces goes to the right margin.
const RIGHT = /^ {20,}(?=\S)/;
const GAP = /(\S)( {8,})(?=\S)/g;
const MAX_RIGHT_CHARS = 60;
const RIGHT_SPACES = 40;

const parseRuns = (line) => {
  const runs = [];
  let bold = false;
  let underline = false;
  let centred = false;
  const add = (text) => {
    if (!text) return;
    const last = runs[runs.length - 1];
    if (last && last.bold === bold && last.underline === underline) last.text += text;
    else runs.push({ text, bold, underline });
  };
  let position = 0;
  for (const match of line.matchAll(MARKERS)) {
    add(line.slice(position, match.index));
    position = match.index + match[0].length;
    if (match[0] === "**") bold = !bold;
    else if (match[0] === "__") underline = !underline;
    else if (match[0] === "==") centred = true;
    else add(match[0]);
  }
  add(line.slice(position));
  return { runs, centred };
};

const toNodes = (runs, start, end) => {
  const nodes = [];
  let offset = 0;
  runs.forEach(({ text, bold, underline }) => {
    const piece = text.slice(Math.max(0, start - offset), Math.max(0, end - offset));
    offset += text.length;
    if (!piece) return;
    const marks = [];
    if (bold) marks.push({ type: "bold" });
    if (underline) marks.push({ type: "underline" });
    nodes.push({ type: "text", text: piece, ...(marks.length && { marks }) });
  });
  return nodes;
};

const parseLine = (line) => {
  const { runs, centred } = parseRuns(line);
  const text = runs.map((run) => run.text).join("");
  const paragraph = (align, content) => ({
    type: "paragraph",
    attrs: { align },
    ...(content.length && { content }),
  });
  if (centred) return paragraph("center", toNodes(runs, 0, text.length));

  const right = text.match(RIGHT);
  if (right) return paragraph("right", toNodes(runs, right[0].length, text.length));

  const gap = [...text.matchAll(GAP)].pop();
  if (gap) {
    const start = gap.index + gap[1].length;
    const end = start + gap[2].length;
    if (text.length - end <= MAX_RIGHT_CHARS) {
      return paragraph("left", [
        ...toNodes(runs, 0, start),
        { type: "gap", attrs: { size: gap[2].length } },
        ...toNodes(runs, end, text.length),
      ]);
    }
  }
  return paragraph("left", toNodes(runs, 0, text.length));
};

/** Stored text -> the editor's document. */
export const markupToDoc = (markup) => ({
  type: "doc",
  content: markup.replace(/\r\n?/g, "\n").split("\n").map(parseLine),
});

const lineToMarkup = (nodes, align) => {
  let line = "";
  let bold = false;
  let underline = false;
  const set = (nextBold, nextUnderline) => {
    if (nextBold !== bold) line += "**";
    if (nextUnderline !== underline) line += "__";
    bold = nextBold;
    underline = nextUnderline;
  };
  nodes.forEach((node) => {
    if (node.type === "gap") {
      set(false, false);
      line += " ".repeat(node.attrs?.size || RIGHT_SPACES);
      return;
    }
    const has = (type) => Boolean(node.marks?.some((mark) => mark.type === type));
    // An underlined "____" would run into its own markers.
    const touches = /^_|_$/.test(node.text) || line.endsWith("_");
    set(has("bold"), has("underline") && !touches);
    line += node.text;
  });
  set(false, false);
  if (!line.trim()) return "";
  if (align === "center") return `==${line}==`;
  if (align === "right") return " ".repeat(RIGHT_SPACES) + line.trimStart();
  return line;
};

/** The editor's document (as JSON) -> stored text. */
export const docToMarkup = (doc) =>
  (doc.content || [])
    .flatMap((paragraph) => {
      const lines = [[]];
      (paragraph.content || []).forEach((node) => {
        if (node.type === "hardBreak") lines.push([]);
        else lines[lines.length - 1].push(node);
      });
      return lines.map((nodes) => lineToMarkup(nodes, paragraph.attrs?.align));
    })
    .join("\n");
