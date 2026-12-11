"use client";

import React, { useState } from "react";
import { Check, Copy } from "lucide-react";

function CopyCodeButton({ code }: { code: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <button
      type="button"
      onClick={() => {
        navigator.clipboard?.writeText(code);
        setCopied(true);
        setTimeout(() => setCopied(false), 1800);
      }}
      className="inline-flex items-center gap-1 rounded-md px-2 py-0.5 text-[11px] text-slate-300 hover:bg-white/10 cursor-pointer transition-colors"
    >
      {copied ? <Check className="h-3 w-3 text-emerald-400" /> : <Copy className="h-3 w-3" />}
      {copied ? "Copied" : "Copy"}
    </button>
  );
}

function renderInlineMarkdown(text: string): React.ReactNode[] {
  // Parse inline links [label](url), inline code `...`, bold **...**, italic *...*, math $...$
  const pattern =
    /(\[[^\]]+\]\(https?:\/\/[^\s)]+\)|`[^`]+`|\*\*[^*]+\*\*|\$[^$\n]+\$|\*[^*\n]+\*)/g;
  const parts = text.split(pattern);

  return parts.map((part, i) => {
    if (!part) return null;
    if (part.startsWith("[") && part.includes("](") && part.endsWith(")")) {
      const splitIdx = part.indexOf("](");
      const label = part.slice(1, splitIdx);
      const href = part.slice(splitIdx + 2, -1);
      return (
        <a
          key={i}
          href={href}
          target="_blank"
          rel="noopener noreferrer"
          className="font-medium text-[var(--echo-accent)] underline decoration-[var(--echo-accent)]/40 underline-offset-2 hover:opacity-80"
        >
          {label}
        </a>
      );
    }
    if (part.startsWith("`") && part.endsWith("`") && part.length >= 2) {
      return (
        <code
          key={i}
          className="rounded border border-[var(--echo-border)] bg-[var(--echo-bg-subtle)] px-1.5 py-0.5 font-mono text-[12px] text-[var(--echo-fg)]"
        >
          {part.slice(1, -1)}
        </code>
      );
    }
    if (part.startsWith("**") && part.endsWith("**") && part.length >= 4) {
      return (
        <strong key={i} className="font-semibold text-[var(--echo-fg)]">
          {part.slice(2, -2)}
        </strong>
      );
    }
    if (part.startsWith("$") && part.endsWith("$") && part.length >= 3) {
      return (
        <span
          key={i}
          className="rounded bg-[var(--echo-bg-subtle)] px-1.5 py-0.5 font-mono text-[12px] text-[var(--echo-fg)]"
        >
          {part.slice(1, -1)}
        </span>
      );
    }
    if (part.startsWith("*") && part.endsWith("*") && part.length >= 3) {
      return <em key={i}>{part.slice(1, -1)}</em>;
    }
    return <React.Fragment key={i}>{part}</React.Fragment>;
  });
}

function renderMarkdownProse(block: string) {
  const lines = block.split("\n");
  const nodes: React.ReactNode[] = [];
  let idx = 0;

  while (idx < lines.length) {
    const line = lines[idx];
    const trimmed = line.trim();

    if (!trimmed) {
      idx += 1;
      continue;
    }

    // Display Math Block $$ ... $$
    if (trimmed.startsWith("$$")) {
      const mathLines: string[] = [];
      if (trimmed.endsWith("$$") && trimmed.length > 4) {
        mathLines.push(trimmed.slice(2, -2).trim());
        idx += 1;
      } else {
        idx += 1;
        while (idx < lines.length && !lines[idx].trim().endsWith("$$")) {
          mathLines.push(lines[idx]);
          idx += 1;
        }
        if (idx < lines.length) {
          const closing = lines[idx].trim().replace(/\$\$$/, "").trim();
          if (closing) mathLines.push(closing);
          idx += 1;
        }
      }
      nodes.push(
        <div
          key={`math-${idx}`}
          className="my-2 overflow-x-auto rounded-md border border-[var(--echo-border)] bg-[var(--echo-bg-subtle)] px-4 py-2.5 text-center font-mono text-xs text-[var(--echo-fg)]"
        >
          {mathLines.join("\n")}
        </div>
      );
      continue;
    }

    // Markdown Table (| a | b |)
    if (
      trimmed.startsWith("|") &&
      idx + 1 < lines.length &&
      lines[idx + 1].trim().startsWith("|") &&
      lines[idx + 1].includes("---")
    ) {
      const parseCells = (rowStr: string) =>
        rowStr
          .trim()
          .replace(/^\|/, "")
          .replace(/\|$/, "")
          .split("|")
          .map((c) => c.trim());

      const headers = parseCells(lines[idx]);
      idx += 2; // skip separator
      const bodyRows: string[][] = [];
      while (idx < lines.length && lines[idx].trim().startsWith("|")) {
        bodyRows.push(parseCells(lines[idx]));
        idx += 1;
      }
      nodes.push(
        <div key={`tbl-${idx}`} className="my-2 overflow-x-auto rounded-xl border border-[var(--echo-border)]">
          <table className="w-full border-collapse text-left text-xs">
            <thead className="bg-[var(--echo-bg-subtle)] text-[var(--echo-fg)]">
              <tr>
                {headers.map((h, hi) => (
                  <th key={hi} className="border-b border-[var(--echo-border)] px-3 py-2 font-semibold">
                    {renderInlineMarkdown(h)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {bodyRows.map((row, ri) => (
                <tr key={ri} className="border-b border-[var(--echo-border)]/50 last:border-none">
                  {row.map((cell, ci) => (
                    <td key={ci} className="px-3 py-2 text-[var(--echo-fg-muted)]">
                      {renderInlineMarkdown(cell)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      );
      continue;
    }

    // Headings
    const headingMatch = trimmed.match(/^(#{1,3})\s+(.+)$/);
    if (headingMatch) {
      const level = headingMatch[1].length;
      const cls =
        level === 1
          ? "mt-3.5 mb-1.5 text-base font-bold tracking-tight text-[var(--echo-fg)]"
          : level === 2
          ? "mt-3 mb-1 text-sm font-semibold text-[var(--echo-accent)]"
          : "mt-2 mb-0.5 text-sm font-semibold text-[var(--echo-fg)]";
      nodes.push(
        <div key={`h-${idx}`} className={cls}>
          {renderInlineMarkdown(headingMatch[2])}
        </div>
      );
      idx += 1;
      continue;
    }

    // Blockquotes
    if (trimmed.startsWith("> ")) {
      nodes.push(
        <blockquote
          key={`bq-${idx}`}
          className="my-2 border-l-2 border-[var(--echo-accent)] bg-[var(--echo-bg-subtle)]/70 py-1.5 pl-3 text-xs italic text-[var(--echo-fg-muted)]"
        >
          {renderInlineMarkdown(trimmed.slice(2))}
        </blockquote>
      );
      idx += 1;
      continue;
    }

    // Bullet List
    if (/^[-*•]\s+/.test(trimmed)) {
      const items: string[] = [];
      while (idx < lines.length && /^[-*•]\s+/.test(lines[idx].trim())) {
        items.push(lines[idx].trim().replace(/^[-*•]\s+/, ""));
        idx += 1;
      }
      nodes.push(
        <ul key={`ul-${idx}`} className="my-1.5 list-disc space-y-1 pl-5 text-sm">
          {items.map((item, k) => (
            <li key={k}>{renderInlineMarkdown(item)}</li>
          ))}
        </ul>
      );
      continue;
    }

    // Numbered List
    if (/^\d+\.\s+/.test(trimmed)) {
      const items: string[] = [];
      while (idx < lines.length && /^\d+\.\s+/.test(lines[idx].trim())) {
        items.push(lines[idx].trim().replace(/^\d+\.\s+/, ""));
        idx += 1;
      }
      nodes.push(
        <ol key={`ol-${idx}`} className="my-1.5 list-decimal space-y-1 pl-5 text-sm">
          {items.map((item, k) => (
            <li key={k}>{renderInlineMarkdown(item)}</li>
          ))}
        </ol>
      );
      continue;
    }

    nodes.push(
      <p key={`p-${idx}`} className="leading-relaxed">
        {renderInlineMarkdown(line)}
      </p>
    );
    idx += 1;
  }

  return nodes;
}

export function MarkdownMessage({ content }: { content: string }) {
  // Split fenced code blocks ```lang\n...\n``` cleanly
  const segments = content.split(/(```[\s\S]*?```)/g);

  return (
    <div className="space-y-2 text-sm break-words">
      {segments.map((seg, i) => {
        if (seg.startsWith("```") && seg.endsWith("```")) {
          const inner = seg.slice(3, -3);
          const firstNl = inner.indexOf("\n");
          const lang = firstNl >= 0 ? inner.slice(0, firstNl).trim() || "code" : "code";
          const code = firstNl >= 0 ? inner.slice(firstNl + 1) : inner;
          return (
            <div
              key={i}
              className="my-2.5 overflow-hidden rounded-lg border border-[var(--echo-border-strong)] bg-[#0b0d12] text-[#e5e7eb]"
            >
              <div className="flex items-center justify-between border-b border-white/10 bg-[#12151d] px-3 py-1.5 text-[11px] text-[#9ca3af]">
                <span className="font-mono uppercase tracking-wider text-[var(--echo-accent)]">{lang}</span>
                <CopyCodeButton code={code} />
              </div>
              <pre className="overflow-x-auto p-3.5 font-mono text-xs leading-relaxed text-[#f3f4f6]">
                <code>{code}</code>
              </pre>
            </div>
          );
        }

        if (!seg.trim()) return null;
        return <React.Fragment key={i}>{renderMarkdownProse(seg)}</React.Fragment>;
      })}
    </div>
  );
}
