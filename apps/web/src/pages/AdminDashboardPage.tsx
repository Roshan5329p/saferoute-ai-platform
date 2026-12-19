import { Check, CheckCheck, Shield, X } from 'lucide-react';
import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { apiFetch } from '../api/client';
import { useApp } from '../context/AppContext';
import type { HazardItem } from '../types/api';

type AdminTab = 'moderation' | 'hotspots' | 'coverage';

export default function AdminDashboardPage() {
  const { user, authLoading } = useApp();
  const [tab, setTab] = useState<AdminTab>('moderation');
  const [statusFilter, setStatusFilter] = useState('pending');
  const [queueData, setQueueData] = useState<{ counts_by_status: Record<string, number>; reports: HazardItem[] } | null>(null);
  const [hotspots, setHotspots] = useState<any>(null);
  const [coverage, setCoverage] = useState<any>(null);
  const [error, setError] = useState('');

  const isAdmin = user?.role === 'admin' || user?.role === 'authority';

  const loadAll = useCallback(async () => {
    if (!isAdmin) return;
    setError('');
    try {
      const [q, h, c] = await Promise.all([
        apiFetch<{ counts_by_status: Record<string, number>; reports: HazardItem[] }>(
          `/admin/reports${statusFilter ? `?status=${statusFilter}` : ''}`,
        ),
        apiFetch('/admin/analytics/hotspots'),
        apiFetch('/admin/analytics/coverage-and-ml'),
      ]);
      setQueueData(q);
      setHotspots(h);
      setCoverage(c);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to load authority data.');
    }
  }, [isAdmin, statusFilter]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const review = async (id: string, action: 'verify' | 'reject' | 'resolve') => {
    await apiFetch(`/admin/reports/${id}/review`, {
      method: 'POST',
      body: JSON.stringify({ action, notes: `Moderated via Authority Dashboard (${action})` }),
    });
    await loadAll();
  };

  if (authLoading) return <div className="p-8 text-sm">Verifying authority session...</div>;

  if (!isAdmin) {
    return (
      <div className="mx-auto flex min-h-[calc(100vh-4rem)] max-w-lg flex-col items-center justify-center px-4 text-center">
        <Shield className="h-12 w-12 text-[#102F36]/40" />
        <h1 className="mt-4 text-2xl font-bold">Authority Access Required</h1>
        <p className="mt-2 text-sm text-[#102F36]/70">
          This dashboard is strictly protected by backend-enforced RBAC. Sign in with an authority or administrator
          account (<code>admin@saferoute.ai</code> for demo).
        </p>
        <Link to="/login" className="mt-6 rounded-xl bg-[#102F36] px-6 py-2.5 text-sm font-bold text-[#E6FF58]">
          Go to Sign In
        </Link>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-7xl space-y-6 px-4 py-8 lg:px-6">
      <div className="flex flex-wrap items-end justify-between gap-4 rounded-3xl bg-[#102F36] p-6 text-[#F4F3E9]">
        <div>
          <div className="inline-flex items-center gap-1.5 font-[JetBrains_Mono] text-xs uppercase text-[#C99BFA]">
            <Shield className="h-3.5 w-3.5" /> RBAC Authority Console
          </div>
          <h1 className="mt-1 text-2xl font-bold">Road Safety Authority Dashboard</h1>
          <p className="text-sm text-[#D8EFF0]">Verify community hazards, track high-risk corridors & monitor ML health.</p>
        </div>
        <div className="flex gap-2">
          {([
            ['moderation', 'Moderation Queue'],
            ['hotspots', 'Hotspots & Corridors'],
            ['coverage', 'Coverage & ML Monitor'],
          ] as Array<[AdminTab, string]>).map(([id, label]) => (
            <button
              key={id}
              onClick={() => setTab(id)}
              className={`rounded-xl px-3.5 py-2 text-xs font-bold transition ${
                tab === id ? 'bg-[#E6FF58] text-[#102F36]' : 'bg-white/10 text-[#D8EFF0] hover:bg-white/20'
              }`}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-red-300 bg-red-50 p-3 text-xs text-red-800">{error}</div>
      )}

      {/* Status counters */}
      {queueData && (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          {(['pending', 'verified', 'rejected', 'resolved'] as const).map((s) => (
            <button
              key={s}
              onClick={() => {
                setTab('moderation');
                setStatusFilter(s);
              }}
              className={`rounded-2xl border p-4 text-left ${
                statusFilter === s && tab === 'moderation'
                  ? 'border-[#102F36] bg-[#D8EFF0]'
                  : 'border-[#102F36]/10 bg-white'
              }`}
            >
              <div className="text-xs font-semibold uppercase text-[#102F36]/65">{s}</div>
              <div className="mt-1 font-[JetBrains_Mono] text-2xl font-bold">
                {queueData.counts_by_status[s] ?? 0}
              </div>
            </button>
          ))}
        </div>
      )}

      {tab === 'moderation' && queueData && (
        <div className="rounded-3xl border border-[#102F36]/10 bg-white p-6">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-lg font-bold capitalize">{statusFilter || 'All'} Reports</h2>
            <button onClick={() => setStatusFilter('')} className="text-xs font-semibold underline">
              Show all
            </button>
          </div>
          {queueData.reports.length === 0 ? (
            <p className="text-sm text-[#102F36]/65">No reports in this queue.</p>
          ) : (
            <div className="space-y-3">
              {queueData.reports.map((r) => (
                <div key={r.id} className="flex flex-wrap items-start justify-between gap-4 rounded-2xl border border-[#102F36]/10 bg-[#F4F3E9]/60 p-4">
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-bold capitalize">{r.category.replace('_', ' ')}</span>
                      <span className="rounded bg-white px-1.5 py-0.5 text-[10px] font-bold uppercase">{r.severity_hint}</span>
                      <span className="text-xs text-[#102F36]/65">{r.road_name}</span>
                      {r.duplicate_of_id && (
                        <span className="rounded bg-amber-200 px-2 py-0.5 text-[10px] font-bold text-amber-900">
                          Duplicate Candidate
                        </span>
                      )}
                    </div>
                    <p className="mt-1 text-sm text-[#102F36]/80">{r.description}</p>
                    <div className="mt-1 font-[JetBrains_Mono] text-[10px] text-[#102F36]/55">
                      Reporter: {r.reporter_name} · Status: {r.status}
                    </div>
                  </div>
                  <div className="flex shrink-0 gap-2">
                    <button
                      onClick={() => void review(r.id, 'verify')}
                      className="inline-flex items-center gap-1 rounded-lg bg-emerald-700 px-3 py-1.5 text-xs font-bold text-white hover:bg-emerald-800"
                    >
                      <Check className="h-3.5 w-3.5" /> Verify
                    </button>
                    <button
                      onClick={() => void review(r.id, 'reject')}
                      className="inline-flex items-center gap-1 rounded-lg bg-red-700 px-3 py-1.5 text-xs font-bold text-white hover:bg-red-800"
                    >
                      <X className="h-3.5 w-3.5" /> Reject
                    </button>
                    <button
                      onClick={() => void review(r.id, 'resolve')}
                      className="inline-flex items-center gap-1 rounded-lg bg-[#102F36] px-3 py-1.5 text-xs font-bold text-[#E6FF58]"
                    >
                      <CheckCheck className="h-3.5 w-3.5" /> Resolve
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {tab === 'hotspots' && hotspots && (
        <div className="grid gap-6 lg:grid-cols-2">
          <div className="rounded-3xl border border-[#102F36]/10 bg-white p-6">
            <h2 className="text-lg font-bold">Corridor Report Distribution</h2>
            <div className="mt-4 h-[280px]">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={hotspots.corridor_summary}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E5E7EB" />
                  <XAxis dataKey="corridor_tag" tick={{ fontSize: 10 }} />
                  <YAxis tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Bar dataKey="report_count" name="Reports" fill="#DC2626" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="rounded-3xl border border-[#102F36]/10 bg-white p-6">
            <h2 className="text-lg font-bold">Frequently Reported Segments</h2>
            <div className="mt-3 space-y-2">
              {hotspots.top_reported_segments.map((s: any) => (
                <div key={s.segment_id} className="flex items-center justify-between rounded-xl bg-[#F4F3E9] px-3.5 py-2.5 text-xs">
                  <div>
                    <div className="font-bold">{s.road_name}</div>
                    <div className="font-[JetBrains_Mono] text-[10px] text-[#102F36]/60">{s.segment_id}</div>
                  </div>
                  <div className="font-[JetBrains_Mono] font-bold">
                    {s.verified_count}V / {s.pending_count}P
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {tab === 'coverage' && coverage && (
        <div className="grid gap-6 lg:grid-cols-2">
          <div className="rounded-3xl border border-[#102F36]/10 bg-white p-6 text-sm">
            <h2 className="text-lg font-bold">OSM Data Coverage & Freshness</h2>
            <div className="mt-4 grid grid-cols-2 gap-3 font-[JetBrains_Mono]">
              <div className="rounded-xl bg-[#D8EFF0]/60 p-3">
                <div className="text-[10px] uppercase">Total Segments</div>
                <div className="text-2xl font-bold">{coverage.total_segments}</div>
              </div>
              <div className="rounded-xl bg-[#D8EFF0]/60 p-3">
                <div className="text-[10px] uppercase">Avg Completeness</div>
                <div className="text-2xl font-bold">{Math.round(coverage.avg_data_completeness * 100)}%</div>
              </div>
              <div className="rounded-xl bg-[#F4F3E9] p-3">
                <div className="text-[10px] uppercase">Missing Lighting</div>
                <div className="text-xl font-bold">{coverage.missing_attribute_counts.missing_lighting}</div>
              </div>
              <div className="rounded-xl bg-[#F4F3E9] p-3">
                <div className="text-[10px] uppercase">Reports (Last 24h)</div>
                <div className="text-xl font-bold">{coverage.report_freshness.last_24h}</div>
              </div>
            </div>
          </div>

          <div className="rounded-3xl border border-[#102F36]/10 bg-white p-6 text-sm">
            <h2 className="text-lg font-bold">Active ML Model Monitor</h2>
            {coverage.registered_ml_models.map((mv: any) => (
              <div key={mv.version} className="mt-3 rounded-2xl bg-[#102F36] p-4 text-xs text-[#D8EFF0]">
                <div className="font-[JetBrains_Mono] text-sm font-bold text-[#E6FF58]">{mv.version}</div>
                <div className="mt-1">Algorithm: {mv.algorithm} ({mv.calibration_method})</div>
                <div>Training rows: {mv.train_rows} · Role: {mv.prediction_role}</div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
