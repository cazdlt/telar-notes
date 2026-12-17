import { WidgetType } from '@codemirror/view';
import { renderKatex } from '../../math';

export class MathWidget extends WidgetType {
  constructor(
    private readonly tex: string,
    private readonly display: boolean,
  ) {
    super();
  }

  eq(other: MathWidget): boolean {
    return other.tex === this.tex && other.display === this.display;
  }

  toDOM(): HTMLElement {
    const el = document.createElement(this.display ? 'div' : 'span');
    el.className = this.display ? 'cm-math-block' : 'cm-math-inline';
    el.innerHTML = renderKatex(this.tex, this.display);
    return el;
  }

  ignoreEvent(): boolean {
    return false;
  }
}
