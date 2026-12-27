import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import { Suspense } from 'react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import '../i18n.js';
import api from '../api/client';
import ErrorBoundary from '../components/ErrorBoundary';
import { lazyPage, loadPage } from '../lib/lazyPage';
import CitizenDashboard from './CitizenDashboard';

vi.mock('../context/AuthContext', () => ({
  useAuth: () => ({ user: { id: 'u1', name: 'Ravi Kumar', role: 'citizen' }, logout: () => {} }),
}));

const CRASHED = 'Something went wrong';

let answer;
beforeEach(() => {
  localStorage.setItem('i18nextLng', 'en');
  // Charts measure the page, which a test page does not have.
  globalThis.ResizeObserver ??= class { observe() {} unobserve() {} disconnect() {} };
  answer = [];
  vi.spyOn(api, 'get').mockImplementation(async (url) => ({ data: url === '/problems' ? answer : [] }));
});
afterEach(cleanup);

async function openDashboard() {
  render(
    <MemoryRouter>
      <ErrorBoundary><CitizenDashboard /></ErrorBoundary>
    </MemoryRouter>,
  );
  await act(async () => {});
}

test('shows the problems of the citizen', async () => {
  answer = [{
    id: 'p1', title: 'Broken street light', description: 'Dark road', status: 'open',
    source: 'citizen', created_at: new Date().toISOString(),
  }];
  await openDashboard();
  expect((await screen.findAllByText('Broken street light')).length).toBeGreaterThan(0);
  expect(screen.queryByText(CRASHED)).toBeNull();
});

test.each([
  ['a web page', '<!doctype html><title>App</title>'],
  ['nothing', null],
  ['an object', { detail: 'starting' }],
])('shows a message instead of crashing when the server sends %s', async (_, data) => {
  answer = data;
  await openDashboard();
  expect(await screen.findByText('Failed to load your problems.')).toBeTruthy();
  expect(screen.queryByText(CRASHED)).toBeNull();
});

test('a page file is downloaded again after a failure', async () => {
  const load = vi.fn()
    .mockRejectedValueOnce(new TypeError('Failed to fetch dynamically imported module'))
    .mockResolvedValue({ default: () => 'page' });
  await expect(loadPage(load, [0, 0])).resolves.toHaveProperty('default');
  expect(load).toHaveBeenCalledTimes(2);

  const never = vi.fn().mockRejectedValue(new TypeError('offline'));
  await expect(loadPage(never, [0, 0])).rejects.toThrow('offline');
  expect(never).toHaveBeenCalledTimes(3);
});

test('a page that cannot be downloaded does not block the other pages', async () => {
  vi.spyOn(console, 'error').mockImplementation(() => {});
  const reload = vi.spyOn(window.location, 'reload').mockImplementation(() => {});
  const Broken = lazyPage(() => Promise.reject(new TypeError('offline')));
  const page = (path) => (
    <Suspense fallback="loading">
      <ErrorBoundary resetKey={path}>{path === '/broken' ? <Broken /> : 'Notifications page'}</ErrorBoundary>
    </Suspense>
  );
  const { rerender } = render(page('/broken'));
  await screen.findByText(CRASHED, {}, { timeout: 4000 });
  fireEvent.click(screen.getByText('Try Again'));
  expect(reload).toHaveBeenCalledOnce();
  rerender(page('/notifications'));
  expect(await screen.findByText('Notifications page')).toBeTruthy();
});
