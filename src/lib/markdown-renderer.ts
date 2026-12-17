import DOMPurify from 'dompurify';
import { Marked, type TokenizerAndRendererExtension } from 'marked';
import { findInlineMathEnd, renderKatex } from './math';

const SANITIZE_OPTIONS = {
  USE_PROFILES: { html: true },
  ADD_ATTR: ['target', 'rel', 'data-target'],
};

interface MathSlot {
  placeholder: string;
  html: string;
}

function createMathMarked(slots: MathSlot[], nonce: string): Marked {
  const pushSlot = (tex: string, display: boolean): string => {
    const id = `TELAR_KATEX_${nonce}_${slots.length}`;
    const placeholder = `<span class="telar-katex-slot">${id}</span>`;
    slots.push({ placeholder, html: renderKatex(tex, display) });
    return display ? `<div class="telar-math-block">${placeholder}</div>\n` : placeholder;
  };

  const blockMath: TokenizerAndRendererExtension = {
    name: 'blockMath',
    level: 'block',
    start(src: string) {
      const idx = src.indexOf('$$');
      return idx >= 0 ? idx : undefined;
    },
    tokenizer(src: string) {
      const match = src.match(/^[ \t]*\$\$([\s\S]+?)\$\$[ \t]*(?:\n+|$)/);
      if (!match) return undefined;
      const tex = match[1];
      if (!tex.trim()) return undefined;
      return {
        type: 'blockMath',
        raw: match[0],
        text: tex,
      };
    },
    renderer(token) {
      return pushSlot(typeof token.text === 'string' ? token.text : '', true);
    },
  };

  const inlineMath: TokenizerAndRendererExtension = {
    name: 'inlineMath',
    level: 'inline',
    start(src: string) {
      for (let i = 0; i < src.length; i += 1) {
        if (src[i] === '\\') {
          i += 1;
          continue;
        }
        if (src[i] === '$' && src[i + 1] !== '$') {
          return i;
        }
      }
      return undefined;
    },
    tokenizer(src: string) {
      if (src[0] !== '$' || src[1] === '$') return undefined;
      const close = findInlineMathEnd(src, 0);
      if (close === -1) return undefined;
      return {
        type: 'inlineMath',
        raw: src.slice(0, close + 1),
        text: src.slice(1, close),
      };
    },
    renderer(token) {
      return pushSlot(typeof token.text === 'string' ? token.text : '', false);
    },
  };

  const instance = new Marked({ gfm: true, breaks: false });
  instance.use({ extensions: [blockMath, inlineMath] });
  return instance;
}

const defaultMarked = new Marked({ gfm: true, breaks: false });
let renderCounter = 0;

function renderWithMath(markdown: string, inline: boolean): string {
  if (!markdown.includes('$')) {
    const html = (inline
      ? defaultMarked.parseInline(markdown, { async: false })
      : defaultMarked.parse(markdown, { async: false })) as string;
    return DOMPurify.sanitize(html, SANITIZE_OPTIONS);
  }

  const slots: MathSlot[] = [];
  renderCounter += 1;
  const nonce = renderCounter.toString(36);
  const instance = createMathMarked(slots, nonce);
  const html = (inline
    ? instance.parseInline(markdown, { async: false })
    : instance.parse(markdown, { async: false })) as string;
  let sanitized = DOMPurify.sanitize(html, SANITIZE_OPTIONS);
  for (const slot of slots) {
    sanitized = sanitized.replace(slot.placeholder, () => slot.html);
  }
  return sanitized;
}

export function renderMarkdown(markdown: string): string {
  return renderWithMath(markdown, false);
}

export function renderInlineMarkdown(markdown: string): string {
  return renderWithMath(markdown, true);
}

export function sanitizeSvg(svg: string): string {
  return DOMPurify.sanitize(svg, { USE_PROFILES: { svg: true, svgFilters: true } });
}
