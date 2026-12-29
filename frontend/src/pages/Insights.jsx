import { useEffect, useState } from 'react';
import { BarChart3, Building2, CheckCircle2, Clock, Cpu, FileWarning, GraduationCap, Layers, MapPin, Users } from 'lucide-react';
import { Panel, Kpi, Pill, BarRow, Empty, Skeleton, Tabs } from '../components/gov/ui';
import { Alert } from '../components/ui';
import { CHART } from '../components/gov/theme';
import { insightsApi } from '../api/client';

const label = (s) => String(s || 'none').replace(/_/g, ' ');
const sorted = (o) => Object.entries(o || {}).sort((a, b) => b[1] - a[1]);
const pct = (v) => (v == null ? '—' : `${v}%`);

function Bars({ data, empty = 'Nothing yet' }) {
  const rows = sorted(data);
  if (!rows.length) return <Empty>{empty}</Empty>;
  const max = rows[0][1];
  return <div className="space-y-2.5">{rows.map(([k, v], i) => <BarRow key={k} label={label(k)} value={v} max={max} color={CHART[i % CHART.length]} />)}</div>;
}

function Weekly({ weeks }) {
  const max = Math.max(1, ...weeks.map((w) => w.problems));
  return (
    <div className="flex h-40 items-end gap-1.5">
      {weeks.map((w) => (
        <div key={w.weeks_ago} className="flex h-full flex-1 flex-col justify-end gap-1" title={`${w.problems} problem(s), ${w.weeks_ago} week(s) ago`}>
          <span className="text-center text-[10px] font-bold text-slate-500">{w.problems || ''}</span>
          <div className="w-full rounded-t-lg bg-[#7DB4FF]" style={{ height: `${Math.max(2, (w.problems / max) * 85)}%` }} />
          <span className="text-center text-[9px] text-slate-400">{w.weeks_ago === 0 ? 'now' : `-${w.weeks_ago}w`}</span>
        </div>
      ))}
    </div>
  );
}

function PlatformTab({ d }) {
  const c = d.complaints, p = d.problems, col = d.colleges;
  return (
    <div className="space-y-5">
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Kpi label="Problems reported" value={p.total} sub={`${pct(p.pinned_share)} pinned on the map`} Icon={Layers} tone="violet" />
        <Kpi label="Complaints with an office" value={c.assigned} sub={`${c.open} open`} Icon={Building2} tone="blue" />
        <Kpi label="Resolved" value={c.resolved} sub={`${pct(c.resolved_share)} of complaints`} Icon={CheckCircle2} tone="green" />
        <Kpi label="Overdue" value={c.overdue} sub={c.median_hours_to_resolve != null ? `median fix ${c.median_hours_to_resolve} h` : 'no fix times yet'} Icon={Clock} tone="orange" />
      </div>

      <div className="grid gap-5 lg:grid-cols-2">
        <Panel title="Problems per week (last 12 weeks)"><Weekly weeks={p.weekly} /></Panel>
        <Panel title="What happens to complaints">
          <div className="grid grid-cols-2 gap-3 text-sm">
            {[['Escalated when overdue', c.escalated], ['Moved to another office', c.reassigned], ['Reopened by the reporter', c.reopened_by_citizens],
              ['Confirmed fixed by the reporter', c.confirmed_by_citizens], ['Duplicates flagged', c.duplicates_flagged], ['Repeat reports attached', c.duplicate_reports_attached]].map(([l, v]) => (
              <div key={l} className="rounded-2xl bg-[#F6F6FB] px-4 py-3"><div className="text-2xl font-extrabold">{v}</div><div className="text-xs text-slate-500">{l}</div></div>
            ))}
          </div>
        </Panel>
      </div>

      <div className="grid gap-5 lg:grid-cols-3">
        <Panel title="By category"><Bars data={p.by_category} /></Panel>
        <Panel title="By status"><Bars data={p.by_status} /></Panel>
        <Panel title="Where problems go"><Bars data={p.by_route} /><div className="mt-4"><Bars data={p.by_source} /></div></Panel>
      </div>

      <Panel title={`Colleges (${d.default_state} first)`}>
        <div className="grid gap-3 sm:grid-cols-3 xl:grid-cols-6">
          {[['In the registry', col.in_registry], [`In ${d.default_state}`, col.in_default_state], ['Claimed by a head', col.claimed], ['Verified with a head', col.verified],
            ['Waiting for review', col.waiting_for_review], ['Describe their departments', col.with_departments]].map(([l, v]) => (
            <div key={l} className="rounded-2xl bg-[#F6F6FB] px-4 py-3"><div className="text-xl font-extrabold">{v}</div><div className="text-xs text-slate-500">{l}</div></div>
          ))}
        </div>
        <div className="mt-3 flex flex-wrap gap-2 text-xs"><Pill tone="violet"><GraduationCap size={12} className="mr-1 inline" />{col.faculty} faculty</Pill><Pill tone="blue">{col.students} students</Pill>
          <Pill tone="green">{d.collaboration.colleges_notified} colleges notified</Pill><Pill tone="orange">{d.collaboration.teams} teams</Pill><Pill tone="rose">{d.collaboration.proposals} proposals</Pill></div>
      </Panel>

      <Panel title="People on the platform"><Bars data={d.users} /></Panel>
    </div>
  );
}

