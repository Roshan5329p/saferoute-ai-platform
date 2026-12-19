import { Plus, RefreshCw, Trash2 } from 'lucide-react';
import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { apiFetch } from '../api/client';
import { useApp } from '../context/AppContext';
import { offlineDb, type CachedRouteEntry, type OutboxReport } from '../db/offlineDb';
import type { VehicleCategory, VehicleRecord } from '../types/api';

export default function ProfilePage() {
  const { user, logout, syncOutboxNow, refreshOutboxCount } = useApp();
  const [vehicles, setVehicles] = useState<VehicleRecord[]>([]);
  const [cachedRoutes, setCachedRoutes] = useState<CachedRouteEntry[]>([]);
  const [outbox, setOutbox] = useState<OutboxReport[]>([]);
  const [newLabel, setNewLabel] = useState('');
  const [newCat, setNewCat] = useState<VehicleCategory>('two_wheeler');

  const loadLocal = useCallback(async () => {
    setCachedRoutes(await offlineDb.cachedRoutes.toArray());
    setOutbox(await offlineDb.outboxReports.toArray());
  }, []);

  const loadVehicles = useCallback(async () => {
    if (!user) return;
    try {
      setVehicles(await apiFetch<VehicleRecord[]>('/vehicles'));
    } catch {
      // ignore offline
    }
  }, [user]);

  useEffect(() => {
    void loadLocal();
    void loadVehicles();
  }, [loadLocal, loadVehicles]);

  const addVehicle = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newLabel.trim()) return;
    await apiFetch('/vehicles', {
      method: 'POST',
      body: JSON.stringify({ category: newCat, label: newLabel.trim(), is_default: vehicles.length === 0 }),
    });
    setNewLabel('');
    await loadVehicles();
  };

  const removeVehicle = async (id: string) => {
    await apiFetch(`/vehicles/${id}`, { method: 'DELETE' });
    await loadVehicles();
  };

  return (
    <div className="mx-auto max-w-5xl space-y-6 px-4 py-8 lg:px-6">
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-3xl bg-[#102F36] p-6 text-[#F4F3E9]">
        <div>
          <div className="font-[JetBrains_Mono] text-xs uppercase text-[#E6FF58]">
            {user ? `Role: ${user.role}` : 'Guest Offline Profile'}
          </div>
          <h1 className="mt-1 text-2xl font-bold">{user ? user.full_name : 'Not Signed In'}</h1>
          {user && <p className="text-sm text-[#D8EFF0]">{user.email}</p>}
        </div>
        {user ? (
          <button onClick={logout} className="rounded-xl bg-white/15 px-4 py-2 text-xs font-semibold hover:bg-white/25">
            Sign Out
          </button>
        ) : (
          <Link to="/login" className="rounded-xl bg-[#E6FF58] px-4 py-2 text-xs font-bold text-[#102F36]">
            Sign In
          </Link>
        )}
      </div>

      {user && (
        <div className="rounded-3xl border border-[#102F36]/10 bg-white p-6">
          <h2 className="text-lg font-bold">Saved Vehicles</h2>
          <div className="mt-3 space-y-2">
            {vehicles.map((v) => (
              <div key={v.id} className="flex items-center justify-between rounded-xl bg-[#F4F3E9] px-4 py-2.5 text-sm">
                <div>
                  <span className="font-semibold">{v.label}</span>
                  <span className="ml-2 text-xs capitalize text-[#102F36]/65">({v.category.replace('_', ' ')})</span>
                </div>
                <button
                  onClick={() => void removeVehicle(v.id)}
                  className="rounded-lg p-1.5 text-red-700 hover:bg-red-100"
                  title="Remove vehicle"
                >
                  <Trash2 className="h-4 w-4" />
                </button>
              </div>
            ))}
          </div>
          <form onSubmit={addVehicle} className="mt-4 flex flex-wrap gap-2">
            <select
              value={newCat}
              onChange={(e) => setNewCat(e.target.value as VehicleCategory)}
              className="rounded-xl border border-[#102F36]/20 bg-white px-3 py-2 text-sm"
            >
              <option value="two_wheeler">Two-Wheeler</option>
              <option value="car">Car</option>
              <option value="heavy_vehicle">Heavy Vehicle</option>
            </select>
            <input
              value={newLabel}
              onChange={(e) => setNewLabel(e.target.value)}
              placeholder="e.g., TVS Apache RTR 200"
              className="flex-1 rounded-xl border border-[#102F36]/20 px-3 py-2 text-sm"
            />
            <button
              type="submit"
              className="inline-flex items-center gap-1 rounded-xl bg-[#102F36] px-4 py-2 text-sm font-bold text-[#E6FF58]"
            >
              <Plus className="h-4 w-4" /> Add
            </button>
          </form>
        </div>
      )}

      {/* Offline Cached Routes */}
      <div className="rounded-3xl border border-[#102F36]/10 bg-white p-6">
        <h2 className="text-lg font-bold">Offline Cached Routes ({cachedRoutes.length})</h2>
        {cachedRoutes.length === 0 ? (
          <p className="mt-2 text-xs text-[#102F36]/65">
            No routes cached yet. Save one from the <Link to="/routes" className="underline font-semibold">Route Planner</Link>.
          </p>
        ) : (
          <div className="mt-3 space-y-2">
            {cachedRoutes.map((cr) => (
              <div key={cr.id} className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-[#D8EFF0]/50 p-3 text-xs">
                <div>
                  <div className="font-bold">
                    {cr.originLabel} → {cr.destLabel}
                  </div>
                  <div className="text-[#102F36]/65">
                    {cr.vehicleCategory.replace('_', ' ')} · Cached {new Date(cr.cachedAt).toLocaleString()}
                  </div>
                </div>
                <button
                  onClick={async () => {
                    await offlineDb.cachedRoutes.delete(cr.id);
                    await loadLocal();
                  }}
                  className="text-red-700 underline"
                >
                  Remove
                </button>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Offline Report Outbox Queue */}
      <div className="rounded-3xl border border-[#102F36]/10 bg-white p-6">
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-bold">Offline Hazard Sync Queue ({outbox.length})</h2>
          {outbox.length > 0 && (
            <button
              onClick={async () => {
                await syncOutboxNow();
                await refreshOutboxCount();
                await loadLocal();
              }}
              className="inline-flex items-center gap-1 rounded-xl bg-[#E6FF58] px-3 py-1.5 text-xs font-bold text-[#102F36]"
            >
              <RefreshCw className="h-3.5 w-3.5" /> Sync Now
            </button>
          )}
        </div>
        {outbox.length === 0 ? (
          <p className="mt-2 text-xs text-[#102F36]/65">Queue is empty — all reports synced.</p>
        ) : (
          <div className="mt-3 space-y-2">
            {outbox.map((o) => (
              <div key={o.clientReportUuid} className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs">
                <div className="font-bold capitalize">
                  {o.category.replace('_', ' ')} · {o.syncStatus}
                </div>
                <div className="text-[#102F36]/75">{o.description}</div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
