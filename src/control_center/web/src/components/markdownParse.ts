/**
 * @file A small Markdown parser for what a model writes in chat: headings, paragraphs, lists,
 * quotes, code blocks, tables and rules, with bold, italic, strikethrough, code and links inside.
 *
 * Model output is untrusted, so this never produces HTML. It builds a plain tree that
 * `Markdown.tsx` turns into React elements, and React escapes every string. Raw HTML in the
 * text stays as visible text, images are never loaded (an image becomes a link, so a reply can't
 * make the browser fetch a URL on its own), and a link only keeps http, https and mailto targets.
 * Nesting and input size are capped, and no regular expression backtracks over the whole text.
 */

/** A run of text inside a block. */
export type Inline =
  | { kind: "text"; text: string }
  | { kind: "code"; text: string }
  | { kind: "strong" | "em" | "del" | "span"; children: Inline[] }
  | { kind: "link"; href: string; children: Inline[] }
  | { kind: "break" };

/** One block of a message. */
export type Block =
  | { kind: "paragraph"; children: Inline[] }
  | { kind: "heading"; level: 1 | 2 | 3 | 4 | 5 | 6; children: Inline[] }
  | { kind: "code"; lang: string; text: string }
  | { kind: "quote"; blocks: Block[] }
  | { kind: "list"; ordered: boolean; start: number; items: Block[][] }
  | { kind: "table"; align: Align[]; head: Inline[][]; rows: Inline[][][] }
  | { kind: "rule" };

type Align = "left" | "center" | "right" | null;

/** Deeper lists and quotes than this are shown as plain text. */
const MAX_DEPTH = 6;
/** Deeper bold-in-italic-in-link nesting than this is shown as plain text. */
const MAX_INLINE_DEPTH = 6;
/** Longer messages are cut here (with a note), so a runaway reply can't freeze the page. */
export const MAX_CHARS = 100_000;

const FENCE = /^ {0,3}(`{3,}|~{3,})\s*([^`\s]*)/;
const HEADING = /^ {0,3}(#{1,6})(?:[ \t]+(.*))?$/;
const RULE = /^ {0,3}([-*_])(?:[ \t]*\1){2,}[ \t]*$/;
const ITEM = /^( *)([-*+]|\d{1,9}[.)])(?:[ \t]+(.*))?$/;
const QUOTE = /^ {0,3}> ?(.*)$/;
const DIVIDER_CELL = /^:?-+:?$/;
/** Wider tables are shown as text, and a table stops growing at this many cells. */
const MAX_COLUMNS = 64;
const MAX_CELLS = 20_000;

/** Parses a message into blocks. */
export function parseMarkdown(source: string): Block[] {
  const text = source.length > MAX_CHARS ? source.slice(0, MAX_CHARS) : source;
  return parseBlocks(text.replace(/\r\n?/g, "\n").replace(/\t/g, "    ").split("\n"), 0);
}

function indentOf(line: string): number {
  return line.length - line.trimStart().length;
}

function isBlank(line: string | undefined): boolean {
  return line === undefined || line.trim() === "";
}

/** Whether a line starts a block other than a paragraph, which ends a paragraph above it. */
function startsBlock(line: string, next: string | undefined): boolean {
  return (
    fenceAt(line) !== null ||
    HEADING.test(line) ||
    RULE.test(line) ||
    QUOTE.test(line) ||
    interruptsWithItem(line) ||
    isTableStart(line, next)
  );
}

/** A list item can break into a paragraph, but a numbered one only at 1 ("2023. It was" can't). */
function interruptsWithItem(line: string): boolean {
  const match = ITEM.exec(line);
  if (!match) return false;
  const marker = match[2] ?? "-";
  return !/\d/.test(marker) || /^1[.)]$/.test(marker);
}

/** The fence a line opens, or null. A backtick fence can't have a backtick after it. */
function fenceAt(line: string): { marker: string; lang: string } | null {
  const match = FENCE.exec(line);
  if (!match) return null;
  const marker = match[1] ?? "```";
  if (marker.startsWith("`") && line.indexOf("`", line.indexOf(marker) + marker.length) !== -1) {
    return null;
  }
  return { marker, lang: match[2] ?? "" };
}

