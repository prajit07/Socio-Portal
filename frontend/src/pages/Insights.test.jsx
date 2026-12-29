import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import api from '../api/client';
import Insights from './Insights';

const bench = { accuracy: 93.3, cases: 60, per_category: { health: { right: 5, of: 5 }, disaster: { right: 3, of: 5 } }, mistakes: [{ wanted: 'disaster', got: 'water_sanitation', text: 'Lake bund is weak' }] };
const platform = {
  generated_at: new Date().toISOString(), default_state: 'Tamil Nadu', users: { citizen: 4 },
  colleges: { in_registry: 10, in_default_state: 8, claimed: 2, verified: 1, waiting_for_review: 1, with_departments: 1, faculty: 3, students: 24 },
  problems: { total: 61, by_status: { open: 39 }, by_route: { innovation: 20 }, by_source: { citizen: 61 }, by_category: { 'Water & Sanitation': 21 }, pinned_on_map: 55, pinned_share: 90.2, weekly: Array.from({ length: 12 }, (_, i) => ({ weeks_ago: 11 - i, problems: i })) },
  complaints: { assigned: 28, open: 20, overdue: 10, resolved: 7, resolved_share: 25, median_hours_to_resolve: 0.5, escalated: 3, reassigned: 1, reopened_by_citizens: 0, confirmed_by_citizens: 3, duplicates_flagged: 10, duplicate_reports_attached: 0 },
  collaboration: { teams: 25, proposals: 19, colleges_notified: 9, routing_notifications: 80 },
};
const ai = {
  generated_at: new Date().toISOString(),
  models: [{ name: 'Category classifier (local)', role: 'Sorts reports', on: true, detail: 'scikit-learn' }],
  category: { classified: 61, corrections: 0, confirmations: 0, estimated_accuracy: 100, note: 'Estimated from corrections', common_mistakes: [], benchmark: bench, benchmark_offline: { ...bench, accuracy: 71.7 } },
  route: { by_ai: 56, changed_by_person: 5, changed_share: 8.2 },
  office_routing: { complaints: 28, no_office_found: 1, moved_after_assignment: 1, moved_share: 3.6, methods: [{ method: 'name_match', count: 24, avg_confidence: 1 }] },
  duplicates: { flagged: 10, reports_attached_to_originals: 0, note: 'n' },
};

beforeEach(() => {
  vi.spyOn(api, 'get').mockImplementation(async (url) => ({ data: url === '/insights/platform' ? platform : ai }));
});
afterEach(cleanup);

test('shows platform figures, then the AI models and both accuracy benchmarks', async () => {
  render(<Insights />);
  await waitFor(() => expect(screen.getByText('Problems reported')).toBeTruthy());
  expect(screen.getAllByText('61').length).toBeGreaterThan(0);
  fireEvent.click(screen.getByRole('tab', { name: /AI models/ }));
  await waitFor(() => expect(screen.getByText('Category classifier (local)')).toBeTruthy());
  expect(screen.getByText('93.3%')).toBeTruthy();
  expect(screen.getByText('71.7%')).toBeTruthy();
});
