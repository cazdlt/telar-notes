import { describe, expect, it } from 'vitest';
import { renderKatex, scanMathRanges } from './math';

describe('scanMathRanges', () => {
  it('finds inline and display math ranges', () => {
    const text = 'Euler $e^{i\\pi} + 1 = 0$ and block:\n\n$$\n\\int_0^1 x^2\\,dx\n$$\n';
    const matches = scanMathRanges(text);

    expect(matches).toHaveLength(2);
    expect(matches[0]).toMatchObject({ display: false, tex: 'e^{i\\pi} + 1 = 0' });
    expect(matches[1]).toMatchObject({ display: true, tex: '\n\\int_0^1 x^2\\,dx\n' });
  });

  it('ignores currency prices and escaped dollar signs', () => {
    const text = 'Prices: $100 and $200, or \\$50 and $ 5 + 5 $ or $x$10.';
    expect(scanMathRanges(text)).toEqual([]);
  });

  it('respects excluded regions', () => {
    const text = 'Code `$x$` and math $y$.';
    const matches = scanMathRanges(text, (from, to) => from < 10 && to > 5);

    expect(matches).toHaveLength(1);
    expect(matches[0].tex).toBe('y');
  });
});

describe('renderKatex', () => {
  it('renders valid TeX and gracefully handles invalid TeX without throwing', () => {
    const ok = renderKatex('x^2', false);
    expect(ok).toContain('class="katex"');

    const bad = renderKatex('\\unknowncommand{x}', true);
    expect(bad).toContain('#cc0000');
  });
});
