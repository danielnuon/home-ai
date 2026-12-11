/**
 * @file Shows a model's reply as formatted text (headings, lists, tables, code) the way other
 * chat apps do. The parser in `markdown.ts` builds a plain tree and this turns it into React
 * elements, so nothing a model writes is ever read as HTML.
 */
import { Check, Copy } from "lucide-react";
import { useMemo, useState, type ReactNode } from "react";
import { MAX_CHARS, parseMarkdown, type Block, type Inline } from "./markdownParse";

function inlines(nodes: Inline[]): ReactNode[] {
  return nodes.map((node, key) => {
    switch (node.kind) {
      case "text":
        return node.text;
      case "break":
        return <br key={key} />;
      case "code":
        return <code key={key}>{node.text}</code>;
      case "strong":
        return <strong key={key}>{inlines(node.children)}</strong>;
      case "em":
        return <em key={key}>{inlines(node.children)}</em>;
      case "del":
        return <del key={key}>{inlines(node.children)}</del>;
      case "span":
        return <span key={key}>{inlines(node.children)}</span>;
      case "link":
        return (
          <a
            key={key}
            href={node.href}
            title={node.href}
            target="_blank"
            rel="noopener noreferrer nofollow"
          >
            {inlines(node.children)}
          </a>
        );
    }
  });
}

/** A code block with its language and a Copy button. */
function CodeBlock({ lang, text }: { lang: string; text: string }) {
  const [copied, setCopied] = useState(false);
  const copy = () => {
    void navigator.clipboard?.writeText(text).then(() => {
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1500);
    });
  };
  return (
    <div className="md-code">
      <div className="md-code-bar row">
        <span className="tiny muted">{lang || "code"}</span>
        <button type="button" className="btn ghost chat-tool" onClick={copy}>
          {copied ? <Check size={14} aria-hidden="true" /> : <Copy size={14} aria-hidden="true" />}
          {copied ? "Copied" : "Copy"}
        </button>
      </div>
      <pre tabIndex={0}>
        <code>{text}</code>
      </pre>
    </div>
  );
}

function Table({ block }: { block: Extract<Block, { kind: "table" }> }) {
  const align = (k: number) => ({ textAlign: block.align[k] ?? undefined });
  return (
    <table>
      <thead>
        <tr>
          {block.head.map((cell, k) => (
            <th key={k} style={align(k)}>
              {inlines(cell)}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {block.rows.map((row, r) => (
          <tr key={r}>
            {row.map((cell, k) => (
              <td key={k} style={align(k)}>
                {inlines(cell)}
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function List({ block, end }: { block: Extract<Block, { kind: "list" }>; end: ReactNode }) {
  const items = block.items.map((item, k) => (
    <li key={k}>{blocks(item, k === block.items.length - 1 ? end : undefined)}</li>
  ));
  if (!block.ordered) return <ul>{items}</ul>;
  return <ol start={block.start === 1 ? undefined : block.start}>{items}</ol>;
}

/** One block; `end` goes after its last words (the streaming cursor). */
function BlockView({ block, end }: { block: Block; end: ReactNode }) {
  switch (block.kind) {
    case "paragraph":
      return (
        <p>
          {inlines(block.children)}
          {end}
        </p>
      );
    case "heading": {
      // A reply's "#" sits under the page's own headings, so it starts at h3.
      const Tag = `h${Math.min(block.level + 2, 6)}` as "h3" | "h4" | "h5" | "h6";
      return (
        <Tag className={`md-h${block.level}`}>
          {inlines(block.children)}
          {end}
        </Tag>
      );
    }
    case "quote":
      return <blockquote>{blocks(block.blocks, end)}</blockquote>;
    case "list":
      return <List block={block} end={end} />;
    default:
      return <Boxed block={block} end={end} />;
  }
}

/** Blocks that can't hold the cursor inside them, so it follows them. */
function Boxed({ block, end }: { block: Block; end: ReactNode }) {
  let inner: ReactNode = <hr />;
  if (block.kind === "code") inner = <CodeBlock lang={block.lang} text={block.text} />;
  if (block.kind === "table") inner = <Table block={block} />;
  return (
    <div
      className={block.kind === "table" ? "md-table" : undefined}
      tabIndex={block.kind === "table" ? 0 : undefined}
    >
      {inner}
      {end}
    </div>
  );
}

function blocks(list: Block[], tail?: ReactNode): ReactNode[] {
  return list.map((block, key) => (
    <BlockView key={key} block={block} end={key === list.length - 1 ? tail : null} />
  ));
}

interface MarkdownProps {
  text: string;
  /** Put at the end of the last line, such as the cursor while a reply streams. */
  tail?: ReactNode;
}

/** A model's reply, formatted. */
export function Markdown({ text, tail }: MarkdownProps) {
  // A streaming reply re-renders on every token, so the parse is kept until the text changes.
  const parsed = useMemo(() => parseMarkdown(text), [text]);
  return (
    <div className="md">
      {parsed.length ? blocks(parsed, tail) : tail}
      {text.length > MAX_CHARS && (
        <p className="muted small">The rest of this reply is too long to show.</p>
      )}
    </div>
  );
}
