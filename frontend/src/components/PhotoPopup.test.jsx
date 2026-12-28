import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, expect, test } from 'vitest';
import PhotoPopup from './PhotoPopup';

afterEach(cleanup);

test('tapping the photo opens it on the same page and Esc closes it', () => {
  render(<PhotoPopup src="https://x.test/a.jpg" alt="Evidence photo" />);
  expect(screen.queryByRole('dialog')).toBeNull();
  fireEvent.click(screen.getByRole('button', { name: /show evidence photo larger/i }));
  expect(screen.getByRole('dialog')).toBeTruthy();
  expect(screen.queryByRole('link')).toBeNull(); // no new tab
  fireEvent.keyDown(document, { key: 'Escape' });
  expect(screen.queryByRole('dialog')).toBeNull();
});

test('a tap outside the photo closes it', () => {
  render(<PhotoPopup src="https://x.test/a.jpg" />);
  fireEvent.click(screen.getByRole('button'));
  fireEvent.click(screen.getByRole('dialog'));
  expect(screen.queryByRole('dialog')).toBeNull();
});