/** A heading's words without the closing #s some writers add. */
function headingText(raw: string): string {
  let end = raw.length;
  while (end > 0 && " \t".includes(raw.charAt(end - 1))) end -= 1;
  let hashes = end;
  while (hashes > 0 && raw.charAt(hashes - 1) === "#") hashes -= 1;
  if (hashes < end && (hashes === 0 || " \t".includes(raw.charAt(hashes - 1)))) end = hashes;
  return raw.slice(0, end).trim();
}

/** The divider's cells when `line` is a table divider, else null. */
function dividerCells(line: string): string[] | null {
  if (!line.includes("-") || line.length > MAX_COLUMNS * 64) return null;
  const cells = splitRow(line);
  return cells.length <= MAX_COLUMNS && cells.every((cell) => DIVIDER_CELL.test(cell))
    ? cells
    : null;
}

/** A header row followed by a divider with the same number of columns (the GFM rule). */
function isTableStart(line: string, next: string | undefined): boolean {
  if (next === undefined || !line.includes("|")) return false;
  const divider = dividerCells(next);
  return divider !== null && splitRow(line).length === divider.length;
}

/** The text at `i`, or "" past either end, so reads never need a non-null assertion. */
function charAt(text: string, i: number): string {
  return text.charAt(i);
}

/** Reads one kind of block at line `i`, or returns -1 when the line doesn't start one. */
type Reader = (lines: Lines, i: number, depth: number, out: Block[]) => number;

/** The lines of one level, with where the next non-blank line is from each line. */
class Lines {
  private readonly nextFilled: number[];

  constructor(readonly all: string[]) {
    this.nextFilled = new Array<number>(all.length + 1).fill(all.length);
    for (let k = all.length - 1; k >= 0; k -= 1) {
      this.nextFilled[k] = isBlank(all[k]) ? (this.nextFilled[k + 1] ?? all.length) : k;
    }
  }

  get length(): number {
    return this.all.length;
  }

  at(i: number): string {
    return this.all[i] ?? "";
  }

  /** The index of the first non-blank line at or after `i` (the length when there is none). */
  filledIndex(i: number): number {
    return this.nextFilled[i] ?? this.all.length;
  }

  /** The first non-blank line at or after `i`, or undefined. */
  filledFrom(i: number): string | undefined {
    return this.all[this.filledIndex(i)];
  }
}

const readFenceAt: Reader = (lines, i, _depth, out) => {
  const fence = fenceAt(lines.at(i));
  return fence ? readFence(lines, i, fence.marker, fence.lang, out) : -1;
};

const readHeadingAt: Reader = (lines, i, _depth, out) => {
  const heading = HEADING.exec(lines.at(i));
  if (!heading) return -1;
  const level = (heading[1] ?? "#").length as 1 | 2 | 3 | 4 | 5 | 6;
  out.push({ kind: "heading", level, children: parseInline(headingText(heading[2] ?? "")) });
  return i + 1;
};

const readRuleAt: Reader = (lines, i, _depth, out) => {
  if (!RULE.test(lines.at(i))) return -1;
  out.push({ kind: "rule" });
  return i + 1;
};

const readQuoteAt: Reader = (lines, i, depth, out) =>
  depth < MAX_DEPTH && QUOTE.test(lines.at(i)) ? readQuote(lines, i, depth, out) : -1;

const readListAt: Reader = (lines, i, depth, out) =>
  depth < MAX_DEPTH && ITEM.test(lines.at(i)) ? readList(lines, i, depth, out) : -1;

const readTableAt: Reader = (lines, i, _depth, out) =>
  isTableStart(lines.at(i), lines.all[i + 1]) ? readTable(lines, i, out) : -1;

/** Tried in this order; a line none of them takes starts a paragraph. */
const READERS: Reader[] = [
  readFenceAt,
  readHeadingAt,
  readRuleAt,
  readQuoteAt,
  readListAt,
  readTableAt,
];

