import { act, cleanup, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, expect, test } from 'vitest';
import i18n from '../i18n.js';
import WhatsAppReport from './WhatsAppReport';
import { WHATSAPP_LINK } from '../lib/whatsapp';

beforeEach(async () => {
  await act(() => i18n.changeLanguage('en'));
});
afterEach(cleanup);

test('links to the bot chat with Hi typed', () => {
  render(<WhatsAppReport />);
  const link = screen.getByRole('link', { name: /open whatsapp/i });
  expect(link.getAttribute('href')).toBe('https://wa.me/919965645007?text=Hi');
  expect(link.getAttribute('href')).toBe(WHATSAPP_LINK);
  expect(link.getAttribute('rel')).toContain('noopener');
  expect(screen.getByText('+91 99656 45007')).toBeTruthy();
  expect(screen.getByRole('img', { name: /qr code/i }).getAttribute('src')).toBe('/images/whatsapp-qr.png');
});

test('compact version keeps the link and the number', () => {
  render(<WhatsAppReport compact />);
  expect(screen.getByRole('link', { name: /open whatsapp/i }).getAttribute('href')).toBe(WHATSAPP_LINK);
  expect(screen.getByText(/\+91 99656 45007/)).toBeTruthy();
  expect(screen.queryByRole('img')).toBeNull();
});

test('speaks the language of the page', async () => {
  await act(() => i18n.changeLanguage('ta'));
  render(<WhatsAppReport />);
  expect(screen.getByRole('heading', { name: 'WhatsApp-இல் புகார் அளிக்க' })).toBeTruthy();
  expect(screen.getByText('கணக்கு தேவையில்லை')).toBeTruthy();
});
