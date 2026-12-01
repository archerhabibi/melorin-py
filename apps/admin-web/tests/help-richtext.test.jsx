// A quoted UI label is one chip: a short one never breaks over two lines (it would read as two different buttons), a long one may.
import { render } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { RichText } from '../src/help/RichText.tsx';

const chips = (text) => [...render(<RichText text={text} />).container.querySelectorAll('.help-ui')];

describe('UI label chips', () => {
  it('keep a short label on one line', () => {
    const [chip] = chips('«اعتبار لینک تا»');
    expect(chip).toHaveClass('help-ui-short');
  });

  it('let a long label wrap', () => {
    const [chip] = chips('«اسکن نمی‌شود؟ کلید را دستی وارد کنید و ادامه دهید»');
    expect(chip).not.toHaveClass('help-ui-short');
  });
});