function Bench({ title, b }) {
  if (!b) return <Panel title={title}><Skeleton className="h-24" /><p className="mt-2 text-xs text-slate-400">Measuring on the labelled complaints… this takes up to a minute the first time.</p></Panel>;
  return (
    <Panel title={title}>
      <div className="mb-3 flex items-end gap-3"><span className="text-4xl font-extrabold">{b.accuracy}%</span><span className="pb-1 text-xs text-slate-500">right on {b.cases} labelled complaints</span></div>
      <div className="grid gap-x-6 gap-y-1.5 sm:grid-cols-2">
        {Object.entries(b.per_category).map(([k, v]) => (
          <div key={k} className="flex items-center justify-between text-xs"><span className="capitalize">{label(k)}</span>
            <span className={`font-extrabold ${v.right === v.of ? 'text-emerald-600' : 'text-orange-600'}`}>{v.right}/{v.of}</span></div>
        ))}
      </div>
      {b.mistakes.length > 0 && (
        <details className="mt-3 text-xs text-slate-500"><summary className="cursor-pointer font-bold">Mistakes ({b.mistakes.length})</summary>
          <ul className="mt-2 space-y-1">{b.mistakes.map((m, i) => <li key={i}>“{m.text}” → {label(m.got)} <span className="text-slate-400">(should be {label(m.wanted)})</span></li>)}</ul></details>
      )}
    </Panel>
  );
}

function AiTab({ d }) {
  const cat = d.category, off = d.office_routing;
  return (
    <div className="space-y-5">
      <Panel title="Models and rules in use">
        <div className="grid gap-3 md:grid-cols-2">
          {d.models.map((m) => (
            <div key={m.name} className="flex items-start gap-3 rounded-2xl bg-[#F6F6FB] p-4">
              <span className={`mt-1 h-2.5 w-2.5 shrink-0 rounded-full ${m.on ? 'bg-emerald-500' : 'bg-slate-300'}`} />
              <div className="min-w-0"><div className="text-sm font-extrabold">{m.name} <Pill tone={m.on ? 'green' : 'rose'}>{m.on ? 'On' : 'Off'}</Pill></div>
                <div className="text-xs text-slate-600">{m.role}</div><div className="text-xs text-slate-400">{m.detail}</div></div>
            </div>
          ))}
        </div>
      </Panel>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Kpi label="Category: estimated accuracy" value={pct(cat.estimated_accuracy)} sub={`${cat.corrections} corrections in ${cat.classified} problems`} Icon={Cpu} tone="violet" />
        <Kpi label="Route changed by a person" value={pct(d.route.changed_share)} sub={`${d.route.changed_by_person} of ${d.route.by_ai + d.route.changed_by_person}`} Icon={BarChart3} tone="orange" />
        <Kpi label="Office moved after assignment" value={pct(off.moved_share)} sub={`${off.moved_after_assignment} of ${off.complaints} complaints`} Icon={Building2} tone="blue" />
        <Kpi label="No office found" value={off.no_office_found} sub="waiting for an officer" Icon={FileWarning} tone="rose" />
      </div>
      <Alert variant="info">{cat.note}</Alert>

      <div className="grid gap-5 lg:grid-cols-2">
        <Bench title="Benchmark: as configured (with the online model if on)" b={cat.benchmark} />
        <Bench title="Benchmark: offline only (local model and word rules)" b={cat.benchmark_offline} />
      </div>

      <div className="grid gap-5 lg:grid-cols-2">
        <Panel title="Most common corrections">
          {cat.common_mistakes.length === 0 ? <Empty>No corrections yet.</Empty> : (
            <ul className="space-y-2 text-sm">{cat.common_mistakes.map((m, i) => <li key={i} className="flex justify-between"><span className="capitalize">{label(m.ai)} → <b>{label(m.should_be)}</b></span><span className="font-extrabold">{m.times}×</span></li>)}</ul>
          )}
        </Panel>
        <Panel title="How offices were found">
          {off.methods.length === 0 ? <Empty>No complaints yet.</Empty> : (
            <table className="w-full text-sm"><thead className="text-left text-xs text-slate-400"><tr><th className="py-1">Method</th><th>Complaints</th><th>Avg. confidence</th></tr></thead>
              <tbody>{off.methods.map((m) => <tr key={m.method} className="border-t border-slate-100"><td className="py-2 capitalize">{label(m.method)}</td><td>{m.count}</td><td>{m.avg_confidence}</td></tr>)}</tbody></table>
          )}
          <p className="mt-3 text-xs text-slate-400">{d.duplicates.flagged} duplicates flagged, {d.duplicates.reports_attached_to_originals} repeat reports attached. {d.duplicates.note}</p>
        </Panel>
      </div>
    </div>
  );
}

/** Platform and AI figures for district government accounts and platform reviewers. */
export default function Insights() {
  const [tab, setTab] = useState('platform');
  const [platform, setPlatform] = useState(null);
  const [ai, setAi] = useState(null);
  const [error, setError] = useState('');
  useEffect(() => {
    const fail = (e) => setError(e?.response?.data?.detail || 'Could not load the figures');
    insightsApi.platform().then((r) => setPlatform(r.data)).catch(fail);
    let timer;
    const loadAi = () => insightsApi.ai().then((r) => {
      setAi(r.data);
      if (r.data.category.benchmark_pending) timer = setTimeout(loadAi, 8000); // the accuracy scores arrive a little later
    }).catch(() => {});
    loadAi();
    return () => clearTimeout(timer);
  }, []);
  const data = tab === 'platform' ? platform : ai;
  return (
    <div className="space-y-5">
      <Tabs tabs={[{ key: 'platform', label: 'Platform' }, { key: 'ai', label: 'AI models and accuracy' }]} tab={tab} onTab={setTab} />
      {error && <Alert variant="error">{error}</Alert>}
      {!data && !error ? <Skeleton className="h-96" /> : data && (tab === 'platform' ? <PlatformTab d={data} /> : <AiTab d={data} />)}
      {data && <p className="text-right text-[11px] text-slate-400">Updated {new Date(data.generated_at).toLocaleTimeString()} · figures refresh every 2 minutes</p>}
    </div>
  );
}