function parseBlocks(source: string[], depth: number): Block[] {
  const lines = new Lines(source);
  const blocks: Block[] = [];
  let i = 0;
  while (i < lines.length) {
    if (isBlank(lines.at(i))) {
      i += 1;
      continue;
    }
    let next = -1;
    for (const read of READERS) {
      next = read(lines, i, depth, blocks);
      if (next !== -1) break;
    }
    i = next !== -1 ? next : readParagraph(lines, i, blocks);
  }
  return blocks;
}

/** A fenced code block. One that never closes (a reply still streaming) runs to the end. */
function readFence(lines: Lines, start: number, marker: string, lang: string, out: Block[]) {
  const indent = indentOf(lines.at(start));
  const closing = new RegExp(`^ *${marker.charAt(0) === "~" ? "~" : "`"}{${marker.length},} *$`);
  const body: string[] = [];
  let i = start + 1;
  while (i < lines.length && !closing.test(lines.at(i))) {
    const line = lines.at(i);
    body.push(line.slice(Math.min(indent, indentOf(line))));
    i += 1;
  }
  out.push({ kind: "code", lang, text: body.join("\n") });
  return Math.min(i + 1, lines.length);
}

function readQuote(lines: Lines, start: number, depth: number, out: Block[]) {
  const body: string[] = [];
  let i = start;
  for (let match = QUOTE.exec(lines.at(i)); match; match = QUOTE.exec(lines.at(i))) {
    body.push(match[1] ?? "");
    i += 1;
    if (i >= lines.length) break;
  }
  out.push({ kind: "quote", blocks: parseBlocks(body, depth + 1) });
  return i;
}

interface ListKind {
  base: number;
  ordered: boolean;
}

/** The item starting at line `i` when it belongs to this list, else null. */
function itemAt(lines: Lines, i: number, list: ListKind) {
  const match = ITEM.exec(lines.at(i));
  if (!match || (match[1] ?? "").length !== list.base) return null;
  const marker = match[2] ?? "-";
  if (/\d/.test(marker) !== list.ordered) return null;
  return { content: list.base + marker.length + 1, first: match[3] ?? "" };
}

/**
 * The lines under one item: indented further than the list, blank lines the item carries on
 * after, and lazy lines that carry its paragraph on. Returns the line after the item.
 */
function readItemBody(lines: Lines, i: number, list: ListKind, content: number, body: string[]) {
  while (i < lines.length) {
    const line = lines.at(i);
    if (isBlank(line)) {
      const next = lines.filledFrom(i);
      if (next === undefined || indentOf(next) <= list.base) return i;
      body.push("");
    } else if (indentOf(line) > list.base) {
      body.push(line.slice(Math.min(content, indentOf(line))));
    } else if (ITEM.test(line) || startsBlock(line, lines.all[i + 1])) {
      return i;
    } else {
      body.push(line.trimStart());
    }
    i += 1;
  }
  return i;
}

/**
 * A list: items of the same kind at the first item's indent, each with the lines under it
 * parsed again as blocks, which is how lists nest.
 */
function readList(lines: Lines, start: number, depth: number, out: Block[]) {
  const first = ITEM.exec(lines.at(start));
  const marker = first?.[2] ?? "-";
  const list: ListKind = { base: (first?.[1] ?? "").length, ordered: /\d/.test(marker) };
  const items: Block[][] = [];
  let i = start;
  for (let item = itemAt(lines, i, list); item; item = itemAt(lines, i, list)) {
    const body = [item.first];
    i = readItemBody(lines, i + 1, list, item.content, body);
    items.push(parseBlocks(body, depth + 1));
    i = skipLooseGap(lines, i);
  }
  out.push({ kind: "list", ordered: list.ordered, start: listStart(marker, list.ordered), items });
  return i;
}

/** Steps over the blank lines between two items of a loose list. */
function skipLooseGap(lines: Lines, i: number): number {
  const next = lines.filledIndex(i);
  return next < lines.length && ITEM.test(lines.at(next)) ? next : i;
}

/** The number an ordered list starts at ("3." starts at 3). */
function listStart(marker: string, ordered: boolean): number {
  const number = Number.parseInt(marker, 10);
  return ordered && Number.isFinite(number) ? number : 1;
}

function splitRow(line: string): string[] {
  let row = line.trim();
  if (row.startsWith("|")) row = row.slice(1);
  if (row.endsWith("|") && !row.endsWith("\\|")) row = row.slice(0, -1);
  const cells: string[] = [];
  let cell = "";
  for (let k = 0; k < row.length; k += 1) {
    const ch = row[k];
    if (ch === "\\" && row[k + 1] === "|") {
      cell += "|";
      k += 1;
    } else if (ch === "|") {
      cells.push(cell.trim());
      cell = "";
    } else {
      cell += ch;
    }
  }
  cells.push(cell.trim());
  return cells;
}

function readTable(lines: Lines, start: number, out: Block[]) {
  const head = splitRow(lines.at(start));
  const align: Align[] = splitRow(lines.at(start + 1)).map((cell) => {
    const left = cell.startsWith(":");
    const right = cell.endsWith(":");
    if (left && right) return "center";
    if (right) return "right";
    if (left) return "left";
    return null;
  });
  const width = head.length;
  const fit = (cells: string[]) =>
    Array.from({ length: width }, (_, k) => parseInline(cells[k] ?? ""));
  const rows: Inline[][][] = [];
  let i = start + 2;
  const maxRows = Math.floor(MAX_CELLS / width) - 1;
  while (
    i < lines.length &&
    rows.length < maxRows &&
    !isBlank(lines.at(i)) &&
    lines.at(i).includes("|")
  ) {
    rows.push(fit(splitRow(lines.at(i))));
    i += 1;
  }
  out.push({ kind: "table", align: align.slice(0, width), head: fit(head), rows });
  return i;
}

/** Lines up to a blank line or another block. A single line break inside is kept. */
function readParagraph(lines: Lines, start: number, out: Block[]) {
  const body = [lines.at(start).trim()];
  let i = start + 1;
  while (i < lines.length) {
    const line = lines.at(i);
    if (isBlank(line) || startsBlock(line, lines.all[i + 1])) break;
    body.push(line.trim());
    i += 1;
  }
  const children: Inline[] = [];
  body.forEach((part, k) => {
    if (k > 0) children.push({ kind: "break" });
    children.push(...parseInline(part));
  });
  out.push({ kind: "paragraph", children });
  return i;
}

/** The link targets a reply may point to. Anything else is shown as text. */
export function safeHref(raw: string): string | null {
  const href = raw.trim().replace(/^<|>$/g, "");
  let url: URL;
  try {
    url = new URL(href);
  } catch {
    return null;
  }
  return ["http:", "https:", "mailto:"].includes(url.protocol) ? url.href : null;
}

const PUNCTUATION = "!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~";
const BARE_URL = /https?:\/\/[^\s<>"]{1,2048}/y;

/** Drops punctuation that ends a sentence rather than the URL, keeping a balanced ")". */
function trimUrl(url: string): string {
  let open = 0;
  let shut = 0;
  for (const ch of url) {
    if (ch === "(") open += 1;
    else if (ch === ")") shut += 1;
  }
  let end = url.length;
  while (end > 0 && ".,;:!?)'*_~".includes(url.charAt(end - 1))) {
    if (url.charAt(end - 1) === ")") {
      if (shut <= open) break;
      shut -= 1;
    }
    end -= 1;
  }
  return url.slice(0, end);
}

/** The ")" that closes a link target opened just before `from`, counting nested brackets. */
function closingParen(text: string, from: number, end: number): number {
  const limit = Math.min(end, from + 2048);
  let depth = 0;
  for (let k = from; k < limit; k += 1) {
    const ch = text.charAt(k);
    if (ch === "(") depth += 1;
    else if (ch === ")") {
      if (depth === 0) return k;
      depth -= 1;
    } else if (ch === "\n") return -1;
  }
  return -1;
}

/** Parses the runs inside one block. */
export function parseInline(text: string): Inline[] {
  return new InlineParser(text).run(0, text.length, 0);
}

/** An inline node and where reading carries on after it. */
interface Taken {
  node: Inline;
  next: number;
}

/**
 * Reads inline Markdown left to right. Each opener looks for the next closer once; a closer
 * that isn't there is remembered, so a reply full of stray `*` stays linear in time.
 */
class InlineParser {
  /** Where each token was last found (-1: nowhere after the last search). */
  private readonly seen = new Map<string, { from: number; at: number }>();

  constructor(private readonly text: string) {}

  /** The next `token` at or after `from` and before `end`, or -1. */
  private find(token: string, from: number, end: number): number {
    const last = this.seen.get(token);
    let at: number;
    if (last && from >= last.from && (last.at === -1 || last.at >= from)) {
      at = last.at;
    } else {
      at = this.text.indexOf(token, from);
      this.seen.set(token, { from, at });
    }
    return at !== -1 && at + token.length <= end ? at : -1;
  }

  run(start: number, end: number, depth: number): Inline[] {
    const out: Inline[] = [];
    let plain = "";
    const flush = () => {
      if (plain) out.push({ kind: "text", text: plain });
      plain = "";
    };
    const text = this.text;
    let i = start;
    while (i < end) {
      const ch = charAt(text, i);
      const escaped = charAt(text, i + 1);
      if (ch === "\\" && i + 1 < end && escaped !== "" && PUNCTUATION.includes(escaped)) {
        plain += text[i + 1];
        i += 2;
        continue;
      }
      const taken = this.special(i, end, depth);
      if (taken) {
        flush();
        out.push(taken.node);
        i = taken.next;
        continue;
      }
      plain += ch;
      i += 1;
    }
    flush();
    return out;
  }

  private special(i: number, end: number, depth: number): Taken | null {
    const ch = charAt(this.text, i);
    if (ch === "`") return this.code(i, end);
    if (ch === "h") return this.bareUrl(i, end);
    if (depth >= MAX_INLINE_DEPTH) return null;
    // An image is shown as a link to it, never loaded.
    if (ch === "!" && charAt(this.text, i + 1) === "[") return this.link(i + 1, end, depth);
    if (ch === "[") return this.link(i, end, depth);
    return this.emphasis(i, end, depth);
  }

  private emphasis(i: number, end: number, depth: number): Taken | null {
    const triple = this.text.slice(i, i + 3);
    if (triple === "***" || triple === "___") {
      const both = this.wrap(i, end, triple, "strong", depth);
      if (both && both.node.kind === "strong") {
        return {
          node: { kind: "strong", children: [{ kind: "em", children: both.node.children }] },
          next: both.next,
        };
      }
    }
    const pair = this.text.slice(i, i + 2);
    if (pair === "~~") return this.wrap(i, end, "~~", "del", depth);
    if (pair === "**" || pair === "__") return this.wrap(i, end, pair, "strong", depth);
    const ch = charAt(this.text, i);
    return ch === "*" || ch === "_" ? this.wrap(i, end, ch, "em", depth) : null;
  }

  private code(i: number, end: number) {
    let ticks = 0;
    while (this.text[i + ticks] === "`") ticks += 1;
    const fence = "`".repeat(ticks);
    const close = this.closer(fence, i + ticks);
    if (close === -1 || close + ticks > end) {
      return { node: { kind: "text", text: fence } as Inline, next: i + ticks };
    }
    let body = this.text.slice(i + ticks, close);
    if (body.length > 1 && body.startsWith(" ") && body.endsWith(" ")) body = body.slice(1, -1);
    return { node: { kind: "code", text: body } as Inline, next: close + ticks };
  }

  private bareUrl(i: number, end: number): Taken | null {
    if (this.inLink > 0) return null;
    // Only at the start of a word, so "xhttp://" and "a/http://" are left alone.
    if (i > 0 && /[\w/]/.test(charAt(this.text, i - 1))) return null;
    BARE_URL.lastIndex = i;
    const match = BARE_URL.exec(this.text);
    if (!match) return null;
    const raw = trimUrl(match[0].slice(0, end - i));
    const href = safeHref(raw);
    if (!href || raw.length <= "https://".length) return null;
    return {
      node: { kind: "link", href, children: [{ kind: "text", text: raw }] } as Inline,
      next: i + raw.length,
    };
  }

  /** Above zero while reading a link's words, where another link would nest inside it. */
  private inLink = 0;

  private link(i: number, end: number, depth: number): Taken | null {
    if (this.inLink > 0) return null;
    const close = this.find("]", i + 1, end);
    if (close === -1 || charAt(this.text, close + 1) !== "(") return null;
    const paren = closingParen(this.text, close + 2, end);
    if (paren === -1) return null;
    this.inLink += 1;
    const label = this.run(i + 1, close, depth + 1);
    this.inLink -= 1;
    const target =
      this.text
        .slice(close + 2, paren)
        .trim()
        .split(/\s+/)[0] ?? "";
    const href = safeHref(target);
    // A link to anything else (javascript:, a relative path) keeps only its words.
    const node: Inline = href
      ? { kind: "link", href, children: label.length ? label : [{ kind: "text", text: target }] }
      : { kind: "span", children: label };
    return { node, next: paren + 1 };
  }

  /** Where each marker's next valid closer was last found, as `find` keeps for tokens. */
  private readonly closers = new Map<string, { from: number; at: number }>();

  /**
   * The first closer for `marker` at or after `from`: not after a space, not half of a longer
   * run, and for "_" not inside a word. None of that depends on the opener, so the answer is
   * cached and a line full of openers without closers costs one pass, not one per opener.
   */
  private closer(marker: string, from: number): number {
    const last = this.closers.get(marker);
    if (last && from >= last.from && (last.at === -1 || last.at >= from)) return last.at;
    let at = -1;
    let k = from;
    while (k < this.text.length) {
      const close = this.find(marker, k, this.text.length);
      if (close === -1 || this.closes(marker, close)) {
        at = close;
        break;
      }
      k = close + (marker.startsWith("`") ? marker.length : this.doubled(marker, close) ? 2 : 1);
    }
    this.closers.set(marker, { from, at });
    return at;
  }

  /** A single "*" or "_" that is half of a pair. */
  private doubled(marker: string, at: number): boolean {
    return marker.length === 1 && charAt(this.text, at + 1) === marker;
  }

  /** Whether the marker at `at` can close: after a word, not half a pair, "_" not mid-word. */
  private closes(marker: string, at: number): boolean {
    const text = this.text;
    // A code span closes on a run of exactly as many backticks as opened it.
    if (marker.startsWith("`")) {
      return charAt(text, at - 1) !== "`" && charAt(text, at + marker.length) !== "`";
    }
    if (at === 0 || /\s/.test(charAt(text, at - 1)) || this.doubled(marker, at)) return false;
    return !(marker.startsWith("_") && /\w/.test(charAt(text, at + marker.length)));
  }

  private wrap(
    i: number,
    end: number,
    marker: string,
    kind: "strong" | "em" | "del",
    depth: number,
  ) {
    const text = this.text;
    const inner = i + marker.length;
    // An opener must touch a word: "a * b" and "2 * 3" stay as they are.
    if (inner >= end || /\s/.test(charAt(text, inner))) return null;
    // "_" inside a word (snake_case) is not emphasis.
    if (marker.startsWith("_") && /\w/.test(charAt(text, i - 1))) return null;
    // The first character after the opener can't close it, so the search starts one later.
    const close = this.closer(marker, inner + 1);
    if (close === -1 || close + marker.length > end) return null;
    return {
      node: { kind, children: this.run(inner, close, depth + 1) } as Inline,
      next: close + marker.length,
    };
  }
}
