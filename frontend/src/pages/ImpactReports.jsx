import { useState, useEffect, useMemo } from 'react';
import { Printer, Download, Users, MapPin, Factory, FileText, FileSpreadsheet } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import GovShell from '../components/gov/GovShell';
import { Panel, Kpi, Pill, BarRow, Empty, Skeleton } from '../components/gov/ui';
import { CHART } from '../components/gov/theme';
import { governmentApi } from '../api/client';
import { Alert } from '../components/ui';
import { asData } from '../lib/utils';

const PAGE_SIZE = 20;

function escapeCSV(val) {
  const str = String(val ?? '');
  if (str.includes(',') || str.includes('"') || str.includes('\n') || str.includes('\r')) {
    return `"${str.replace(/"/g, '""')}"`;
  }
  return str;
}

function exportCSV(reports) {
  const headers = [
    'ID', 'Reported At', 'Beneficiaries', 'Impact Summary',
    'District', 'State', 'Proposal', 'Industry', 'Industry Type', 'Collab Stage',
  ];
  const rows = reports.map((r) => [
    r.id,
    r.reported_at ? new Date(r.reported_at).toLocaleDateString() : '',
    r.beneficiaries_count ?? 0,
    escapeCSV(r.impact_summary),
    escapeCSV(r.district),
    escapeCSV(r.state),
    escapeCSV(r.proposal_title),
    escapeCSV(r.industry_name),
    escapeCSV(r.industry_type),
    escapeCSV(r.collaboration_stage),
  ]);

  const csv = [headers, ...rows].map((r) => r.join(',')).join('\n');
  const blob = new Blob(['\uFEFF' + csv], { type: 'text/csv;charset=utf-8;' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = `socio-impact-reports-${new Date().toISOString().split('T')[0]}.csv`;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}

export default function ImpactReports() {
  const { t } = useTranslation();
  const [tab, setTab] = useState('reports');
  const [reports, setReports] = useState(null);
  const [error, setError] = useState('');
  const [page, setPage] = useState(1);
  const [q, setQ] = useState('');

  useEffect(() => {
    document.title = 'Impact Reports — Socio Connect';
    governmentApi.impactReports()
      .then((r) => setReports(asData(r) || []))
      .catch((e) => { setReports([]); setError(e.response?.data?.detail || t('Failed to load impact reports.')); });
  }, [t]);

  const all = reports || [];
  const filtered = useMemo(() => {
    const s = q.trim().toLowerCase();
    if (!s) return all;
    return all.filter((r) => [r.proposal_title, r.industry_name, r.district, r.state, r.impact_summary].some((v) => (v || '').toLowerCase().includes(s)));
  }, [all, q]);
  const totalPages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
  const safePage = Math.min(page, totalPages);
  const paged = filtered.slice((safePage - 1) * PAGE_SIZE, safePage * PAGE_SIZE);
  const total = all.reduce((s, r) => s + (r.beneficiaries_count || 0), 0);

  const group = (key) => {
    const m = new Map();
    all.forEach((r) => { const n = r[key] || '—'; const cur = m.get(n) || { name: n, reports: 0, people: 0 }; cur.reports += 1; cur.people += r.beneficiaries_count || 0; m.set(n, cur); });
    return [...m.values()].sort((a, b) => b.people - a.people);
  };
  const byDistrict = useMemo(() => group('district'), [all]); // eslint-disable-line react-hooks/exhaustive-deps
  const byIndustry = useMemo(() => group('industry_name'), [all]); // eslint-disable-line react-hooks/exhaustive-deps
  const maxD = Math.max(1, ...byDistrict.map((d) => d.people));
  const maxI = Math.max(1, ...byIndustry.map((d) => d.people));

  const tabs = [
    { key: 'reports', label: t('Reports'), count: all.length || undefined },
    { key: 'summary', label: t('Summary') },
  ];

  return (
    <GovShell
      title={t('Social Impact Reports')}
      subtitle={t('Exportable reports on societal outcomes across all collaborations.')}
      tabs={tabs} tab={tab} onTab={setTab}
      actions={
        <>
          <button onClick={() => window.print()} className="flex cursor-pointer items-center gap-2 rounded-full bg-white px-4 py-2 text-xs font-bold shadow-sm"><Printer size={14} /> {t('Print / Save PDF')}</button>
          <button onClick={() => exportCSV(all)} disabled={!all.length} className="flex cursor-pointer items-center gap-2 rounded-full bg-[#1D2333] px-4 py-2 text-xs font-bold text-white shadow-sm disabled:opacity-40"><Download size={14} /> {t('Export CSV')}</button>
        </>
      }
    >
      {error && <Alert variant="danger" className="mb-5">{error}</Alert>}
      {!reports && <div className="grid gap-4 sm:grid-cols-4"><Skeleton className="h-24" /><Skeleton className="h-24" /><Skeleton className="h-24" /><Skeleton className="h-24" /></div>}
      {reports && (
        <div className="space-y-5">
          <div className="no-print grid grid-cols-2 gap-4 xl:grid-cols-4">
            <Kpi label={t('Total Reports')} value={all.length} Icon={FileText} tone="orange" />
            <Kpi label={t('Total Beneficiaries')} value={total.toLocaleString()} Icon={Users} tone="green" />
            <Kpi label={t('Districts Covered')} value={byDistrict.filter((d) => d.name !== '—').length} Icon={MapPin} tone="violet" />
            <Kpi label={t('Industries Involved')} value={byIndustry.filter((d) => d.name !== '—').length} Icon={Factory} tone="yellow" />
          </div>
          <div className="hidden print:block">
            <h2 className="text-xl font-bold">{t('Societal Innovation Portal — Impact Report Export')}</h2>
            <p className="text-sm text-gray-500">{t('Generated:')} {new Date().toLocaleString()} · {t('Total Beneficiaries:')} {total.toLocaleString()} · {t('Reports:')} {all.length}</p>
          </div>

          {tab === 'reports' && (all.length === 0 ? (
            <Panel><Empty><FileSpreadsheet className="mx-auto mb-3 text-slate-300" size={36} />{t('No impact reports filed yet.')}<br />{t('Reports appear here when industry collaborations log social impact.')}</Empty></Panel>
          ) : (
            <>
              <input
                value={q} onChange={(e) => { setQ(e.target.value); setPage(1); }} placeholder={t('Search reports by proposal, industry or district')}
                className="no-print w-full rounded-full border-0 bg-white px-5 py-3 text-sm shadow-sm outline-none focus:ring-2 focus:ring-[#7DB4FF] sm:max-w-md"
              />
              <div className="grid gap-5 md:grid-cols-2 2xl:grid-cols-3">
                {paged.map((r) => (
                  <div key={r.id} className="rounded-3xl bg-white p-5 shadow-[0_1px_3px_rgba(29,35,51,0.06)] break-inside-avoid">
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0">
                        <p className="truncate text-sm font-extrabold">{r.proposal_title || t('Unnamed Proposal')}</p>
                        <p className="truncate text-xs text-slate-400">{r.industry_name || '—'} · {r.industry_type || '—'}</p>
                      </div>
                      <Pill tone="green">{(r.collaboration_stage || t('Unknown')).replaceAll('_', ' ')}</Pill>
                    </div>
                    {r.impact_summary && <p className="mt-3 max-h-24 overflow-y-auto text-xs leading-relaxed text-slate-500">{r.impact_summary}</p>}
                    <div className="mt-4 grid grid-cols-3 gap-2 rounded-2xl bg-[#F6F6FB] p-3 text-center">
                      <div><div className="text-lg font-extrabold text-emerald-600">{(r.beneficiaries_count || 0).toLocaleString()}</div><div className="text-[10px] uppercase text-slate-400">{t('Beneficiaries')}</div></div>
                      <div><div className="truncate text-xs font-bold">{r.district || '—'}</div><div className="text-[10px] uppercase text-slate-400">{t('District')}</div></div>
                      <div><div className="truncate text-xs font-bold">{r.state || '—'}</div><div className="text-[10px] uppercase text-slate-400">{t('State')}</div></div>
                    </div>
                    <p className="mt-2 text-right text-[10px] text-slate-400">{t('Filed:')} {r.reported_at ? new Date(r.reported_at).toLocaleDateString() : '—'}</p>
                  </div>
                ))}
                {paged.length === 0 && <Empty>{t('No reports match.')}</Empty>}
              </div>
              {totalPages > 1 && (
                <div className="no-print flex items-center justify-center gap-3">
                  <button onClick={() => setPage(Math.max(1, safePage - 1))} disabled={safePage <= 1} className="cursor-pointer rounded-full bg-white px-4 py-2 text-xs font-bold shadow-sm disabled:opacity-40">{t('Previous')}</button>
                  <span className="text-xs font-semibold text-slate-500">{safePage} / {totalPages}</span>
                  <button onClick={() => setPage(Math.min(totalPages, safePage + 1))} disabled={safePage >= totalPages} className="cursor-pointer rounded-full bg-white px-4 py-2 text-xs font-bold shadow-sm disabled:opacity-40">{t('Next')}</button>
                </div>
              )}
            </>
          ))}

          {tab === 'summary' && (
            <div className="grid gap-5 lg:grid-cols-2">
              <Panel title={t('Beneficiaries by district')} scroll="calc(100vh - 380px)">
                <div className="space-y-3">{byDistrict.map((d, i) => <BarRow key={d.name} label={d.name} value={d.people} max={maxD} color={CHART[i % CHART.length]} right={d.people.toLocaleString()} />)}</div>
                {byDistrict.length === 0 && <Empty>{t('No district data.')}</Empty>}
              </Panel>
              <Panel title={t('Beneficiaries by industry')} scroll="calc(100vh - 380px)">
                <div className="space-y-3">{byIndustry.map((d, i) => <BarRow key={d.name} label={d.name} value={d.people} max={maxI} color={CHART[(i + 3) % CHART.length]} right={d.people.toLocaleString()} />)}</div>
                {byIndustry.length === 0 && <Empty>{t('No industries yet.')}</Empty>}
              </Panel>
            </div>
          )}
        </div>
      )}
      <style>{`@media print { .no-print, aside, header { display: none !important; } .gov-shell { height: auto !important; overflow: visible !important; display: block !important; background: #fff !important; } .gov-shell main { overflow: visible !important; } }`}</style>
    </GovShell>
  );
}
