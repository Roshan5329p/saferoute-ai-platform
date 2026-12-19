import { AlertTriangle, CheckCircle2, Clock, LocateFixed, ShieldAlert } from 'lucide-react';
import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { apiFetch } from '../api/client';
import { useApp } from '../context/AppContext';
import { offlineDb } from '../db/offlineDb';
import type { HazardItem } from '../types/api';

const CATEGORIES = [
  'pothole',
  'damaged_road',
  'loose_gravel',
  'waterlogging',
  'flooding',
  'oil_spill',
  'fallen_tree',
  'obstruction',
  'poor_lighting',
  'dangerous_curve',
  'speed_breaker',
  'other',
];

export default function ReportsPage() {
  const { user, isOnline, refreshOutboxCount } = useApp();
  const [reports, setReports] = useState<HazardItem[]>([]);
  const [category, setCategory] = useState('pothole');
  const [severityHint, setSeverityHint] = useState<'low' | 'medium' | 'high'>('medium');
  const [lat, setLat] = useState('12.9850');
  const [lon, setLon] = useState('80.2450');
  const [description, setDescription] = useState('');
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const loadReports = useCallback(async () => {
    try {
      const data = await apiFetch<HazardItem[]>('/reports');
      setReports(data);
    } catch {
      const cached = await offlineDb.cachedHazards.get('all_hazards');
      if (cached) setReports(cached.data);
    }
  }, []);

  useEffect(() => {
    void loadReports();
  }, [loadReports]);

  const useGps = () => {
    if (!navigator.geolocation) {
      setError('Geolocation is not supported in this browser.');
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setLat(pos.coords.latitude.toFixed(6));
        setLon(pos.coords.longitude.toFixed(6));
      },
      () => setError('Location permission denied — enter coordinates manually.'),
    );
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setMessage('');
    setError('');
    setBusy(true);
    const clientUuid = crypto.randomUUID();
    const payload = {
      category,
      lat: Number(lat),
      lon: Number(lon),
      severity_hint: severityHint,
      description,
      client_report_uuid: clientUuid,
    };

    try {
      if (!isOnline) throw new Error('offline');
      if (!user) {
        setError('Please sign in first to submit a report (or queue it offline).');
        setBusy(false);
        return;
      }
      const res = await apiFetch<{ duplicate_warning?: boolean }>('/reports', {
        method: 'POST',
        body: JSON.stringify(payload),
      });
      setDescription('');
      setMessage(
        res.duplicate_warning
          ? 'Submitted as Pending (flagged as potential duplicate within 150m/48h for authority review).'
          : 'Submitted as Pending community report. It will be marked Verified only after authority review.',
      );
      await loadReports();
    } catch {
      // Queue offline cleanly via Dexie.js
      await offlineDb.outboxReports.put({
        clientReportUuid: clientUuid,
        category,
        lat: Number(lat),
        lon: Number(lon),
        severity_hint: severityHint,
        description,
        createdAt: new Date().toISOString(),
        syncStatus: 'queued',
      });
      await refreshOutboxCount();
      setDescription('');
      setMessage('Saved to offline IndexedDB sync queue. It will auto-sync when connected & signed in.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="mx-auto max-w-7xl px-4 py-8 lg:px-6">
      <div className="mb-6 flex items-start gap-3 rounded-2xl border border-amber-300 bg-amber-50 p-4 text-sm text-amber-900">
        <ShieldAlert className="mt-0.5 h-5 w-5 shrink-0" />
        <div>
          <strong>Safety Reminder:</strong> Submit hazard reports <strong>only when safely stopped</strong> off the
          carriageway. Unverified community reports are strictly labeled <em>Pending / Unverified</em> until verified by
          an authority.
        </div>
      </div>

      <div className="grid gap-8 lg:grid-cols-12">
        {/* Form */}
        <div className="lg:col-span-5">
          <div className="rounded-3xl border border-[#102F36]/10 bg-white p-6 shadow-sm">
            <h1 className="text-xl font-bold">Report a Road Hazard</h1>
            {!user && (
              <p className="mt-2 rounded-xl bg-[#D8EFF0]/60 p-3 text-xs">
                <Link to="/login" className="font-bold underline">
                  Sign in
                </Link>{' '}
                to submit live reports. Offline drafts are queued in IndexedDB.
              </p>
            )}
            {message && (
              <div className="mt-3 rounded-xl border border-emerald-300 bg-emerald-50 p-3 text-xs text-emerald-900">
                {message}
              </div>
            )}
            {error && (
              <div className="mt-3 rounded-xl border border-red-300 bg-red-50 p-3 text-xs text-red-800">{error}</div>
            )}

            <form onSubmit={handleSubmit} className="mt-5 space-y-4 text-sm">
              <div>
                <label className="text-xs font-semibold">Hazard Category</label>
                <select
                  value={category}
                  onChange={(e) => setCategory(e.target.value)}
                  className="mt-1 w-full rounded-xl border border-[#102F36]/20 bg-white px-3 py-2 capitalize"
                >
                  {CATEGORIES.map((c) => (
                    <option key={c} value={c}>
                      {c.replace('_', ' ')}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="text-xs font-semibold">Observed Severity Hint</label>
                <div className="mt-1 grid grid-cols-3 gap-2">
                  {(['low', 'medium', 'high'] as const).map((s) => (
                    <button
                      key={s}
                      type="button"
                      onClick={() => setSeverityHint(s)}
                      className={`rounded-xl border py-2 text-xs font-bold capitalize ${
                        severityHint === s
                          ? 'border-[#102F36] bg-[#102F36] text-[#E6FF58]'
                          : 'border-[#102F36]/15 bg-[#F4F3E9]'
                      }`}
                    >
                      {s}
                    </button>
                  ))}
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="text-xs font-semibold">Latitude</label>
                  <input
                    required
                    type="number"
                    step="any"
                    value={lat}
                    onChange={(e) => setLat(e.target.value)}
                    className="mt-1 w-full rounded-xl border border-[#102F36]/20 px-3 py-2 font-[JetBrains_Mono] text-xs"
                  />
                </div>
                <div>
                  <label className="text-xs font-semibold">Longitude</label>
                  <input
                    required
                    type="number"
                    step="any"
                    value={lon}
                    onChange={(e) => setLon(e.target.value)}
                    className="mt-1 w-full rounded-xl border border-[#102F36]/20 px-3 py-2 font-[JetBrains_Mono] text-xs"
                  />
                </div>
              </div>
              <button
                type="button"
                onClick={useGps}
                className="inline-flex items-center gap-1.5 rounded-lg bg-[#D8EFF0] px-3 py-1.5 text-xs font-semibold text-[#102F36]"
              >
                <LocateFixed className="h-3.5 w-3.5" /> Use Current GPS
              </button>

              <div>
                <label className="text-xs font-semibold">Description</label>
                <textarea
                  rows={3}
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  className="mt-1 w-full rounded-xl border border-[#102F36]/20 px-3 py-2 text-sm"
                  placeholder="Describe lane, visibility, and immediate hazard..."
                />
              </div>

              <button
                type="submit"
                disabled={busy}
                className="w-full rounded-xl bg-[#102F36] py-2.5 text-sm font-bold text-[#E6FF58] hover:opacity-95 disabled:opacity-60"
              >
                {busy ? 'Submitting...' : isOnline ? 'Submit Hazard Report' : 'Queue Offline'}
              </button>
            </form>
          </div>
        </div>

        {/* History */}
        <div className="lg:col-span-7">
          <h2 className="text-xl font-bold">Recent Community Reports ({reports.length})</h2>
          <p className="text-xs text-[#102F36]/65">
            Workflow: Pending → Verified / Rejected → Resolved / Expired
          </p>

          <div className="mt-4 space-y-3">
            {reports.map((r) => (
              <div key={r.id} className="rounded-2xl border border-[#102F36]/10 bg-white p-4 shadow-sm">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="font-bold capitalize">
                    {r.category.replace('_', ' ')}
                    <span className="ml-2 rounded bg-[#F4F3E9] px-1.5 py-0.5 text-[10px] font-semibold uppercase text-[#102F36]/70">
                      {r.severity_hint}
                    </span>
                  </div>
                  <span
                    className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                      r.status === 'verified'
                        ? 'bg-emerald-100 text-emerald-800'
                        : r.status === 'pending'
                          ? 'bg-amber-100 text-amber-800'
                          : r.status === 'resolved'
                            ? 'bg-sky-100 text-sky-800'
                            : 'bg-slate-200 text-slate-700'
                    }`}
                  >
                    {r.status === 'verified' ? (
                      <CheckCircle2 className="h-3.5 w-3.5" />
                    ) : r.status === 'pending' ? (
                      <Clock className="h-3.5 w-3.5" />
                    ) : (
                      <AlertTriangle className="h-3.5 w-3.5" />
                    )}
                    {r.status === 'pending' ? 'Pending (Unverified)' : r.status}
                  </span>
                </div>
                <p className="mt-1.5 text-sm text-[#102F36]/80">{r.description || 'No description provided.'}</p>
                <div className="mt-2 flex flex-wrap gap-4 font-[JetBrains_Mono] text-[10px] text-[#102F36]/60">
                  <span>
                    {r.lat.toFixed(4)}, {r.lon.toFixed(4)}
                  </span>
                  {r.segment_id && <span>Segment: {r.segment_id}</span>}
                  {r.duplicate_of_id && <span className="text-amber-700">Possible duplicate</span>}
                  {r.reported_at && <span>{new Date(r.reported_at).toLocaleString()}</span>}
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
