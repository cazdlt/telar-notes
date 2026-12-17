import katex from 'katex';

export interface MathMatch {
  from: number;
  to: number;
  tex: string;
  display: boolean;
}

const KATEX_OPTIONS = {
  throwOnError: false,
  strict: false,
  trust: false,
} as const;

/** Render a TeX expression to HTML using KaTeX with safe defaults. */
export function renderKatex(tex: string, displayMode: boolean): string {
  return katex.renderToString(tex.trim(), {
    ...KATEX_OPTIONS,
    displayMode,
  });
}

function isEscaped(text: string, index: number): boolean {
  let backslashes = 0;
  for (let i = index - 1; i >= 0 && text[i] === '\\'; i -= 1) {
    backslashes += 1;
  }
  return backslashes % 2 === 1;
}

function isWhitespace(ch: string | undefined): boolean {
  return ch === ' ' || ch === '\t' || ch === '\n' || ch === '\r';
}

function isDigit(ch: string | undefined): boolean {
  return ch !== undefined && ch >= '0' && ch <= '9';
}

/**
 * Find closing single `$` for an inline math span starting after the opening `$` at `openIndex`.
 * Returns the index of the closing `$`, or `-1` if no valid span exists on the same line.
 */
export function findInlineMathEnd(text: string, openIndex: number): number {
  const afterOpen = text[openIndex + 1];
  if (!afterOpen || afterOpen === '$' || afterOpen === '\n' || isWhitespace(afterOpen)) {
    return -1;
  }

  for (let i = openIndex + 1; i < text.length; i += 1) {
    const ch = text[i];
    if (ch === '\n') return -1;
    if (ch === '\\') {
      i += 1;
      continue;
    }
    if (ch === '$') {
      if (text[i + 1] === '$') return -1;
      const beforeClose = text[i - 1];
      const afterClose = text[i + 1];
      if (isWhitespace(beforeClose) || isDigit(afterClose)) continue;
      if (i === openIndex + 1) continue;
      return i;
    }
  }
  return -1;
}

/**
 * Scan a Markdown document for display (`$$...$$`) and inline (`$...$`) math spans.
 * Regions where `isExcluded(from, to)` returns true (such as code blocks, inline code,
 * frontmatter, or links) are skipped.
 */
export function scanMathRanges(
  text: string,
  isExcluded?: (from: number, to: number) => boolean,
): MathMatch[] {
  const matches: MathMatch[] = [];
  const covered: Array<{ from: number; to: number }> = [];
  const isCovered = (from: number, to: number): boolean =>
    covered.some((range) => from < range.to && to > range.from);

  // 1. Display math: $$...$$ (single-line or multi-line)
  let i = 0;
  while (i < text.length - 1) {
    if (text[i] === '$' && text[i + 1] === '$' && !isEscaped(text, i)) {
      let close = -1;
      let j = i + 2;
      while (j < text.length - 1) {
        if (text[j] === '\\') {
          j += 2;
          continue;
        }
        if (text[j] === '$' && text[j + 1] === '$') {
          close = j;
          break;
        }
        j += 1;
      }
      if (close !== -1) {
        const from = i;
        const to = close + 2;
        const tex = text.slice(i + 2, close);
        if (tex.trim().length > 0 && !isExcluded?.(from, to)) {
          matches.push({ from, to, tex, display: true });
          covered.push({ from, to });
        }
        i = to;
        continue;
      }
    }
    i += 1;
  }

  // 2. Inline math: $...$
  i = 0;
  while (i < text.length) {
    if (text[i] === '$' && text[i + 1] !== '$' && !isEscaped(text, i)) {
      if (isCovered(i, i + 1)) {
        i += 1;
        continue;
      }
      const close = findInlineMathEnd(text, i);
      if (close !== -1) {
        const from = i;
        const to = close + 1;
        if (!isCovered(from, to) && !isExcluded?.(from, to)) {
          matches.push({ from, to, tex: text.slice(i + 1, close), display: false });
          covered.push({ from, to });
          i = to;
          continue;
        }
      }
    }
    i += 1;
  }

  matches.sort((a, b) => a.from - b.from);
  return matches;
}
