import { lazy } from 'react';

const RETRY_WAITS = [500, 1500]; // milliseconds

/** Download a page file, trying again if the server is restarting or the network drops. */
export async function loadPage(load, waits = RETRY_WAITS) {
  for (const wait of waits) {
    try {
      return await load();
    } catch {
      await new Promise((resolve) => setTimeout(resolve, wait));
    }
  }
  return load();
}

export const lazyPage = (load) => lazy(() => loadPage(load));
