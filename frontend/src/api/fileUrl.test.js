import { afterEach, expect, test, vi } from 'vitest';

afterEach(() => { vi.unstubAllEnvs(); vi.resetModules(); });

test('uploaded paths point at the backend when it is on another host', async () => {
  vi.stubEnv('VITE_API_URL', 'https://socio-portal.onrender.com/api/v1');
  const { fileUrl } = await import('./client');
  expect(fileUrl('/uploads/abc.jpg')).toBe('https://socio-portal.onrender.com/uploads/abc.jpg');
  expect(fileUrl('https://cdn.example.com/x.jpg')).toBe('https://cdn.example.com/x.jpg');
  expect(fileUrl('//evil.example.com/x.jpg')).toBe('//evil.example.com/x.jpg');
  expect(fileUrl(null)).toBe(null);
});

test('same-host backend keeps the path', async () => {
  vi.stubEnv('VITE_API_URL', '/api/v1');
  const { fileUrl } = await import('./client');
  expect(fileUrl('/uploads/abc.jpg')).toBe('/uploads/abc.jpg');
});
